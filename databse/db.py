import sqlite3
from typing import List, Dict, Optional
import logging

logger = logging.getLogger(__name__)

DB_PATH = "/app/technicians.db"

def init_database():
    """Create tables if they don't exist"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Technicians table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS technicians (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            specialties TEXT NOT NULL
        )
    """)
    
    # Service areas (zip codes each tech covers)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS service_areas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            technician_id INTEGER,
            zip_code TEXT NOT NULL,
            FOREIGN KEY (technician_id) REFERENCES technicians(id)
        )
    """)
    
    # Availability slots
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            technician_id INTEGER,
            day_of_week TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            is_available INTEGER DEFAULT 1,
            FOREIGN KEY (technician_id) REFERENCES technicians(id)
        )
    """)

    # Booked appointments
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_phone TEXT NOT NULL,
            technician_id INTEGER NOT NULL,
            technician_name TEXT NOT NULL,
            day_of_week TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (technician_id) REFERENCES technicians(id)
        )
    """)
    
    conn.commit()
    conn.close()
    logger.info("✅ Database initialized")

# Initialize on import
init_database()
def seed_sample_data():
    """Add sample technicians if database is empty"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Check if we already have data
    cursor.execute("SELECT COUNT(*) FROM technicians")
    if cursor.fetchone()[0] > 0:
        conn.close()
        logger.info("Database already has data, skipping seed")
        return
    
    # Add technicians
    technicians = [
        ("John Smith", "555-0101", "washer,dryer,dishwasher"),
        ("Maria Garcia", "555-0102", "refrigerator,freezer,oven"),
        ("David Chen", "555-0103", "washer,dryer,refrigerator,dishwasher"),
        ("Sarah Johnson", "555-0104", "oven,stove,dishwasher"),
        ("Michael Brown", "555-0105", "washer,dryer,refrigerator,oven,dishwasher"),
        ("Lisa Anderson", "555-0106", "television,electronics"),
        ("Robert Taylor", "555-0107", "refrigerator,freezer"),
        ("Jennifer Lee", "555-0108", "washer,dryer,oven"),
    ]
    
    for name, phone, specialties in technicians:
        cursor.execute(
            "INSERT INTO technicians (name, phone, specialties) VALUES (?, ?, ?)",
            (name, phone, specialties)
        )
    
    # Add service areas (zip codes)
    # Fort Worth area zip codes: 76101-76179
    service_areas = [
        (1, "76101"), (1, "76102"), (1, "76103"),  # John - downtown
        (2, "76104"), (2, "76105"), (2, "76106"),  # Maria - central
        (3, "76107"), (3, "76108"), (3, "76109"),  # David - west
        (4, "76110"), (4, "76111"), (4, "76112"),  # Sarah - east
        (5, "76115"), (5, "76116"), (5, "76117"),  # Michael - south
        (6, "76118"), (6, "76119"), (6, "76120"),  # Lisa - north
        (7, "76131"), (7, "76132"), (7, "76133"),  # Robert - southwest
        (8, "76140"), (8, "76148"), (8, "76177"),  # Jennifer - far west
    ]
    
    for tech_id, zip_code in service_areas:
        cursor.execute(
            "INSERT INTO service_areas (technician_id, zip_code) VALUES (?, ?)",
            (tech_id, zip_code)
        )
    
    # Add availability (simple: Monday-Friday, 9AM-5PM slots)
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    times = ["9:00 AM", "11:00 AM", "1:00 PM", "3:00 PM"]
    
    for tech_id in range(1, 9):  # 8 technicians
        for day in days:
            for time in times:
                cursor.execute(
                    "INSERT INTO availability (technician_id, day_of_week, time_slot, is_available) VALUES (?, ?, ?, 1)",
                    (tech_id, day, time)
                )
    
    conn.commit()
    conn.close()
    logger.info("✅ Sample data added to database")

# Call it after init
seed_sample_data()

def find_technician(zip_code: str, appliance_type: str) -> Optional[Dict]:
    """Find available technician for zip code and appliance type"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Normalize appliance type
    appliance_map = {
        'washer': 'washer',
        'washing machine': 'washer',
        'dryer': 'dryer',
        'refrigerator': 'refrigerator',
        'fridge': 'refrigerator',
        'dishwasher': 'dishwasher',
        'oven': 'oven',
        'stove': 'oven',
        'television': 'television',
        'tv': 'television',
    }
    
    normalized_appliance = appliance_map.get(appliance_type.lower(), appliance_type)
    
    # Find technicians who serve this zip and have this specialty
    query = """
        SELECT DISTINCT t.id, t.name, t.phone, t.specialties
        FROM technicians t
        JOIN service_areas sa ON t.id = sa.technician_id
        WHERE sa.zip_code = ?
        AND t.specialties LIKE ?
    """
    
    cursor.execute(query, (zip_code, f'%{normalized_appliance}%'))
    result = cursor.fetchone()
    
    if result:
        tech_id, name, phone, specialties = result
        
        # Get available time slots for this technician
        cursor.execute("""
            SELECT day_of_week, time_slot 
            FROM availability 
            WHERE technician_id = ? AND is_available = 1
            LIMIT 3
        """, (tech_id,))
        
        slots = cursor.fetchall()
        
        conn.close()
        
        return {
            'id': tech_id,
            'name': name,
            'phone': phone,
            'specialties': specialties,
            'available_slots': [f"{day} at {time}" for day, time in slots]
        }
    
    conn.close()
    return None

def book_appointment(
    customer_phone: str,
    technician_id: int,
    technician_name: str,
    day_of_week: str,
    time_slot: str,
) -> Optional[Dict]:
    """Save a booking and mark that availability slot as taken."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO appointments (customer_phone, technician_id, technician_name, day_of_week, time_slot)
            VALUES (?, ?, ?, ?, ?)
            """,
            (customer_phone, technician_id, technician_name, day_of_week, time_slot),
        )
        appointment_id = cursor.lastrowid

        cursor.execute(
            """
            UPDATE availability SET is_available = 0
            WHERE technician_id = ? AND day_of_week = ? AND time_slot = ?
            """,
            (technician_id, day_of_week, time_slot),
        )

        conn.commit()
        logger.info(f"✅ Appointment {appointment_id} booked: {technician_name} on {day_of_week} at {time_slot}")
        return {
            "id": appointment_id,
            "customer_phone": customer_phone,
            "technician_id": technician_id,
            "technician_name": technician_name,
            "day_of_week": day_of_week,
            "time_slot": time_slot,
        }
    except Exception as e:
        conn.rollback()
        logger.error(f"Error booking appointment: {e}")
        return None
    finally:
        conn.close()


def get_all_appointments() -> List[Dict]:
    """Get all appointments (for testing)"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        "SELECT id, customer_phone, technician_id, technician_name, day_of_week, time_slot, created_at FROM appointments"
    )
    appointments = []
    for row in cursor.fetchall():
        appointments.append({
            'id': row[0],
            'customer_phone': row[1],
            'technician_id': row[2],
            'technician_name': row[3],
            'day_of_week': row[4],
            'time_slot': row[5],
            'created_at': row[6],
        })

    conn.close()
    return appointments


def get_all_technicians() -> List[Dict]:
    """Get all technicians (for testing)"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, name, phone, specialties FROM technicians")
    techs = []
    for row in cursor.fetchall():
        techs.append({
            'id': row[0],
            'name': row[1],
            'phone': row[2],
            'specialties': row[3]
        })
    
    conn.close()
    return techs