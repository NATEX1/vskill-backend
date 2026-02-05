from fastapi import APIRouter, UploadFile, File, HTTPException
from typing import Literal
import csv
import io

from database import get_connection, clear_table
from models.schemas import UploadResponse

router = APIRouter()

TABLE_CONFIGS = {
    "student_group": {
        "columns": ["group_id", "group_name", "student_count", "advisor_1", "advisor_2"],
        "required": ["group_id", "group_name", "student_count"],
        "insert_sql": "INSERT OR REPLACE INTO student_group (group_id, group_name, student_count, advisor_1, advisor_2) VALUES (?, ?, ?, ?, ?)"
    },
    "teacher": {
        "columns": ["teacher_id", "teacher_name", "role", "id_card", "teaching_hours"],
        "required": ["teacher_id", "teacher_name"],
        "insert_sql": "INSERT OR REPLACE INTO teacher (teacher_id, teacher_name, role, id_card, teaching_hours) VALUES (?, ?, ?, ?, ?)"
    },
    "subject": {
        "columns": ["subject_id", "subject_name", "theory", "practice", "credit"],
        "required": ["subject_id", "subject_name"],
        "insert_sql": "INSERT OR REPLACE INTO subject (subject_id, subject_name, theory, practice, credit) VALUES (?, ?, ?, ?, ?)"
    },
    "room": {
        "columns": ["room_id", "room_name", "type", "capacity"],
        "required": ["room_id", "room_name"],
        "insert_sql": "INSERT OR REPLACE INTO room (room_id, room_name, type, capacity) VALUES (?, ?, ?, ?)"
    },
    "register": {
        "columns": ["group_id", "subject_id"],
        "required": ["group_id", "subject_id"],
        "insert_sql": "INSERT OR REPLACE INTO register (group_id, subject_id) VALUES (?, ?)"
    },
    "teach": {
        "columns": ["teacher_id", "subject_id"],
        "required": ["teacher_id", "subject_id"],
        "insert_sql": "INSERT OR REPLACE INTO teach (teacher_id, subject_id) VALUES (?, ?)"
    },
    "timeslot": {
        "columns": ["timeslot_id", "day", "period", "start", "end"],
        "required": ["timeslot_id", "day", "period", "start", "end"],
        "insert_sql": "INSERT OR REPLACE INTO timeslot (timeslot_id, day, period, start, end) VALUES (?, ?, ?, ?, ?)"
    }
}

TableName = Literal["student_group", "teacher", "subject", "room", "register", "teach", "timeslot"]


@router.post("/upload/{table_name}", response_model=UploadResponse)
async def upload_csv(
    table_name: TableName,
    file: UploadFile = File(...)
):
    """Upload CSV file to specified table"""
    
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files are allowed")
    
    config = TABLE_CONFIGS.get(table_name)
    if not config:
        raise HTTPException(status_code=400, detail=f"Invalid table name: {table_name}")
    
    try:
        # Read file content
        content = await file.read()
        # Try different encodings
        try:
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = content.decode('tis-620')  # Thai encoding fallback
        
        # Parse CSV
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
        
        if not rows:
            return UploadResponse(
                success=False,
                message="ไฟล์ CSV ไม่มีข้อมูล",
                count=0,
                errors=["ไฟล์ว่างเปล่า"]
            )
        
        # Validate columns
        csv_columns = set(reader.fieldnames or [])
        required_columns = set(config["required"])
        missing = required_columns - csv_columns
        
        if missing:
            return UploadResponse(
                success=False,
                message=f"ไฟล์ CSV ขาด column ที่จำเป็น",
                count=0,
                errors=[f"ขาด column: {', '.join(missing)}"]
            )
        
        # Insert data using context manager
        errors = []
        inserted = 0
        
        with get_connection() as conn:
            cursor = conn.cursor()
            
            for i, row in enumerate(rows, start=2):  # Start from row 2 (header is row 1)
                try:
                    # Prepare values based on table columns
                    values = []
                    for col in config["columns"]:
                        val = row.get(col, "").strip() if row.get(col) else None
                        
                        # Type conversion for numeric fields
                        if col in ["student_count", "teaching_hours", "theory", "practice", "credit", "capacity", "period"]:
                            try:
                                val = int(val) if val else 0
                            except ValueError:
                                val = 0
                        
                        values.append(val)
                    
                    cursor.execute(config["insert_sql"], values)
                    inserted += 1
                    
                except Exception as e:
                    errors.append(f"แถวที่ {i}: {str(e)}")
            
            conn.commit()
        
        return UploadResponse(
            success=True,
            message=f"นำเข้าข้อมูลสำเร็จ {inserted} รายการ",
            count=inserted,
            errors=errors
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")


@router.get("/template/{table_name}")
async def get_template(table_name: TableName):
    """Get CSV template for a table"""
    config = TABLE_CONFIGS.get(table_name)
    if not config:
        raise HTTPException(status_code=400, detail=f"Invalid table name: {table_name}")
    
    return {
        "table": table_name,
        "columns": config["columns"],
        "required": config["required"]
    }
