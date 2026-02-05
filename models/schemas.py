from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class StudentGroup(BaseModel):
    """กลุ่มเรียน"""
    group_id: str = Field(..., description="รหัสกลุ่มเรียน")
    group_name: str = Field(..., description="ชื่อกลุ่มเรียน")
    student_count: int = Field(..., ge=0, description="จำนวนนักเรียน")
    advisor_1: Optional[str] = Field(None, description="ครูที่ปรึกษาคนที่ 1")
    advisor_2: Optional[str] = Field(None, description="ครูที่ปรึกษาคนที่ 2")


class Teacher(BaseModel):
    """ครูผู้สอน"""
    teacher_id: str = Field(..., description="รหัสครู")
    teacher_name: str = Field(..., description="ชื่อครู")
    role: Optional[str] = Field(None, description="ตำแหน่ง")
    id_card: Optional[str] = Field(None, description="เลขบัตรประชาชน")
    teaching_hours: int = Field(0, ge=0, description="ชั่วโมงสอน")


class Subject(BaseModel):
    """รายวิชา"""
    subject_id: str = Field(..., description="รหัสวิชา")
    subject_name: str = Field(..., description="ชื่อวิชา")
    theory: int = Field(0, ge=0, description="จำนวนคาบทฤษฎี")
    practice: int = Field(0, ge=0, description="จำนวนคาบปฏิบัติ")
    credit: int = Field(0, ge=0, description="หน่วยกิต")


class Room(BaseModel):
    """ห้องเรียน"""
    room_id: str = Field(..., description="รหัสห้อง")
    room_name: str = Field(..., description="ชื่อห้อง")
    type: Optional[str] = Field(None, description="ประเภทห้อง")
    capacity: int = Field(0, ge=0, description="ความจุ")


class Register(BaseModel):
    """การลงทะเบียนเรียน (กลุ่ม-วิชา)"""
    group_id: str = Field(..., description="รหัสกลุ่มเรียน")
    subject_id: str = Field(..., description="รหัสวิชา")


class Teach(BaseModel):
    """ครูสอนวิชา (ครู-วิชา)"""
    teacher_id: str = Field(..., description="รหัสครู")
    subject_id: str = Field(..., description="รหัสวิชา")


class Timeslot(BaseModel):
    """ช่วงเวลา/คาบเรียน"""
    timeslot_id: str = Field(..., description="รหัสช่วงเวลา")
    day: str = Field(..., description="วัน (จันทร์-ศุกร์)")
    period: int = Field(..., ge=1, le=10, description="คาบที่ (1-10)")
    start: str = Field(..., description="เวลาเริ่ม")
    end: str = Field(..., description="เวลาสิ้นสุด")


class ScheduleEntry(BaseModel):
    """รายการตารางเรียน"""
    group_id: str = Field(..., description="รหัสกลุ่มเรียน")
    timeslot_id: str = Field(..., description="รหัสช่วงเวลา")
    subject_id: str = Field(..., description="รหัสวิชา")
    teacher_id: str = Field(..., description="รหัสครู")
    room_id: str = Field(..., description="รหัสห้อง")


# Response models
class UploadResponse(BaseModel):
    """Response สำหรับการ upload"""
    success: bool
    message: str
    count: int = 0
    errors: list[str] = []


class ValidationError(BaseModel):
    """ข้อผิดพลาดจาก validation"""
    table: str
    field: str
    message: str
    row: Optional[int] = None


class ValidationResult(BaseModel):
    """ผลการ validation"""
    valid: bool
    errors: list[ValidationError] = []
    warnings: list[str] = []
    summary: dict = {}


class ScheduleResult(BaseModel):
    """ผลการจัดตาราง"""
    success: bool
    message: str
    schedule: list[ScheduleEntry] = []
    stats: dict = {}


class DataSummary(BaseModel):
    """สรุปข้อมูลในระบบ"""
    student_groups: int = 0
    teachers: int = 0
    subjects: int = 0
    rooms: int = 0
    registers: int = 0
    teaches: int = 0
    timeslots: int = 0
    schedule_entries: int = 0
