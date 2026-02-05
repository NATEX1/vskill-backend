from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from typing import Literal
import csv
import io

from database import get_table_data, clear_table, get_table_count
from models.schemas import DataSummary

router = APIRouter()

TableName = Literal["student_group", "teacher", "subject", "room", "register", "teach", "timeslot", "schedule"]


@router.get("/data/{table_name}")
async def get_data(table_name: TableName, limit: int = 1000, offset: int = 0):
    """Get data from a table with pagination"""
    data = get_table_data(table_name)
    total = len(data)
    paginated = data[offset:offset + limit]
    
    return {
        "table": table_name,
        "total": total,
        "limit": limit,
        "offset": offset,
        "data": paginated
    }


@router.delete("/data/{table_name}")
async def delete_data(table_name: TableName):
    """Clear all data from a table"""
    success = clear_table(table_name)
    if not success:
        raise HTTPException(status_code=400, detail=f"Failed to clear table: {table_name}")
    
    return {
        "success": True,
        "message": f"ลบข้อมูลตาราง {table_name} สำเร็จ"
    }


@router.get("/summary", response_model=DataSummary)
async def get_summary():
    """Get summary of all data in the system"""
    return DataSummary(
        student_groups=get_table_count("student_group"),
        teachers=get_table_count("teacher"),
        subjects=get_table_count("subject"),
        rooms=get_table_count("room"),
        registers=get_table_count("register"),
        teaches=get_table_count("teach"),
        timeslots=get_table_count("timeslot"),
        schedule_entries=get_table_count("schedule")
    )


@router.get("/download/{table_name}")
async def download_csv(table_name: TableName):
    """Download table data as CSV"""
    data = get_table_data(table_name)
    
    if not data:
        raise HTTPException(status_code=404, detail=f"No data in table: {table_name}")
    
    # Create CSV in memory
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=data[0].keys())
    writer.writeheader()
    writer.writerows(data)
    
    # Return as streaming response
    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={table_name}.csv"}
    )
