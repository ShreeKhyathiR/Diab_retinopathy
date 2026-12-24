from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from pydantic import BaseModel

import json
import urllib.request
import urllib.error

from pathlib import Path
from io import BytesIO

import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image

from backend.database import (
    engine,
    Base,
    SessionLocal,
    add_user_profile_columns
)

import backend.models

from backend.models import HealthReading, User, ChatHistory

from backend.schemas import (
    HealthDataCreate,
    UserRegister,
    UserLogin,
    ProfileUpdate
)


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

Base.metadata.create_all(bind=engine)

add_user_profile_columns()

app = FastAPI()


# ============================================================
# AI DOCTOR REQUEST MODEL
# ============================================================

class AIDoctorRequest(BaseModel):
    user_id: int
    question: str


# ============================================================
# PASSWORD SECURITY
# ============================================================

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)


# ============================================================
# DATABASE SESSION
# ============================================================

def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()


# ============================================================
# USER REGISTRATION
# ============================================================

@app.post("/api/register")
def register_user(
    user: UserRegister,
    db: Session = Depends(get_db)
):
    existing_user = (
        db.query(User)
        .filter(User.email == user.email)
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    hashed_password = pwd_context.hash(
        user.password
    )

    new_user = User(
        name=user.name,
        email=user.email,
        password=hashed_password,
        age=user.age,
        sex=user.sex,
        height=user.height,
        weight=user.weight
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": "User registered successfully",
        "user_id": new_user.id,
        "name": new_user.name
    }


# ============================================================
# USER LOGIN
# ============================================================

@app.post("/api/login")
def login_user(
    user: UserLogin,
    db: Session = Depends(get_db)
):
    existing_user = (
        db.query(User)
        .filter(User.email == user.email)
        .first()
    )

    if not existing_user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    password_correct = (
        pwd_context.verify(
            user.password,
            existing_user.password
        )
    )

    if not password_correct:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    return {
        "message": "Login successful",
        "user_id": existing_user.id,
        "name": existing_user.name
    }


# ============================================================
# GET PROFILE
# ============================================================

@app.get("/api/profile/{user_id}")
def get_profile(
    user_id: int,
    db: Session = Depends(get_db)
):
    user = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "age": user.age,
        "sex": user.sex,
        "height": user.height,
        "weight": user.weight
    }


# ============================================================
# UPDATE PROFILE
# ============================================================

@app.put("/api/profile/{user_id}")
def update_profile(
    user_id: int,
    profile: ProfileUpdate,
    db: Session = Depends(get_db)
):
    user = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    user.age = profile.age
    user.sex = profile.sex
    user.height = profile.height
    user.weight = profile.weight

    db.commit()
    db.refresh(user)

    return {
        "message": "Profile updated successfully"
    }


# ============================================================
# FRONTEND PAGE ROUTES
# ============================================================

@app.get("/")
def home():
    return FileResponse("frontend/index.html")


@app.get("/login")
def login_page():
    return FileResponse("frontend/login.html")


@app.get("/register")
def register_page():
    return FileResponse("frontend/register.html")


@app.get("/profile")
def profile_page():
    return FileResponse("frontend/profile.html")


@app.get("/dashboard")
def dashboard():
    return FileResponse("frontend/dashboard.html")


@app.get("/dr-detection")
def dr_detection():
    return FileResponse("frontend/dr_detection.html")


@app.get("/monitoring")
def monitoring():
    return FileResponse("frontend/monitoring.html")


@app.get("/ai-doctor")
def ai_doctor():
    return FileResponse("frontend/ai_doctor.html")


@app.get("/chatbot")
def chatbot():
    return FileResponse("frontend/chatbot.html")


# ============================================================
# HEALTH ALERT LOGIC
# ============================================================

