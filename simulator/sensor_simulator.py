import random
import time
import requests
import sqlite3
import os

# API endpoint
API_URL = "http://127.0.0.1:8000/api/health-data"

# Database path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "database", "diabetes.db")

# Simulator interval
INTERVAL = 5


# ==========================================
# FETCH ALL REGISTERED USERS
# ==========================================

def get_all_users():

    try:
        connection = sqlite3.connect(DB_PATH)

        cursor = connection.cursor()

        cursor.execute("SELECT id FROM users")

        users = [row[0] for row in cursor.fetchall()]

        connection.close()

        return users

    except Exception as error:
        print("Error fetching users:", error)
        return []


# ==========================================
# GENERATE DIFFERENT DATA FOR EACH USER
# ==========================================

def generate_sensor_data(user_id):

    return {
        "user_id": user_id,
        "glucose": round(random.uniform(80, 180), 1),
        "heart_rate": random.randint(60, 110),
        "temperature": round(random.uniform(36.0, 38.0), 1),
        "hydration": round(random.uniform(40, 90), 1)
    }


# ==========================================
# SEND DATA TO BACKEND
# ==========================================

def send_data(user_id):

    sensor_data = generate_sensor_data(user_id)

    try:

        response = requests.post(
            API_URL,
            json=sensor_data,
            timeout=10
        )

        print(f"\nUser ID: {user_id}")
        print("Generated readings:", sensor_data)
        print("Server status:", response.status_code)

        try:
            print("Response:", response.json())
        except ValueError:
            print("Response:", response.text)

    except requests.RequestException as error:

        print(f"Error sending data for User {user_id}: {error}")


# ==========================================
# MAIN SIMULATOR
# ==========================================

print("=" * 55)
print("       DIABETES AI CARE - AUTO SIMULATOR")
print("=" * 55)

known_users = set()

try:

    while True:

        current_users = set(get_all_users())

        # Identify newly registered users
        new_users = current_users - known_users

        for user_id in new_users:
            print(f"\nNew user detected! User ID: {user_id}")

        known_users = current_users

        if not current_users:

            print("\nNo registered users found.")

        else:

            print("\nRegistered users:", sorted(current_users))

            # Generate and send separate readings for every user
            for user_id in sorted(current_users):

                send_data(user_id)

        print("\n" + "-" * 55)
        print(f"Next readings will be generated in {INTERVAL} seconds.")

        time.sleep(INTERVAL)

except KeyboardInterrupt:

    print("\n\nSimulator stopped successfully.")