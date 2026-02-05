from typing import List, Dict, Set
from database import get_table_data
from models.schemas import ValidationResult, ValidationError


class DataValidator:
    """Validate all input data before scheduling"""
    
    def __init__(self):
        self.errors: List[ValidationError] = []
        self.warnings: List[str] = []
        
    def validate_all(self) -> ValidationResult:
        """Run all validation checks"""
        self.errors = []
        self.warnings = []
        
        # Load all data
        groups = get_table_data("student_group")
        teachers = get_table_data("teacher")
        subjects = get_table_data("subject")
        rooms = get_table_data("room")
        registers = get_table_data("register")
        teaches = get_table_data("teach")
        timeslots = get_table_data("timeslot")
        
        # Check if data exists
        self._check_data_exists(groups, teachers, subjects, rooms, registers, teaches, timeslots)
        
        # Validate individual tables
        self._validate_duplicates("student_group", groups, "group_id")
        self._validate_duplicates("teacher", teachers, "teacher_id")
        self._validate_duplicates("subject", subjects, "subject_id")
        self._validate_duplicates("room", rooms, "room_id")
        self._validate_duplicates("timeslot", timeslots, "timeslot_id")
        
        # Validate foreign keys
        group_ids = {g["group_id"] for g in groups}
        teacher_ids = {t["teacher_id"] for t in teachers}
        subject_ids = {s["subject_id"] for s in subjects}
        
        self._validate_foreign_keys(registers, "register", "group_id", group_ids, "student_group")
        self._validate_foreign_keys(registers, "register", "subject_id", subject_ids, "subject")
        self._validate_foreign_keys(teaches, "teach", "teacher_id", teacher_ids, "teacher")
        self._validate_foreign_keys(teaches, "teach", "subject_id", subject_ids, "subject")
        
        # Validate timeslots
        self._validate_timeslots(timeslots)
        
        # Validate that all registered subjects have teachers
        self._validate_subject_teachers(registers, teaches)
        
        # Validate room capacity
        self._validate_room_capacity(groups, rooms)
        
        # Calculate summary
        summary = {
            "student_groups": len(groups),
            "teachers": len(teachers),
            "subjects": len(subjects),
            "rooms": len(rooms),
            "registers": len(registers),
            "teaches": len(teaches),
            "timeslots": len(timeslots),
            "total_periods_needed": self._calculate_total_periods(registers, subjects),
            "available_periods": self._calculate_available_periods(timeslots, rooms)
        }
        
        return ValidationResult(
            valid=len(self.errors) == 0,
            errors=self.errors,
            warnings=self.warnings,
            summary=summary
        )
    
    def _check_data_exists(self, groups, teachers, subjects, rooms, registers, teaches, timeslots):
        """Check that all required tables have data"""
        if not groups:
            self.errors.append(ValidationError(
                table="student_group",
                field="",
                message="ไม่พบข้อมูลกลุ่มเรียน กรุณานำเข้าไฟล์ student_group.csv"
            ))
        if not teachers:
            self.errors.append(ValidationError(
                table="teacher",
                field="",
                message="ไม่พบข้อมูลครูผู้สอน กรุณานำเข้าไฟล์ teacher.csv"
            ))
        if not subjects:
            self.errors.append(ValidationError(
                table="subject",
                field="",
                message="ไม่พบข้อมูลรายวิชา กรุณานำเข้าไฟล์ subject.csv"
            ))
        if not rooms:
            self.errors.append(ValidationError(
                table="room",
                field="",
                message="ไม่พบข้อมูลห้องเรียน กรุณานำเข้าไฟล์ room.csv"
            ))
        if not registers:
            self.errors.append(ValidationError(
                table="register",
                field="",
                message="ไม่พบข้อมูลการลงทะเบียน กรุณานำเข้าไฟล์ register.csv"
            ))
        if not teaches:
            self.errors.append(ValidationError(
                table="teach",
                field="",
                message="ไม่พบข้อมูลครูสอนวิชา กรุณานำเข้าไฟล์ teach.csv"
            ))
        if not timeslots:
            self.errors.append(ValidationError(
                table="timeslot",
                field="",
                message="ไม่พบข้อมูลช่วงเวลา กรุณานำเข้าไฟล์ timeslot.csv"
            ))
    
    def _validate_duplicates(self, table: str, data: List[Dict], id_field: str):
        """Check for duplicate IDs in a table"""
        seen = set()
        for i, row in enumerate(data):
            id_val = row.get(id_field)
            if id_val in seen:
                self.errors.append(ValidationError(
                    table=table,
                    field=id_field,
                    message=f"พบ {id_field} ซ้ำ: {id_val}",
                    row=i + 1
                ))
            seen.add(id_val)
    
    def _validate_foreign_keys(self, data: List[Dict], table: str, field: str, 
                                valid_ids: Set[str], ref_table: str):
        """Check that foreign keys reference valid records"""
        for i, row in enumerate(data):
            val = row.get(field)
            if val and val not in valid_ids:
                self.errors.append(ValidationError(
                    table=table,
                    field=field,
                    message=f"{field} '{val}' ไม่พบในตาราง {ref_table}",
                    row=i + 1
                ))
    
    def _validate_timeslots(self, timeslots: List[Dict]):
        """Validate timeslot data"""
        valid_days = {"จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", 
                      "Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
                      "Mon", "Tue", "Wed", "Thu", "Fri"}
        
        for i, ts in enumerate(timeslots):
            # Check day
            day = ts.get("day", "")
            if day not in valid_days:
                self.warnings.append(f"ช่วงเวลา {ts.get('timeslot_id')}: วัน '{day}' อาจไม่ถูกต้อง")
            
            # Check period (should be 1-10, but 5 is lunch break)
            period = ts.get("period", 0)
            if period == 5:
                self.warnings.append(f"ช่วงเวลา {ts.get('timeslot_id')}: คาบที่ 5 เป็นเวลาพักกลางวัน")
            
            if period < 1 or period > 10:
                self.errors.append(ValidationError(
                    table="timeslot",
                    field="period",
                    message=f"คาบ {period} ต้องอยู่ระหว่าง 1-10",
                    row=i + 1
                ))
    
    def _validate_subject_teachers(self, registers: List[Dict], teaches: List[Dict]):
        """Check that all registered subjects have at least one teacher"""
        registered_subjects = {r["subject_id"] for r in registers}
        teachable_subjects = {t["subject_id"] for t in teaches}
        
        subjects_without_teacher = registered_subjects - teachable_subjects
        for subj in subjects_without_teacher:
            self.errors.append(ValidationError(
                table="teach",
                field="subject_id",
                message=f"วิชา '{subj}' ถูกลงทะเบียนแต่ไม่มีครูสอน"
            ))
    
    def _validate_room_capacity(self, groups: List[Dict], rooms: List[Dict]):
        """Check that rooms can accommodate the groups"""
        if not groups or not rooms:
            return
            
        max_group_size = max((g.get("student_count", 0) for g in groups), default=0)
        max_room_capacity = max((r.get("capacity", 0) for r in rooms), default=0)
        
        if max_room_capacity > 0 and max_group_size > max_room_capacity:
            self.warnings.append(
                f"กลุ่มที่ใหญ่ที่สุดมี {max_group_size} คน แต่ห้องที่ใหญ่ที่สุดจุ {max_room_capacity} คน"
            )
    
    def _calculate_total_periods(self, registers: List[Dict], subjects: List[Dict]) -> int:
        """Calculate total periods needed for all registrations"""
        subject_periods = {s["subject_id"]: s.get("theory", 0) + s.get("practice", 0) for s in subjects}
        
        total = 0
        for reg in registers:
            subj_id = reg["subject_id"]
            total += subject_periods.get(subj_id, 0)
        
        return total
    
    def _calculate_available_periods(self, timeslots: List[Dict], rooms: List[Dict]) -> int:
        """Calculate total available periods (excluding period 5 which is lunch)"""
        # Filter out period 5 (lunch break)
        available_slots = [ts for ts in timeslots if ts.get("period") != 5]
        return len(available_slots) * len(rooms)
