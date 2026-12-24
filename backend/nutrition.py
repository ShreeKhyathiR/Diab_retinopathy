"""Nutrition & Diet API for Diabetes AI Care.

Adds: meal log, water log and AI meal ideas.
It creates its own two tables automatically (meal_logs, water_logs).
"""
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import Column, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Session

from backend.database import Base, SessionLocal, engine
from backend.models import GlucoseEntryRecord, User

router = APIRouter()
PAGE = Path(__file__).resolve().parent.parent / "frontend" / "nutrition.html"
MEAL_TYPES = ("Breakfast", "Lunch", "Dinner", "Snack")

LANGUAGE_SCRIPTS = {
    "en": None,
    "hi": (0x0900, 0x097F),
    "kn": (0x0C80, 0x0CFF),
    "ta": (0x0B80, 0x0BFF),
    "te": (0x0C00, 0x0C7F),
    "ml": (0x0D00, 0x0D7F),
}
ALLOWED_ASCII_UNITS = {
    "mg", "dl", "g", "kg", "cm", "bpm", "c", "f", "hba1c",
    "gi", "ml", "mm", "mmol", "pmol", "iu", "u", "h", "m", "s"
}
LANGUAGE_FALLBACKS = {
    "en": "Sorry, I could not give a proper answer in English. Please try again.",
    "hi": "क्षमा करें, मैं हिंदी में उचित उत्तर नहीं दे सका। कृपया फिर प्रयास करें।",
    "kn": "ಕ್ಷಮಿಸಿ, ನಾನು ಕನ್ನಡದಲ್ಲಿ ಸರಿಯಾದ ಉತ್ತರ ನೀಡಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    "ta": "மன்னிக்கவும், தமிழில் சரியான பதிலை வழங்க முடியவில்லை. தயவுசெய்து மீண்டும் முயற்சிக்கவும்.",
    "te": "క్షమించండి, నేను తెలుగులో సరైన సమాధానం ఇవ్వలేకపోయాను. దయచేసి మళ్లీ ప్రయత్నించండి.",
    "ml": "ക്ഷമിക്കണം, മലയാളത്തിൽ ശരിയായ ഉത്തരം നൽകാൻ കഴിഞ്ഞില്ല. ദയവായി വീണ്ടും ശ്രമിക്കുക.",
}


def _char_script(ch):
    code = ord(ch)
    if 0x0041 <= code <= 0x005A or 0x0061 <= code <= 0x007A:
        return "latin"
    for name, span in LANGUAGE_SCRIPTS.items():
        if span and span[0] <= code <= span[1]:
            return name
    return None


def _foreign_words(text, language_code):
    foreign = []
    for token in re.findall(r"[^\W\d_]+", text, re.UNICODE):
        scripts = {_char_script(c) for c in token if _char_script(c)}
        if not scripts:
            continue
        if language_code == "en":
            if any(s != "latin" for s in scripts):
                foreign.append(token)
        elif "latin" in scripts:
            if token.lower() not in ALLOWED_ASCII_UNITS:
                foreign.append(token)
        elif any(s != language_code for s in scripts):
            foreign.append(token)
    return foreign


def _strip_foreign_tokens(text, language_code):
    def repl(match):
        token = match.group(0)
        if token.lower() in ALLOWED_ASCII_UNITS:
            return token
        if language_code == "en":
            return "".join(c for c in token if _char_script(c) in (None, "latin"))
        return "".join(c for c in token if _char_script(c) in (None, language_code))

    text = re.sub(r"[^\W\d_]+", repl, text, flags=re.UNICODE)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return text.strip()


