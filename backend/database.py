from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = "sqlite:///./database/diabetes.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

def add_user_profile_columns():
    from sqlalchemy import text

    with engine.connect() as connection:
        columns = connection.execute(
            text("PRAGMA table_info(users)")
        ).fetchall()

        existing_columns = [
            column[1] for column in columns
        ]

        new_columns = {
            "age": "INTEGER",
            "sex": "TEXT",
            "height": "REAL",
            "weight": "REAL"
        }

        for column_name, column_type in new_columns.items():
            if column_name not in existing_columns:
                connection.execute(
                    text(
                        f"ALTER TABLE users "
                        f"ADD COLUMN {column_name} {column_type}"
                    )
                )

        connection.commit()