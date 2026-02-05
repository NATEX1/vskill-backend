from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from typing import Literal
import io

from database import get_table_data, clear_table, insert_schedule
from models.schemas import ScheduleResult, ValidationResult
from services.validator import DataValidator
from services.exporter import ExportService
from scheduler.heuristic import HeuristicScheduler

router = APIRouter()


@router.get("/validate", response_model=ValidationResult)
async def validate_data():
    """Validate all data before scheduling"""
    validator = DataValidator()
    result = validator.validate_all()
    return result


@router.post("/schedule/generate", response_model=ScheduleResult)
async def generate_schedule():
    """Generate timetable using heuristic algorithm"""
    # First validate data
    validator = DataValidator()
    validation = validator.validate_all()
    
    if not validation.valid:
        return ScheduleResult(
            success=False,
            message="ข้อมูลไม่ผ่านการตรวจสอบ กรุณาแก้ไขก่อนจัดตาราง",
            schedule=[],
            stats={"validation_errors": len(validation.errors)}
        )
    
    try:
        # Clear existing schedule
        clear_table("schedule")
        
        # Load data
        groups = get_table_data("student_group")
        teachers = get_table_data("teacher")
        subjects = get_table_data("subject")
        rooms = get_table_data("room")
        registers = get_table_data("register")
        teaches = get_table_data("teach")
        timeslots = get_table_data("timeslot")
        
        # Run heuristic algorithm
        scheduler = HeuristicScheduler(
            groups=groups,
            teachers=teachers,
            subjects=subjects,
            rooms=rooms,
            registers=registers,
            teaches=teaches,
            timeslots=timeslots
        )
        
        schedule = scheduler.run()
        stats = scheduler.get_stats()
        
        if not schedule:
            return ScheduleResult(
                success=False,
                message="ไม่สามารถจัดตารางได้ อาจมีข้อจำกัดที่ขัดแย้งกัน",
                schedule=[],
                stats=stats
            )
        
        # Save to database
        inserted = insert_schedule(schedule)
        
        return ScheduleResult(
            success=True,
            message=f"จัดตารางสำเร็จ {inserted} รายการ",
            schedule=schedule,
            stats=stats
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating schedule: {str(e)}")


@router.get("/schedule")
async def get_schedule(
    group_id: str = None,
    teacher_id: str = None,
    room_id: str = None,
    day: str = None
):
    """Get generated schedule with optional filters"""
    schedule = get_table_data("schedule")
    print(f"[DEBUG] Raw schedule count: {len(schedule)}")
    
    # Apply filters
    if group_id:
        schedule = [s for s in schedule if s["group_id"] == group_id]
    if teacher_id:
        schedule = [s for s in schedule if s["teacher_id"] == teacher_id]
    if room_id:
        schedule = [s for s in schedule if s["room_id"] == room_id]
    
    # Join with timeslot data - support both string and int keys
    timeslots_raw = get_table_data("timeslot")
    timeslots = {}
    for t in timeslots_raw:
        timeslots[t["timeslot_id"]] = t
        timeslots[str(t["timeslot_id"])] = t  # Also add string version
        if isinstance(t["timeslot_id"], str) and t["timeslot_id"].isdigit():
            timeslots[int(t["timeslot_id"])] = t  # Also add int version
    
    if day:
        schedule = [s for s in schedule if timeslots.get(s["timeslot_id"], {}).get("day") == day]
    
    # Enrich with related data
    groups = {g["group_id"]: g for g in get_table_data("student_group")}
    teachers = {t["teacher_id"]: t for t in get_table_data("teacher")}
    subjects = {s["subject_id"]: s for s in get_table_data("subject")}
    rooms = {r["room_id"]: r for r in get_table_data("room")}
    
    enriched = []
    for entry in schedule:
        ts_id = entry["timeslot_id"]
        ts_data = timeslots.get(ts_id) or timeslots.get(str(ts_id)) or {}
        
        enriched.append({
            **entry,
            "group_name": groups.get(entry["group_id"], {}).get("group_name", ""),
            "teacher_name": teachers.get(entry["teacher_id"], {}).get("teacher_name", ""),
            "subject_name": subjects.get(entry["subject_id"], {}).get("subject_name", ""),
            "room_name": rooms.get(entry["room_id"], {}).get("room_name", ""),
            "timeslot": ts_data
        })
    
    print(f"[DEBUG] Enriched schedule count: {len(enriched)}")
    if enriched:
        print(f"[DEBUG] First entry: {enriched[0]}")
    return {
        "total": len(enriched),
        "schedule": enriched
    }


@router.get("/export/{format}")
async def export_schedule(format: Literal["csv", "xlsx", "pdf"]):
    """Export schedule in specified format"""
    schedule = get_table_data("schedule")
    
    if not schedule:
        raise HTTPException(status_code=404, detail="No schedule data to export")
    
    # Enrich data
    groups = {g["group_id"]: g for g in get_table_data("student_group")}
    teachers = {t["teacher_id"]: t for t in get_table_data("teacher")}
    subjects = {s["subject_id"]: s for s in get_table_data("subject")}
    rooms = {r["room_id"]: r for r in get_table_data("room")}
    
    # Build timeslots with both string and int keys
    timeslots_raw = get_table_data("timeslot")
    timeslots = {}
    for t in timeslots_raw:
        timeslots[t["timeslot_id"]] = t
        timeslots[str(t["timeslot_id"])] = t
        if isinstance(t["timeslot_id"], str) and t["timeslot_id"].isdigit():
            timeslots[int(t["timeslot_id"])] = t
    
    enriched = []
    for entry in schedule:
        ts_id = entry["timeslot_id"]
        ts = timeslots.get(ts_id) or timeslots.get(str(ts_id)) or {}
        enriched.append({
            "group_id": entry["group_id"],
            "group_name": groups.get(entry["group_id"], {}).get("group_name", ""),
            "timeslot_id": entry["timeslot_id"],
            "day": ts.get("day", ""),
            "period": ts.get("period", ""),
            "start": ts.get("start", ""),
            "end": ts.get("end", ""),
            "subject_id": entry["subject_id"],
            "subject_name": subjects.get(entry["subject_id"], {}).get("subject_name", ""),
            "teacher_id": entry["teacher_id"],
            "teacher_name": teachers.get(entry["teacher_id"], {}).get("teacher_name", ""),
            "room_id": entry["room_id"],
            "room_name": rooms.get(entry["room_id"], {}).get("room_name", "")
        })
    
    exporter = ExportService(enriched)
    
    if format == "csv":
        content, filename = exporter.to_csv()
        return StreamingResponse(
            io.BytesIO(content),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    elif format == "xlsx":
        content, filename = exporter.to_excel()
        return StreamingResponse(
            io.BytesIO(content),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    elif format == "pdf":
        content, filename = exporter.to_pdf()
        return StreamingResponse(
            io.BytesIO(content),
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