def check_for_alerts(data, db):

    alerts = []

    # --------------------------------------------------------
    # Glucose
    # --------------------------------------------------------

    if data.glucose < 54 or data.glucose > 250:
        alerts.append((
            "Critical",
            "Glucose value is in the configured critical prototype range."
        ))

    elif data.glucose < 70 or data.glucose > 180:
        alerts.append((
            "Warning",
            "Glucose value is outside the configured prototype range."
        ))

    # --------------------------------------------------------
    # Heart Rate
    # --------------------------------------------------------

    if data.heart_rate < 40 or data.heart_rate > 130:
        alerts.append((
            "Critical",
            "Heart rate is in the configured critical prototype range."
        ))

    elif data.heart_rate < 50 or data.heart_rate > 110:
        alerts.append((
            "Warning",
            "Heart rate is outside the configured prototype range."
        ))

    # --------------------------------------------------------
    # Temperature
    # --------------------------------------------------------

    if data.temperature < 35.0 or data.temperature > 39.0:
        alerts.append((
            "Critical",
            "Temperature is in the configured critical prototype range."
        ))

    elif data.temperature < 36.0 or data.temperature > 37.8:
        alerts.append((
            "Warning",
            "Temperature is outside the configured prototype range."
        ))

    # --------------------------------------------------------
    # Hydration
    # --------------------------------------------------------

    if data.hydration < 30:
        alerts.append((
            "Critical",
            "Hydration is in the configured critical prototype range."
        ))

    elif data.hydration < 45 or data.hydration > 90:
        alerts.append((
            "Warning",
            "Hydration is outside the configured prototype range."
        ))

    return alerts


# ============================================================
# CREATE HEALTH DATA
# ============================================================

@app.post("/api/health-data")
def create_health_data(
    data: HealthDataCreate,
    db: Session = Depends(get_db)
):
    health_reading = HealthReading(
        user_id=data.user_id,
        glucose=data.glucose,
        heart_rate=data.heart_rate,
        temperature=data.temperature,
        hydration=data.hydration
    )

    db.add(health_reading)
    db.commit()
    db.refresh(health_reading)

    detected_alerts = check_for_alerts(data, db)

    for alert_type, message in detected_alerts:

        alert = backend.models.Alert(
            user_id=data.user_id,
            alert_type=alert_type,
            message=message
        )

        db.add(alert)

    db.commit()

    return {
        "message": "Health data stored successfully",
        "id": health_reading.id,
        "alerts": detected_alerts
    }


# ============================================================
# GET LATEST HEALTH DATA
# ============================================================

@app.get("/api/latest-health-data")
def get_latest_health_data(
    db: Session = Depends(get_db)
):
    latest_reading = (
        db.query(HealthReading)
        .order_by(HealthReading.id.desc())
        .first()
    )

    if latest_reading is None:
        return {
            "message": "No health data available yet"
        }

    return {
        "id": latest_reading.id,
        "user_id": latest_reading.user_id,
        "glucose": latest_reading.glucose,
        "heart_rate": latest_reading.heart_rate,
        "temperature": latest_reading.temperature,
        "hydration": latest_reading.hydration,
        "timestamp": str(latest_reading.timestamp)
    }


# ============================================================
# HEALTH HISTORY
# ============================================================

@app.get("/api/health-history")
def get_health_history(
    db: Session = Depends(get_db)
):
    readings = (
        db.query(HealthReading)
        .order_by(HealthReading.id.desc())
        .limit(50)
        .all()
    )

    readings.reverse()

    return [
        {
            "id": reading.id,
            "glucose": reading.glucose,
            "heart_rate": reading.heart_rate,
            "temperature": reading.temperature,
            "hydration": reading.hydration,
            "timestamp": str(reading.timestamp)
        }
        for reading in readings
    ]


# ============================================================
# ALERT HISTORY
# ============================================================

@app.get("/api/alerts")
def get_alerts(
    db: Session = Depends(get_db)
):

    alerts = (
        db.query(backend.models.Alert)
        .order_by(
            backend.models.Alert.id.desc()
        )
        .limit(10)
        .all()
    )

    return [
        {
            "id": alert.id,
            "user_id": alert.user_id,
            "alert_type": alert.alert_type,
            "message": alert.message,
            "timestamp": None
        }
        for alert in alerts
    ]


# ============================================================
# DIABETIC RETINOPATHY AI MODEL
# ============================================================

# Project root:
#
# diabetes AI/
# ├── backend/
# ├── frontend/
# ├── dr_model/
# │   └── dr_model.pth
#
# This makes the path work regardless of where main.py
# is started from.

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DR_MODEL_PATH = (
    PROJECT_ROOT
    / "dr_model"
    / "dr_model.pth"
)

DR_DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)


# ------------------------------------------------------------
# Check whether model exists
# ------------------------------------------------------------

if not DR_MODEL_PATH.exists():

    print()
    print("WARNING: DR MODEL NOT FOUND")
    print("Expected model location:")
    print(DR_MODEL_PATH)
    print()

    dr_model = None
    DR_CLASS_NAMES = []
    DR_IMAGE_SIZE = 224
    dr_transform = None