def enforce_reply_language(text, language_code, answer_language):
    if not text or language_code not in LANGUAGE_SCRIPTS:
        return text
    if not _foreign_words(text, language_code):
        return text
    best = text
    current = text
    for _ in range(2):
        try:
            payload = {
                "model": "gemma3:4b",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a strict translator. Rewrite the ENTIRE text below "
                            f"in {answer_language} only. Translate every word from other "
                            f"languages into {answer_language}. Keep numbers and measurement "
                            "units (mg/dL, g, %, °C, bpm) unchanged. Output ONLY the rewritten "
                            f"text in {answer_language}, with no commentary, no quotes, and no "
                            "words in any other language."
                        )
                    },
                    {"role": "user", "content": current},
                ],
                "stream": False,
            }
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/chat",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                rewritten = json.loads(resp.read().decode("utf-8"))["message"]["content"].strip()
        except Exception as e:
            print("Language cleanup error:", e)
            break
        if not rewritten:
            break
        current = rewritten
        if len(_foreign_words(current, language_code)) < len(_foreign_words(best, language_code)):
            best = current
        if not _foreign_words(current, language_code):
            return current
    if not _foreign_words(best, language_code):
        return best
    cleaned = _strip_foreign_tokens(best, language_code)
    if cleaned and not _foreign_words(cleaned, language_code):
        return cleaned
    return LANGUAGE_FALLBACKS.get(language_code, LANGUAGE_FALLBACKS["en"])


def _detect_reply_language(text):
    if not text:
        return "en"
    counts = {}
    for ch in text:
        code = _char_script(ch)
        if code and code != "latin":
            counts[code] = counts.get(code, 0) + 1
    if not counts:
        return "en"
    return max(counts, key=counts.get)


class MealLog(Base):
    __tablename__ = "meal_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    meal_type = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    carbs_g = Column(Float, nullable=True)
    eaten_at = Column(DateTime, nullable=False)  # stored as UTC


class WaterLog(Base):
    __tablename__ = "water_logs"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_water_user_day"),)
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    day = Column(String, nullable=False)  # YYYY-MM-DD (user's local date)
    glasses = Column(Integer, nullable=False, default=0)


Base.metadata.create_all(bind=engine, tables=[MealLog.__table__, WaterLog.__table__])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _meal_dict(m: MealLog):
    return {
        "id": m.id,
        "meal_type": m.meal_type,
        "description": m.description,
        "carbs_g": m.carbs_g,
        "eaten_at": m.eaten_at.isoformat() + "Z",
    }


# ---------------- Page ----------------
@router.get("/nutrition")
def nutrition_page():
    return FileResponse(PAGE)


# ---------------- Meals ----------------
class MealCreate(BaseModel):
    user_id: int
    meal_type: str
    description: str
    carbs_g: float | None = None
    eaten_at: datetime | None = None


@router.post("/api/meals")
def add_meal(data: MealCreate, db: Session = Depends(get_db)):
    if data.meal_type not in MEAL_TYPES:
        raise HTTPException(400, "Meal type must be Breakfast, Lunch, Dinner or Snack.")
    text = data.description.strip()
    if not text or len(text) > 300:
        raise HTTPException(400, "Describe the meal in up to 300 characters.")
    if data.carbs_g is not None and not 0 <= data.carbs_g <= 500:
        raise HTTPException(400, "Carbs must be between 0 and 500 g.")
    if not db.query(User).filter(User.id == data.user_id).first():
        raise HTTPException(404, "User not found")

    when = _utc_naive(data.eaten_at) if data.eaten_at else datetime.utcnow()
    meal = MealLog(user_id=data.user_id, meal_type=data.meal_type,
                   description=text, carbs_g=data.carbs_g, eaten_at=when)
    db.add(meal)
    db.commit()
    db.refresh(meal)
    return _meal_dict(meal)


@router.get("/api/meals/{user_id}")
def list_meals(user_id: int, days: int = 14, db: Session = Depends(get_db)):
    days = max(1, min(days, 90))
    since = datetime.utcnow() - timedelta(days=days)
    rows = (db.query(MealLog)
            .filter(MealLog.user_id == user_id, MealLog.eaten_at >= since)
            .order_by(MealLog.eaten_at.desc()).all())
    return [_meal_dict(m) for m in rows]


@router.delete("/api/meals/{meal_id}")
def delete_meal(meal_id: int, user_id: int, db: Session = Depends(get_db)):
    meal = db.query(MealLog).filter(MealLog.id == meal_id, MealLog.user_id == user_id).first()
    if not meal:
        raise HTTPException(404, "Meal not found")
    db.delete(meal)
    db.commit()
    return {"message": "Meal deleted"}


# ---------------- Water ----------------
class WaterSet(BaseModel):
    user_id: int
    day: str
    glasses: int


