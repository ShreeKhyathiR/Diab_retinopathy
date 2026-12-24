from datetime import datetime
from pydantic import BaseModel, EmailStr
from typing import Literal


class HealthDataCreate(BaseModel):
    user_id: int

    glucose: float
    heart_rate: float
    temperature: float
    hydration: float


class UserRegister(BaseModel):
    name: str
    email: EmailStr
    password: str

    age: int | None = None
    sex: str | None = None
    height: float | None = None
    weight: float | None = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str

class ProfileUpdate(BaseModel):
    age: int | None = None
    sex: str | None = None
    height: float | None = None
    weight: float | None = None


class ReminderCreate(BaseModel):
    user_id: int
    reminder_type: Literal["medication", "appointment"]
    title: str
    description: str | None = None
    medicine_name: str | None = None
    dosage: str | None = None
    food_instruction: str | None = None
    scheduled_at: datetime
    recurrence: Literal["none", "daily", "weekly"] = "none"


class PushSubscriptionCreate(BaseModel):
    user_id: int
    endpoint: str
    p256dh_key: str
    auth_key: str