else:

    # --------------------------------------------------------
    # Load trained checkpoint
    # --------------------------------------------------------

    dr_checkpoint = torch.load(
        DR_MODEL_PATH,
        map_location=DR_DEVICE
    )

    # --------------------------------------------------------
    # Read information stored during training
    # --------------------------------------------------------

    DR_CLASS_NAMES = dr_checkpoint["class_names"]

    DR_IMAGE_SIZE = dr_checkpoint["image_size"]

    # --------------------------------------------------------
    # Create ResNet18 architecture
    # --------------------------------------------------------

    dr_model = models.resnet18(
        weights=None
    )

    # --------------------------------------------------------
    # Replace final layer with 5-class output
    # --------------------------------------------------------

    dr_model.fc = nn.Linear(
        dr_model.fc.in_features,
        len(DR_CLASS_NAMES)
    )

    # --------------------------------------------------------
    # Load trained weights
    # --------------------------------------------------------

    dr_model.load_state_dict(
        dr_checkpoint["model_state_dict"]
    )

    # --------------------------------------------------------
    # Move model to CPU/GPU
    # --------------------------------------------------------

    dr_model = dr_model.to(
        DR_DEVICE
    )

    # --------------------------------------------------------
    # Evaluation mode
    # --------------------------------------------------------

    dr_model.eval()

    # --------------------------------------------------------
    # Same preprocessing used during testing
    # --------------------------------------------------------

    dr_transform = transforms.Compose([
        transforms.Resize(
            (DR_IMAGE_SIZE, DR_IMAGE_SIZE)
        ),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[
                0.485,
                0.456,
                0.406
            ],
            std=[
                0.229,
                0.224,
                0.225
            ]
        )
    ])

    print()
    print("==========================================")
    print("DIABETIC RETINOPATHY MODEL LOADED")
    print("==========================================")
    print("Model:", DR_MODEL_PATH)
    print("Device:", DR_DEVICE)
    print("Classes:", DR_CLASS_NAMES)
    print("Image size:", DR_IMAGE_SIZE)
    print("==========================================")
    print()


# ============================================================
# DIABETIC RETINOPATHY IMAGE PREDICTION
# ============================================================

@app.post("/api/predict-dr")
async def predict_dr(
    file: UploadFile = File(...)
):

    # --------------------------------------------------------
    # 1. Check whether model is available
    # --------------------------------------------------------

    if dr_model is None:

        raise HTTPException(
            status_code=500,
            detail=(
                "The diabetic retinopathy AI model "
                "could not be loaded."
            )
        )

    # --------------------------------------------------------
    # 2. Check file type
    # --------------------------------------------------------

    allowed_types = [
        "image/jpeg",
        "image/png"
    ]

    if file.content_type not in allowed_types:

        raise HTTPException(
            status_code=400,
            detail=(
                "Please upload a JPG, JPEG or PNG "
                "retinal image."
            )
        )

    # --------------------------------------------------------
    # 3. Read uploaded image
    # --------------------------------------------------------

    try:

        image_bytes = await file.read()

        image = Image.open(
            BytesIO(image_bytes)
        ).convert("RGB")

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Unable to read the uploaded image."
        )

    # --------------------------------------------------------
    # 4. Preprocess image
    # --------------------------------------------------------

    try:

        image_tensor = dr_transform(
            image
        )

        image_tensor = image_tensor.unsqueeze(
            0
        )

        image_tensor = image_tensor.to(
            DR_DEVICE
        )

    except Exception as e:

        print(
            "DR preprocessing error:",
            e
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to preprocess the retinal image."
        )

    # --------------------------------------------------------
    # 5. Run AI prediction
    # --------------------------------------------------------

    try:

        with torch.no_grad():

            outputs = dr_model(
                image_tensor
            )

            probabilities = torch.softmax(
                outputs,
                dim=1
            )

            predicted_index = torch.argmax(
                probabilities,
                dim=1
            ).item()

            predicted_class = (
                DR_CLASS_NAMES[
                    predicted_index
                ]
            )

            confidence = (
                probabilities[
                    0
                ][
                    predicted_index
                ].item()
                * 100
            )

    except Exception as e:

        print(
            "DR prediction error:",
            e
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Unable to analyze the retinal image."
            )
        )

    # --------------------------------------------------------
    # 6. Convert model class to display name
    # --------------------------------------------------------

    display_names = {

        "No_DR":
            "No DR",

        "Mild":
            "Mild NPDR",

        "Moderate":
            "Moderate NPDR",

        "Severe":
            "Severe NPDR",

        "Proliferate_DR":
            "Proliferative DR"
    }

    stage_name = display_names.get(
        predicted_class,
        predicted_class
    )

    # --------------------------------------------------------
    # 7. Risk level and recommendation
    # --------------------------------------------------------

    risk_information = {

        "No_DR": (
            "Low",
            (
                "The model classified this image as "
                "No DR. Continue regular diabetes "
                "management and recommended eye screening."
            )
        ),

        "Mild": (
            "Mild",
            (
                "The model classified this image as "
                "mild non-proliferative diabetic "
                "retinopathy. Professional eye "
                "evaluation is recommended."
            )
        ),

        "Moderate": (
            "Moderate",
            (
                "The model classified this image as "
                "moderate non-proliferative diabetic "
                "retinopathy. Please arrange "
                "professional eye evaluation."
            )
        ),

        "Severe": (
            "High",
            (
                "The model classified this image as "
                "severe non-proliferative diabetic "
                "retinopathy. Prompt professional "
                "eye evaluation is recommended."
            )
        ),

        "Proliferate_DR": (
            "High",
            (
                "The model classified this image as "
                "proliferative diabetic retinopathy. "
                "Prompt professional ophthalmic "
                "evaluation is recommended."
            )
        )
    }

    risk_level, recommendation = (
        risk_information.get(
            predicted_class,
            (
                "Unknown",
                (
                    "Please consult a qualified "
                    "eye-care professional."
                )
            )
        )
    )

    # --------------------------------------------------------
    # 8. Return result to webpage
    # --------------------------------------------------------

    return {

        "predicted_class":
            predicted_class,

        "predicted_stage":
            stage_name,

        "confidence":
            round(
                confidence,
                2
            ),

        "risk_level":
            risk_level,

        "recommendation":
            recommendation
    }


