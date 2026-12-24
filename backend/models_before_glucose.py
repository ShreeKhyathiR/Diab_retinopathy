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