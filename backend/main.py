from pathlib import Path
from winotify import Notification
from datetime import datetime, timedelta
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from pydantic import BaseModel
from pywebpush import webpush, WebPushException
import threading
import time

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

from backend.models import HealthReading, User, ChatHistory, Reminder, PushSubscription, ReminderNotificationLog

from backend.schemas import (
    HealthDataCreate,
    UserRegister,
    UserLogin,
    ProfileUpdate,
     ReminderCreate,
    PushSubscriptionCreate
)
from backend.nutrition import router as nutrition_router
from backend.nutrition import enforce_reply_language, _detect_reply_language


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

Base.metadata.create_all(bind=engine)

add_user_profile_columns()

app = FastAPI()
app.include_router(nutrition_router) 

# NEW: Start the reminder scheduler when FastAPI starts
@app.on_event("startup")
def start_reminder_scheduler():
    scheduler_thread = threading.Thread(
        target=reminder_scheduler_loop,
        daemon=True
    )
    scheduler_thread.start()
    print("Diabetes AI Care reminder scheduler started.")


# ============================================================
# AI DOCTOR REQUEST MODEL
# ============================================================

class AIDoctorRequest(BaseModel):
    user_id: int
    question: str
    language: str = "en"


class GlucoseEntryCreate(BaseModel):
    user_id: int
    glucose: float
    source: str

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

        
def _glucose_alert_for_value(glucose):
    if glucose < 54 or glucose > 250:
        return ("Critical", "Glucose value is in the configured critical prototype range.")
    if glucose < 70 or glucose > 180:
        return ("Warning", "Glucose value is outside the configured prototype range.")
    return None


def _push_user_alerts(user_id, detected_alerts, db, tag_prefix="health-alert"):
    if not detected_alerts:
        return
    subscriptions = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == user_id)
        .all()
    )
    for alert_type, message in detected_alerts:
        title = f"Diabetes AI Care - {alert_type}"
        for subscription in list(subscriptions):
            try:
                send_push_notification(
                    subscription=subscription,
                    title=title,
                    body=message,
                    tag=f"{tag_prefix}-{user_id}-{alert_type}-{message[:24]}",
                    url="/dashboard"
                )
            except WebPushException as error:
                print(f"Alert push failed for user {user_id}:", error)
                response = getattr(error, "response", None)
                if response is not None and response.status_code == 410:
                    db.delete(subscription)
                    db.commit()
                    subscriptions.remove(subscription)
            except Exception as error:
                print(f"Alert push failed for user {user_id}:", repr(error))
        try:
            send_windows_toast(title, message)
        except Exception:
            pass


@app.post("/api/glucose-entry")
def create_glucose_entry(
    data: GlucoseEntryCreate,
    db: Session = Depends(get_db)
):
    if data.source not in ("manual", "simulated"):
        raise HTTPException(
            status_code=400,
            detail="Source must be manual or simulated."
        )

    if not 20 <= data.glucose <= 600:
        raise HTTPException(
            status_code=400,
            detail="Enter glucose between 20 and 600 mg/dL."
        )

    entry = backend.models.GlucoseEntryRecord(
        user_id=data.user_id,
        glucose=data.glucose,
        source=data.source
    )

    db.add(entry)
    db.commit()
    db.refresh(entry)

    glucose_alert = _glucose_alert_for_value(data.glucose)
    if glucose_alert:
        alert_type, message = glucose_alert
        status = "Critical prototype alert range" if alert_type == "Critical" else "Warning prototype range"
        db.add(backend.models.Alert(
            user_id=data.user_id,
            alert_type=alert_type,
            message=message
        ))
        db.commit()
        _push_user_alerts(data.user_id, [glucose_alert], db, tag_prefix="glucose-alert")
    else:
        status = "No prototype threshold alert"

    notice = (
        "SIMULATED - NOT A REAL MEASUREMENT"
        if entry.source == "simulated"
        else "Manually entered value; verify against your glucometer."
    )

    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "glucose": entry.glucose,
        "source": entry.source,
        "timestamp": str(entry.timestamp),
        "status": status,
        "notice": notice
    }