# ============================================================
# AI DOCTOR CHAT HISTORY
# ============================================================

@app.get("/api/chat-history/{user_id}")
def get_chat_history(
    user_id: int,
    db: Session = Depends(get_db)
):

    user = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not user:

        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    chats = (
        db.query(ChatHistory)
        .filter(
            ChatHistory.user_id == user_id
        )
        .order_by(
            ChatHistory.created_at.asc()
        )
        .all()
    )

    return [

        {
            "id": chat.id,
            "user_message":
                chat.user_message,
            "ai_response":
                chat.ai_response,
            "created_at":
                str(chat.created_at)
        }

        for chat in chats
    ]


# ============================================================
# AI DOCTOR
# ============================================================

@app.post("/api/ai-doctor")
def ai_doctor(
    request: AIDoctorRequest,
    db: Session = Depends(get_db)
):

    # --------------------------------------------------------
    # 1. Find user
    # --------------------------------------------------------

    user = (
        db.query(User)
        .filter(
            User.id == request.user_id
        )
        .first()
    )

    if not user:

        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    # --------------------------------------------------------
    # 2. Get latest health reading
    # --------------------------------------------------------

    latest_reading = (
        db.query(HealthReading)
        .filter(
            HealthReading.user_id ==
            request.user_id
        )
        .order_by(
            HealthReading.id.desc()
        )
        .first()
    )

    # --------------------------------------------------------
    # 3. Get recent health history
    # --------------------------------------------------------

    history = (
        db.query(HealthReading)
        .filter(
            HealthReading.user_id ==
            request.user_id
        )
        .order_by(
            HealthReading.id.desc()
        )
        .limit(10)
        .all()
    )

    # --------------------------------------------------------
    # 4. Get recent alerts
    # --------------------------------------------------------

    alerts = (
        db.query(
            backend.models.Alert
        )
        .filter(
            backend.models.Alert.user_id ==
            request.user_id
        )
        .order_by(
            backend.models.Alert.id.desc()
        )
        .limit(10)
        .all()
    )

    # --------------------------------------------------------
    # 5. Prepare profile
    # --------------------------------------------------------

    profile_data = f"""
Name: {user.name}
Age: {user.age}
Sex: {user.sex}
Height: {user.height}
Weight: {user.weight}
"""

    # --------------------------------------------------------
    # 6. Prepare latest health information
    # --------------------------------------------------------

    if latest_reading:

        latest_data = f"""
Latest health reading:
Glucose: {latest_reading.glucose}
Heart rate: {latest_reading.heart_rate}
Temperature: {latest_reading.temperature}
Hydration: {latest_reading.hydration}
Timestamp: {latest_reading.timestamp}
"""

    else:

        latest_data = """
No health readings are currently available for this user.
"""

    # --------------------------------------------------------
    # 7. Prepare health history
    # --------------------------------------------------------

    if history:

        history_data = "\n".join(
            [
                f"""
Reading:
Glucose={reading.glucose},
Heart Rate={reading.heart_rate},
Temperature={reading.temperature},
Hydration={reading.hydration},
Timestamp={reading.timestamp}
"""
                for reading in history
            ]
        )

    else:

        history_data = """
No health history is currently available.
"""

    # --------------------------------------------------------
    # 8. Prepare alerts
    # --------------------------------------------------------

    if alerts:

        alert_data = "\n".join(
            [
                f"""
Alert type: {alert.alert_type}
Message: {alert.message}
"""
                for alert in alerts
            ]
        )

    else:

        alert_data = """
No recent alerts are available.
"""

    # --------------------------------------------------------
    # 9. AI Doctor instructions
    # --------------------------------------------------------

    doctor_instructions = """
You are the AI Doctor assistant inside a Diabetes AI Care
application.

Your job is to understand the user's question and answer it
naturally.

The user may ask:

1. GENERAL QUESTIONS

Example:
"What is diabetes?"
"What is insulin?"
"What foods contain carbohydrates?"

2. USER DATA QUESTIONS

Example:
"What is my latest glucose?"
"What was my last heart rate?"
"Show me my recent health readings."

3. COMBINED QUESTIONS

Example:
"My glucose is high. What does that mean?"
"My glucose is 210, what should I do?"
"Looking at my readings, what should I be careful about?"

Internally determine what information is relevant to the
question.

Use the user's health information only when it is relevant
to the question.

Do not unnecessarily repeat the user's personal information.

Never invent health readings or medical information.

If requested information is not available, clearly say that
the information is not available.

Give clear, understandable answers suitable for a general
user.

For medical questions:

- Do not claim to diagnose the user.
- Do not claim to replace a doctor.
- Do not prescribe prescription medication.
- Do not tell the user to change or stop prescribed
  medication.
- If symptoms or readings could indicate an emergency,
  advise the user to seek urgent medical care.
- For serious or persistent concerns, recommend consulting
  a qualified healthcare professional.

When discussing glucose or other readings, explain that
interpretation depends on factors such as timing, meals,
medications, and the individual's medical situation.

Keep answers concise but useful.
"""

    # --------------------------------------------------------
    # 10. Prepare user context
    # --------------------------------------------------------

    user_context = f"""
USER PROFILE
{profile_data}

LATEST HEALTH DATA
{latest_data}

RECENT HEALTH HISTORY
{history_data}

RECENT ALERTS
{alert_data}
"""

    # --------------------------------------------------------
    # 11. Send question to local Ollama
    # --------------------------------------------------------

    try:

        ollama_payload = {

            "model":
                "gemma3:4b",

            "messages": [

                {
                    "role":
                        "system",

                    "content":
                        doctor_instructions
                },

                {
                    "role":
                        "user",

                    "content": f"""
{user_context}

USER QUESTION:
{request.question}
"""
                }
            ],

            "stream":
                False
        }

        ollama_request = urllib.request.Request(

            "http://127.0.0.1:11434/api/chat",

            data=json.dumps(
                ollama_payload
            ).encode("utf-8"),

            headers={
                "Content-Type":
                    "application/json"
            },

            method="POST"
        )

        with urllib.request.urlopen(
            ollama_request,
            timeout=120
        ) as response:

            result = json.loads(
                response.read().decode(
                    "utf-8"
                )
            )

        answer = result[
            "message"
        ][
            "content"
        ]

        chat_history = ChatHistory(

            user_id=request.user_id,

            user_message=request.question,

            ai_response=answer
        )

        db.add(
            chat_history
        )

        db.commit()

        db.refresh(
            chat_history
        )

        return {
            "answer":
                answer
        }

    except urllib.error.URLError as e:

        print(
            "Ollama connection error:",
            e
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Unable to connect to Ollama. "
                "Please make sure Ollama is running."
            )
        )

    except Exception as e:

        print(
            "AI Doctor error:",
            e
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Unable to get a response "
                "from the AI Doctor."
            )
        )