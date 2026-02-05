import sqlite3
from pathlib import Path
from contextlib import contextmanager

DATABASE_PATH = Path(__file__).parent / "data" / "timetable.db"


@contextmanager
def get_connection():
    """Get database connection with proper context management"""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # Enable WAL mode for better concurrency
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    try:
        yield conn
    finally:
        conn.close()


def create_tables():
    """Create all required tables"""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Student Groups table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS student_group (
                group_id TEXT PRIMARY KEY,
                group_name TEXT NOT NULL,
                student_count INTEGER NOT NULL,
                advisor_1 TEXT,
                advisor_2 TEXT
            )
        """)
        
        # Teachers table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS teacher (
                teacher_id TEXT PRIMARY KEY,
                teacher_name TEXT NOT NULL,
                role TEXT,
                id_card TEXT,
                teaching_hours INTEGER DEFAULT 0
            )
        """)
        
        # Subjects table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS subject (
                subject_id TEXT PRIMARY KEY,
                subject_name TEXT NOT NULL,
                theory INTEGER NOT NULL DEFAULT 0,
                practice INTEGER NOT NULL DEFAULT 0,
                credit INTEGER NOT NULL DEFAULT 0
            )
        """)
        
        # Rooms table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS room (
                room_id TEXT PRIMARY KEY,
                room_name TEXT NOT NULL,
                type TEXT,
                capacity INTEGER DEFAULT 0
            )
        """)
        
        # Register table (group-subject relationship)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS register (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                UNIQUE(group_id, subject_id)
            )
        """)
        
        # Teach table (teacher-subject relationship)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS teach (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                UNIQUE(teacher_id, subject_id)
            )
        """)
        
        # Timeslots table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS timeslot (
                timeslot_id TEXT PRIMARY KEY,
                day TEXT NOT NULL,
                period INTEGER NOT NULL,
                start TEXT NOT NULL,
                end TEXT NOT NULL
            )
        """)
        
        # Generated schedule table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT NOT NULL,
                timeslot_id TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                teacher_id TEXT NOT NULL,
                room_id TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(group_id, timeslot_id)
            )
        """)
        
        conn.commit()


def clear_table(table_name: str) -> bool:
    """Clear all data from a table"""
    valid_tables = ['student_group', 'teacher', 'subject', 'room', 
                    'register', 'teach', 'timeslot', 'schedule']
    if table_name not in valid_tables:
        return False
    
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"DELETE FROM {table_name}")
        conn.commit()
    return True


def get_table_data(table_name: str) -> list[dict]:
    """Get all data from a table"""
    valid_tables = ['student_group', 'teacher', 'subject', 'room', 
                    'register', 'teach', 'timeslot', 'schedule']
    if table_name not in valid_tables:
        return []
    
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"SELECT * FROM {table_name}")
        rows = cursor.fetchall()
    
    return [dict(row) for row in rows]


def get_table_count(table_name: str) -> int:
    """Get count of rows in a table"""
    valid_tables = ['student_group', 'teacher', 'subject', 'room', 
                    'register', 'teach', 'timeslot', 'schedule']
    if table_name not in valid_tables:
        return 0
    
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        count = cursor.fetchone()[0]
    
    return count


def insert_schedule(schedule_entries: list[dict]) -> int:
    """Insert multiple schedule entries at once"""
    if not schedule_entries:
        return 0
    
    with get_connection() as conn:
        cursor = conn.cursor()
        inserted = 0
        for entry in schedule_entries:
            try:
                cursor.execute(
                    "INSERT INTO schedule (group_id, timeslot_id, subject_id, teacher_id, room_id) VALUES (?, ?, ?, ?, ?)",
                    (entry["group_id"], entry["timeslot_id"], entry["subject_id"], entry["teacher_id"], entry["room_id"])
                )
                inserted += 1
            except sqlite3.IntegrityError:
                pass  # Skip duplicates
        conn.commit()
    return inserted