@app.get("/api/glucose-entry/{user_id}")
def get_glucose_entries(
    user_id: int,
    db: Session = Depends(get_db)
):
    entries = (
        db.query(backend.models.GlucoseEntryRecord)
        .filter(
            backend.models.GlucoseEntryRecord.user_id == user_id
        )
        .order_by(
            backend.models.GlucoseEntryRecord.id.desc()
        )
        .limit(50)
        .all()
    )

    return [
        {
            "id": entry.id,
            "glucose": entry.glucose,
            "source": entry.source,
            "timestamp": str(entry.timestamp)
        }
        for entry in entries
    ]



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
# LATEST GLUCOSE (SIMULATOR + MANUAL)
# ============================================================

def get_latest_glucose_reading(
    user_id: int,
    db: Session
):
    latest_health = (
        db.query(HealthReading)
        .filter(HealthReading.user_id == user_id)
        .order_by(
            HealthReading.timestamp.desc(),
            HealthReading.id.desc()
        )
        .first()
    )

    latest_entry = (
        db.query(backend.models.GlucoseEntryRecord)
        .filter(
            backend.models.GlucoseEntryRecord.user_id == user_id
        )
        .order_by(
            backend.models.GlucoseEntryRecord.timestamp.desc(),
            backend.models.GlucoseEntryRecord.id.desc()
        )
        .first()
    )

    candidates = []

    if latest_health is not None and latest_health.glucose is not None:
        candidates.append(
            {
                "glucose": latest_health.glucose,
                "source": "simulator",
                "timestamp": latest_health.timestamp,
                "id": latest_health.id
            }
        )

    if latest_entry is not None and latest_entry.glucose is not None:
        candidates.append(
            {
                "glucose": latest_entry.glucose,
                "source": latest_entry.source,
                "timestamp": latest_entry.timestamp,
                "id": latest_entry.id
            }
        )

    if not candidates:
        return None

    def sort_key(item):
        ts = item.get("timestamp")
        if ts is None:
            ts_key = datetime.min
        elif isinstance(ts, str):
            try:
                ts_key = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except Exception:
                ts_key = datetime.min
        else:
            ts_key = ts
            # normalize tz-aware/naive for safe comparison
            if getattr(ts_key, "tzinfo", None) is not None:
                try:
                    ts_key = ts_key.replace(tzinfo=None)
                except Exception:
                    pass
        return (ts_key, item.get("id", 0))

    candidates.sort(key=sort_key)
    return candidates[-1]


