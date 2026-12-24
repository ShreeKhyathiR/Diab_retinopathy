
from sqlalchemy import Column, Integer, String, Float, DateTime, Text
from sqlalchemy.sql import func

from backend.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String, nullable=False)

    email = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    password = Column(String, nullable=False)

    age = Column(Integer, nullable=True)

    sex = Column(String, nullable=True)

    height = Column(Float, nullable=True)

    weight = Column(Float, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class HealthReading(Base):
    __tablename__ = "health_readings"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, nullable=False)

    glucose = Column(Float)

    heart_rate = Column(Float)

    temperature = Column(Float)

    hydration = Column(Float)

    timestamp = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class DRResult(Base):
    __tablename__ = "dr_results"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, nullable=False)

    image_path = Column(String)

    predicted_stage = Column(String)

    risk_level = Column(String)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class DailyMonitoring(Base):
    __tablename__ = "daily_monitoring"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, nullable=False)

    breakfast = Column(Text)

    lunch = Column(Text)

    dinner = Column(Text)

    exercise = Column(Text)

    activity = Column(Text)

    sleep = Column(Text)

    notes = Column(Text)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, nullable=False)

    alert_type = Column(String)

    message = Column(Text)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class ChatHistory(Base):
    __tablename__ = "chat_history"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, nullable=False)

    user_message = Column(Text)

    ai_response = Column(Text)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class GlucoseEntryRecord(Base):
    __tablename__ = "glucose_entry_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    glucose = Column(Float, nullable=False)
    source = Column(String, nullable=False)
    timestamp = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# NEW MODEL: Medication and appointment reminders
class Reminder(Base):
    __tablename__ = "reminders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)

    reminder_type = Column(String, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)

    # Used for medication reminders
    medicine_name = Column(String, nullable=True)
    dosage = Column(String, nullable=True)
    food_instruction = Column(String, nullable=True)

    # Date and time of the next scheduled reminder
    scheduled_at = Column(DateTime(timezone=True), nullable=False)

    # Optional recurrence: none, daily, weekly
    recurrence = Column(String, nullable=False, default="none")

    # Active, completed, cancelled
    status = Column(String, nullable=False, default="active")

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# NEW MODEL: Browser push notification subscriptions
class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)

    endpoint = Column(Text, nullable=False, unique=True)
    p256dh_key = Column(Text, nullable=False)
    auth_key = Column(Text, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

# NEW MODEL: Track sent reminder notifications
class ReminderNotificationLog(Base):
    __tablename__ = "reminder_notification_logs"

    id = Column(Integer, primary_key=True, index=True)
    reminder_id = Column(Integer, nullable=False, index=True)
    scheduled_for = Column(String, nullable=False)
    sent_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