@router.put("/api/water")
def set_water(data: WaterSet, db: Session = Depends(get_db)):
    try:
        datetime.strptime(data.day, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "Day must look like 2026-10-19.")
    if not 0 <= data.glasses <= 20:
        raise HTTPException(400, "Glasses must be between 0 and 20.")
    if not db.query(User).filter(User.id == data.user_id).first():
        raise HTTPException(404, "User not found")

    row = db.query(WaterLog).filter(WaterLog.user_id == data.user_id, WaterLog.day == data.day).first()
    if row:
        row.glasses = data.glasses
    else:
        db.add(WaterLog(user_id=data.user_id, day=data.day, glasses=data.glasses))
    db.commit()
    return {"day": data.day, "glasses": data.glasses}


@router.get("/api/water/{user_id}")
def get_water(user_id: int, days: int = 7, db: Session = Depends(get_db)):
    days = max(1, min(days, 90))
    rows = (db.query(WaterLog).filter(WaterLog.user_id == user_id)
            .order_by(WaterLog.day.desc()).limit(days).all())
    return [{"day": r.day, "glasses": r.glasses} for r in rows]


# ---------------- AI meal ideas (not saved to chat history) ----------------
class IdeasRequest(BaseModel):
    user_id: int
    meal_type: str = "Any meal"
    preference: str = "Any"
    language: str = "en"


@router.post("/api/meal-ideas")
def meal_ideas(data: IdeasRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == data.user_id).first()
    if not user:
        raise HTTPException(404, "User not found")

    latest = (db.query(GlucoseEntryRecord)
              .filter(GlucoseEntryRecord.user_id == data.user_id, GlucoseEntryRecord.source == "manual")
              .order_by(GlucoseEntryRecord.id.desc()).first())

    language_names = {
        "en": "English (Latin script)",
        "hi": "Hindi (Devanagari script)",
        "kn": "Kannada (Kannada script)",
        "ta": "Tamil (Tamil script)",
        "te": "Telugu (Telugu script)",
        "ml": "Malayalam (Malayalam script)"
    }
    language_code = (data.language or "en").lower()
    if language_code not in language_names:
        language_code = "en"
    answer_language = language_names[language_code]

    system = (
        "You suggest diabetes-friendly meal ideas inside a Diabetes AI Care app. "
        "Give exactly 3 ideas as short bullet points. For each, name the dish and a rough carb "
        "amount in grams. Prefer vegetables, protein, whole grains and pulses. "
        "Do not prescribe calories, a diet plan or medication. "
        "End with one short line: follow your doctor's or dietitian's plan. "
        f"Write the entire answer in {answer_language} only, from the first word to the last. "
        "NEVER switch or mix languages anywhere in the reply. "
        "The ONLY text allowed from other languages is digits and measurement units/symbols (for example g, mg/dL). "
        "Do not include English translations, parenthetical glosses, or English dish names; express dish names in "
        f"{answer_language}. "
        "Even though this instruction and the info below are in English, answer completely in "
        f"{answer_language}. No code-switching. No bilingual text."
    )
    info = (
        f"Age: {user.age}, Sex: {user.sex}. "
        f"Latest manual glucose: {latest.glucose if latest else 'not available'} mg/dL. "
        f"Meal: {data.meal_type[:30]}. Food preference: {data.preference[:30]}. "
        f"Answer language: {answer_language}."
    )
    payload = {
        "model": "gemma3:4b",
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": info + " Suggest meal ideas."},
                     {"role": "system", "content": f"FINAL REMINDER: Write your entire response in {answer_language} only. Do not mix in English or any other language, not even a single word, except numbers and measurement units. Never switch languages partway through the answer."}],
        "stream": False,
        "options": {"temperature": 0.1},
    }
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        ideas = enforce_reply_language(
            result["message"]["content"],
            language_code,
            answer_language,
        )
        return {"ideas": ideas}
    except urllib.error.URLError as e:
        print("Ollama connection error:", e)
        raise HTTPException(500, "Unable to connect to Ollama. Please make sure Ollama is running.")
    except Exception as e:
        print("Meal ideas error:", e)
        raise HTTPException(500, "Unable to get meal ideas right now.")