@app.get("/api/latest-glucose/{user_id}")
def latest_glucose(
    user_id: int,
    db: Session = Depends(get_db)
):
    reading = get_latest_glucose_reading(user_id, db)

    if reading is None:
        return {
            "message": "No glucose reading available yet"
        }

    return {
        "user_id": user_id,
        "glucose": reading["glucose"],
        "source": reading["source"],
        "timestamp": str(reading["timestamp"])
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

@app.get("/medications-appointments")
def medications_appointments():
    return FileResponse("frontend/medications-appointments.html")


@app.get("/ai-doctor")
def ai_doctor():
    return FileResponse("frontend/ai_doctor.html")

@app.get("/nutrition")
def nutrition():
    return FileResponse("frontend/nutrition.html")


SW_JS = """
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

self.addEventListener("push", event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; }
  catch (e) { data = { body: event.data ? event.data.text() : "" }; }
  const options = {
    body: data.body || data.message || "You have a reminder.",
    tag: data.tag || ("reminder-" + (data.id || Date.now())),
    data: { url: data.url || "/monitoring#reminders" },
    requireInteraction: true
  };
  event.waitUntil(self.registration.showNotification(data.title || "Diabetes AI Care", options));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/monitoring#reminders";
  event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(list => {
    for (const c of list) { if ("focus" in c) { c.navigate(url).catch(() => {}); return c.focus(); } }
    return self.clients.openWindow(url);
  }));
});
"""

@app.get("/sw.js")
def service_worker():
    return Response(SW_JS, media_type="application/javascript",
                    headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/service-worker.js")
def serve_service_worker():
    worker_path = (
        Path(__file__).resolve().parent.parent
        / "frontend"
        / "service-worker.js"
    )

    return FileResponse(
        worker_path,
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/"}
    )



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

    _push_user_alerts(data.user_id, detected_alerts, db, tag_prefix="health-alert")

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
    user_id: int | None = None,
    db: Session = Depends(get_db)
):
    query = db.query(HealthReading)
    if user_id is not None:
        query = query.filter(HealthReading.user_id == user_id)

    latest_reading = (
        query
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

def _downsample_readings(readings, max_points):
    if len(readings) <= max_points:
        return readings

    sampled = []
    last_index = len(readings) - 1
    # Evenly spaced picks across the full range (keeps earliest/latest and spreads dates/times).
    for i in range(max_points):
        idx = round(i * last_index / (max_points - 1))
        sampled.append(readings[idx])

    # Deduplicate in case rounding picked the same index (small lists)
    deduped = []
    seen = set()
    for r in sampled:
        rid = getattr(r, "id", None)
        if rid in seen:
            continue
        seen.add(rid)
        deduped.append(r)
    return deduped


@app.get("/api/health-history")
def get_health_history(
    user_id: int | None = None,
    limit: int = 48,
    db: Session = Depends(get_db)
):
    query = db.query(HealthReading)
    if user_id is not None:
        query = query.filter(HealthReading.user_id == user_id)

    max_points = max(10, min(limit, 120))

    # Fetch full history for the user so charts can span multiple days/times.
    # (Simulator logs every 5s; we downsample evenly for varied hover points.)
    readings = (
        query
        .order_by(
            HealthReading.timestamp.asc(),
            HealthReading.id.asc()
        )
        .all()
    )

    # Safety cap for the all-users case
    if user_id is None and len(readings) > 5000:
        readings = _downsample_readings(readings, 5000)

    readings = _downsample_readings(readings, max_points)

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
    user_id: int | None = None,
    limit: int = 10,
    db: Session = Depends(get_db)
):
    query = db.query(backend.models.Alert)
    if user_id is not None:
        query = query.filter(backend.models.Alert.user_id == user_id)

    limit = max(1, min(limit, 100))
    alerts = (
        query
        .order_by(backend.models.Alert.id.desc())
        .limit(limit)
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

def is_probable_retinal_fundus(image: Image.Image) -> bool:
    import numpy as np

    img = image.convert("RGB").resize((256, 256))
    arr = np.asarray(img).astype("float32")
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    gray = 0.299 * r + 0.587 * g + 0.114 * b

    r_mean = float(r.mean())
    g_mean = float(g.mean())
    b_mean = float(b.mean())
    std_gray = float(gray.std())

    # basic color/contrast sanity
    if std_gray < 18:
        return False
    if r_mean < 35 or r_mean < g_mean * 1.03 or r_mean < b_mean * 1.05:
        return False

    h, w = gray.shape
    yy, xx = np.ogrid[:h, :w]
    cy, cx = h / 2.0, w / 2.0
    dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    max_r = min(h, w) / 2.0

    center = dist <= (0.35 * max_r)
    ring = (dist >= (0.45 * max_r)) & (dist <= (0.82 * max_r))
    corners = dist >= (0.92 * max_r)

    center_mean = float(gray[center].mean())
    ring_mean = float(gray[ring].mean())
    corner_mean = float(gray[corners].mean()) if np.any(corners) else 255.0
    bright_frac = float((gray > 18).mean())

    # fundus photos are a bright circular field with darker surround/corners
    if bright_frac < 0.20 or bright_frac > 0.995:
        return False
    if center_mean < 45 or ring_mean < 25:
        return False
    if corner_mean > center_mean * 0.90:
        return False
    if corner_mean > ring_mean * 0.98:
        return False

    # reject very "flat" non-fundus images
    if float(np.median(np.abs(gray - np.median(gray)))) < 6:
        return False

    return True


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
    # 4. Validate retinal fundus image
    # --------------------------------------------------------

    try:
        is_retinal = is_probable_retinal_fundus(image)
    except Exception as e:
        print("DR validation error:", e)
        is_retinal = False

    if not is_retinal:
        raise HTTPException(
            status_code=400,
            detail="This is not a human retinal image. Please upload a proper retinal image."
        )

    # --------------------------------------------------------
    # 5. Preprocess image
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
    language: str | None = None,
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

    if language and language != "en":
        chats = [
            chat for chat in chats
            if _detect_reply_language(chat.ai_response) == language
        ]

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

    latest_glucose = get_latest_glucose_reading(
        request.user_id,
        db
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

    if latest_reading or latest_glucose:

        glucose_value = (
            latest_glucose["glucose"]
            if latest_glucose
            else latest_reading.glucose
        )
        glucose_source = (
            latest_glucose["source"]
            if latest_glucose
            else "simulator"
        )
        glucose_timestamp = (
            latest_glucose["timestamp"]
            if latest_glucose
            else latest_reading.timestamp
        )

        heart_rate = (
            latest_reading.heart_rate
            if latest_reading
            else "Not available"
        )
        temperature = (
            latest_reading.temperature
            if latest_reading
            else "Not available"
        )
        hydration = (
            latest_reading.hydration
            if latest_reading
            else "Not available"
        )
        vitals_timestamp = (
            latest_reading.timestamp
            if latest_reading
            else "Not available"
        )

        latest_data = f"""
Latest glucose reading (most recent across simulator and manual entry):
Glucose: {glucose_value}
Source: {glucose_source}
Glucose timestamp: {glucose_timestamp}

Latest vitals reading (simulator):
Heart rate: {heart_rate}
Temperature: {temperature}
Hydration: {hydration}
Vitals timestamp: {vitals_timestamp}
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

    language_names = {
        "en": "English (Latin script)",
        "hi": "Hindi (Devanagari script)",
        "kn": "Kannada (Kannada script)",
        "ta": "Tamil (Tamil script)",
        "te": "Telugu (Telugu script)",
        "ml": "Malayalam (Malayalam script)"
    }
    language_code = (request.language or "en").lower()
    if language_code not in language_names:
        language_code = "en"
    answer_language = language_names[language_code]

    doctor_instructions = f"""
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

LANGUAGE RULES (VERY IMPORTANT - THE SINGLE MOST IMPORTANT RULE):
- Your entire reply, from the first word to the last word, MUST be written in {answer_language} ONLY.
- NEVER switch, mix, or alternate between languages anywhere in the reply. Do not write a sentence, phrase, heading, or word in English or any other language.
- Even if the user's question, the health data, or the labels below are in English or another language, still answer completely in {answer_language}.
- The ONLY characters allowed from other languages are digits and measurement units/symbols (for example: 120, mg/dL, %, °C, bpm). Everything else must be in {answer_language}.
- Do not include English translations, parenthetical English glosses, or English medical terms. Express medical terms in {answer_language}.
- If the user explicitly asks for a specific language, use that language consistently for the whole reply, never mixing it with another.
- Write exactly one consistent language throughout. No code-switching. No bilingual text.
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

ANSWER LANGUAGE:
{answer_language} (reply fully in this language only)
"""
                },

                {
                    "role":
                        "system",

                    "content":
                        (
                            "FINAL REMINDER: Write your entire response in "
                            f"{answer_language} only. Do not mix in English "
                            "or any other language, not even a single word, "
                            "except numbers and measurement units. Never "
                            "switch languages partway through the answer."
                        )
                }
            ],

            "stream":
                False,

            "options": {
                "temperature":
                    0.1
            }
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

        answer = enforce_reply_language(
            answer,
            language_code,
            answer_language
        )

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

    except (urllib.error.URLError, TimeoutError) as e:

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

        # ============================================================
# MEDICATION AND APPOINTMENT REMINDER API
# ============================================================

class ReminderCreate(BaseModel):
    user_id: int
    reminder_type: str
    title: str
    description: str | None = None
    medicine_name: str | None = None
    dosage: str | None = None
    food_instruction: str | None = None
    scheduled_at: datetime
    recurrence: str = "none"


@app.post("/api/reminders")
def create_reminder(data: ReminderCreate, db: Session = Depends(get_db)):
    if data.reminder_type not in ["medication", "appointment"]:
        raise HTTPException(
            status_code=400,
            detail="Type must be medication or appointment"
        )

    if data.recurrence not in ["none", "daily", "weekly"]:
        raise HTTPException(
            status_code=400,
            detail="Recurrence must be none, daily, or weekly"
        )

    user = db.query(User).filter(User.id == data.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    reminder = Reminder(
        user_id=data.user_id,
        reminder_type=data.reminder_type,
        title=data.title,
        description=data.description,
        medicine_name=data.medicine_name,
        dosage=data.dosage,
        food_instruction=data.food_instruction,
        scheduled_at=data.scheduled_at,
        recurrence=data.recurrence,
        status="active"
    )

    db.add(reminder)
    db.commit()
    db.refresh(reminder)

    return {
        "message": "Reminder created successfully",
        "reminder": {
            "id": reminder.id,
            "user_id": reminder.user_id,
            "reminder_type": reminder.reminder_type,
            "title": reminder.title,
            "description": reminder.description,
            "medicine_name": reminder.medicine_name,
            "dosage": reminder.dosage,
            "food_instruction": reminder.food_instruction,
            "scheduled_at": reminder.scheduled_at.isoformat(),
            "recurrence": reminder.recurrence,
            "status": reminder.status
        }
    }


@app.get("/api/reminders/{user_id}")
def get_reminders(user_id: int, db: Session = Depends(get_db)):
    reminders = (
        db.query(Reminder)
        .filter(Reminder.user_id == user_id)
        .order_by(Reminder.scheduled_at.asc())
        .all()
    )

    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "reminder_type": r.reminder_type,
            "title": r.title,
            "description": r.description,
            "medicine_name": r.medicine_name,
            "dosage": r.dosage,
            "food_instruction": r.food_instruction,
            "scheduled_at": r.scheduled_at.isoformat(),
            "recurrence": r.recurrence,
            "status": r.status
        }
        for r in reminders
    ]


@app.put("/api/reminders/{reminder_id}/status")
def update_reminder_status(
    reminder_id: int,
    status: str,
    user_id: int,
    db: Session = Depends(get_db)
):
    if status not in ["active", "completed", "cancelled"]:
        raise HTTPException(
            status_code=400,
            detail="Status must be active, completed, or cancelled"
        )

    reminder = (
        db.query(Reminder)
        .filter(
            Reminder.id == reminder_id,
            Reminder.user_id == user_id
        )
        .first()
    )

    if not reminder:
        raise HTTPException(status_code=404, detail="Reminder not found")

    reminder.status = status
    db.commit()

    return {"message": "Reminder status updated", "status": status}



@app.post("/api/push-subscriptions")
def save_push_subscription(
    data: PushSubscriptionCreate,
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == data.user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Update the existing subscription for this user.
    existing = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == data.user_id)
        .first()
    )

    if existing:
        existing.endpoint = data.endpoint
        existing.p256dh_key = data.p256dh_key
        existing.auth_key = data.auth_key
    else:
        subscription = PushSubscription(
            user_id=data.user_id,
            endpoint=data.endpoint,
            p256dh_key=data.p256dh_key,
            auth_key=data.auth_key
        )
        db.add(subscription)

    db.commit()

    return {"message": "Push subscription saved successfully"}



@app.get("/api/push-public-key")
def get_push_public_key():
    public_key_path = (
        Path(__file__).resolve().parent / "vapid_public.txt"
    )

    if not public_key_path.exists():
        raise HTTPException(
            status_code=500,
            detail="Public push key file not found."
        )

    return {"publicKey": public_key_path.read_text().strip()}

# NEW: Send a browser push notification
def send_push_notification(subscription, title, body, tag, url="/monitoring"):
    private_key_path = (
        Path(__file__).resolve().parent
        / "vapid_private.pem"
    )

    if not private_key_path.exists():
        raise RuntimeError(
            "VAPID private key file was not found."
        )

    subscription_info = {
        "endpoint": subscription.endpoint,
        "keys": {
            "p256dh": subscription.p256dh_key,
            "auth": subscription.auth_key
        }
    }

    payload = {
        "title": title,
        "body": body,
        "tag": tag,
        "url": url
    }

    webpush(
        subscription_info=subscription_info,
        data=json.dumps(payload),
        vapid_private_key=str(private_key_path),
        vapid_claims={
            "sub": "mailto:test@gmail.com"
        },
        ttl=300
    )
def send_windows_toast(title, message):
    try:
        toast = Notification(
            app_id="Diabetes AI Care",
            title=title,
            msg=message
        )
        toast.show()
        print("Windows reminder notification displayed:", title)
    except Exception as error:
        print("Windows notification error:", repr(error))

# TEMPORARY: Test browser push notifications
@app.post("/api/test-push/{user_id}")
def test_push_notification(
    user_id: int,
    db: Session = Depends(get_db)
):
    subscription = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == user_id)
        .first()
    )

    if not subscription:
        raise HTTPException(
            status_code=404,
            detail="No saved push subscription found for this user."
        )

    try:
        send_push_notification(
            subscription=subscription,
            title="Diabetes AI Care — Test",
            body="Your browser push notifications are working!",
            tag="diabetes-ai-test"
        )

    except WebPushException as error:
        print("Push delivery error:", error)
        raise HTTPException(
            status_code=502,
            detail="Push delivery failed. Check the server terminal."
        )

    return {"message": "Test push notification sent."}


# NEW: Check and send scheduled medication/appointment reminders
def check_due_reminders():
    db = SessionLocal()

    try:
        now = datetime.now()

        due_reminders = (
            db.query(Reminder)
            .filter(
                Reminder.status == "active",
                Reminder.scheduled_at <= now
            )
            .all()
        )

        for reminder in due_reminders:
            # Identify this specific scheduled occurrence.
            scheduled_time = reminder.scheduled_at

            if scheduled_time.tzinfo is not None:
                scheduled_key = scheduled_time.isoformat()
            else:
                scheduled_key = scheduled_time.isoformat()

            already_sent = (
                db.query(ReminderNotificationLog)
                .filter(
                    ReminderNotificationLog.reminder_id == reminder.id,
                    ReminderNotificationLog.scheduled_for == scheduled_key
                )
                .first()
            )

            if already_sent:
                continue

            subscriptions = (
                db.query(PushSubscription)
                .filter(
                    PushSubscription.user_id == reminder.user_id
                )
                .all()
            )

            if not subscriptions:
                continue

            title = reminder.title or "Diabetes AI Care Reminder"

            details = []
            if reminder.medicine_name:
                details.append(f"Medicine: {reminder.medicine_name}")
            if reminder.dosage:
                details.append(f"Dosage: {reminder.dosage}")
            if reminder.food_instruction:
                details.append(reminder.food_instruction)
            if reminder.description:
                details.append(reminder.description)

            body = " | ".join(details) or "You have a scheduled reminder."

            delivered = False

            for subscription in subscriptions:
                try:
                    send_push_notification(
                        subscription=subscription,
                        title=title,
                        body=body,
                        tag=f"reminder-{reminder.id}-{scheduled_key}"
                    )
                    delivered = True

    
                except WebPushException as error:
                    print(
                        f"Reminder push failed for reminder {reminder.id}:",
                        error
                    )

                    response = getattr(error, "response", None)

                    if response is not None and response.status_code == 410:
                        db.delete(subscription)
                        db.commit()
                        print(
                            f"Removed expired push subscription {subscription.id}."
                        )


            # Log only when at least one push was accepted.
            if delivered:
                send_windows_toast("Diabetes AI Care Reminder", body)
                db.add(
                    ReminderNotificationLog(
                        reminder_id=reminder.id,
                        scheduled_for=scheduled_key
                    )
                )

                # Advance recurring reminders to their next occurrence.
                if reminder.recurrence == "daily":
                    while reminder.scheduled_at <= now:
                        reminder.scheduled_at += timedelta(days=1)

                elif reminder.recurrence == "weekly":
                    while reminder.scheduled_at <= now:
                        reminder.scheduled_at += timedelta(weeks=1)

                db.commit()

    except Exception as error:
        db.rollback()
        print("Reminder scheduler error:", error)

    finally:
        db.close()


# NEW: Run the reminder check repeatedly in the background.

def reminder_scheduler_loop():
    while True:
        try:
            print("Reminder scheduler: checking due reminders...")
            check_due_reminders()
        except Exception as error:
            print("Reminder scheduler error:", repr(error))

        time.sleep(15)



