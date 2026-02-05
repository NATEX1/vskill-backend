"""
Heuristic Scheduler for Automatic Timetable Generation

Uses a greedy approach with constraint propagation:
1. Sort classes by difficulty (fewest options first - Most Constrained Variable)
2. For each class, find valid slot using constraint checking
3. If stuck, backtrack and try alternative

Hard Constraints:
1. Total periods per subject = theory + practice
2. Period 5 every day = lunch break (no classes)
3. All registered subjects must be scheduled
4. Max 10 periods per day per group
5. Teacher can only teach 1 group at a time
6. Room can only host 1 class at a time
7. Teacher can only teach subjects in teach.csv
"""

from typing import List, Dict, Set, Tuple, Optional
from dataclasses import dataclass, field
from collections import defaultdict


@dataclass
class ScheduleEntry:
    group_id: str
    timeslot_id: str
    subject_id: str
    teacher_id: str
    room_id: str


class HeuristicScheduler:
    """
    Heuristic-based scheduler using constraint satisfaction
    """
    
    def __init__(
        self,
        groups: List[Dict],
        teachers: List[Dict],
        subjects: List[Dict],
        rooms: List[Dict],
        registers: List[Dict],
        teaches: List[Dict],
        timeslots: List[Dict]
    ):
        self.groups = {g["group_id"]: g for g in groups}
        self.teachers = {t["teacher_id"]: t for t in teachers}
        self.subjects = {s["subject_id"]: s for s in subjects}
        self.rooms = {r["room_id"]: r for r in rooms}
        self.registers = registers
        self.teaches = teaches
        self.timeslots = timeslots
        
        # Pre-compute mappings
        self.subject_teachers = self._build_subject_teachers()
        self.timeslot_map = {ts["timeslot_id"]: ts for ts in timeslots}
        self.available_timeslots = self._get_available_timeslots()
        
        # Stats
        self.stats = {
            "total_classes": 0,
            "scheduled": 0,
            "failed": 0,
            "backtrack_count": 0,
            "constraints_satisfied": False
        }
        
        # State tracking
        self.schedule: List[ScheduleEntry] = []
        self.teacher_busy: Dict[Tuple[str, str], bool] = {}  # (teacher_id, timeslot_id) -> True
        self.room_busy: Dict[Tuple[str, str], bool] = {}     # (room_id, timeslot_id) -> True
        self.group_busy: Dict[Tuple[str, str], bool] = {}    # (group_id, timeslot_id) -> True
        self.group_day_count: Dict[Tuple[str, str], int] = defaultdict(int)  # (group_id, day) -> count
    
    def _build_subject_teachers(self) -> Dict[str, List[str]]:
        """Map subject_id to list of teachers who can teach it"""
        mapping = defaultdict(list)
        for t in self.teaches:
            mapping[t["subject_id"]].append(t["teacher_id"])
        return dict(mapping)
    
    def _get_available_timeslots(self) -> List[Dict]:
        """Get list of available timeslots (excluding period 5 - lunch)"""
        return [ts for ts in self.timeslots if ts.get("period") != 5]
    
    def _create_class_requirements(self) -> List[Dict]:
        """Create list of all classes that need to be scheduled"""
        requirements = []
        
        for reg in self.registers:
            group_id = reg["group_id"]
            subject_id = reg["subject_id"]
            
            subject = self.subjects.get(subject_id, {})
            total_periods = subject.get("theory", 0) + subject.get("practice", 0)
            teachers = self.subject_teachers.get(subject_id, [])
            
            # Each period needs a separate slot
            for period_num in range(total_periods):
                requirements.append({
                    "group_id": group_id,
                    "subject_id": subject_id,
                    "teachers": teachers,
                    "period_num": period_num
                })
        
        return requirements
    
    def _sort_by_difficulty(self, requirements: List[Dict]) -> List[Dict]:
        """
        Sort requirements by difficulty (Most Constrained Variable heuristic)
        Classes with fewer valid options should be scheduled first
        """
        def difficulty_score(req):
            # Fewer teachers = harder
            teacher_count = len(req["teachers"])
            # Count available slots for this group
            group_id = req["group_id"]
            available_count = sum(
                1 for ts in self.available_timeslots 
                if not self.group_busy.get((group_id, ts["timeslot_id"]), False)
            )
            # Lower score = more constrained = schedule first
            return (teacher_count, available_count)
        
        return sorted(requirements, key=difficulty_score)
    
    def _is_valid_assignment(
        self, 
        group_id: str, 
        timeslot_id: str, 
        teacher_id: str, 
        room_id: str
    ) -> bool:
        """Check if an assignment violates any hard constraints"""
        
        ts = self.timeslot_map.get(timeslot_id, {})
        day = ts.get("day", "")
        period = ts.get("period", 0)
        
        # Constraint 2: Period 5 is lunch break
        if period == 5:
            return False
        
        # Constraint 5: Teacher can only teach 1 group at a time
        if self.teacher_busy.get((teacher_id, timeslot_id), False):
            return False
        
        # Constraint 6: Room can only host 1 class at a time
        if self.room_busy.get((room_id, timeslot_id), False):
            return False
        
        # Group can only be in 1 place at a time
        if self.group_busy.get((group_id, timeslot_id), False):
            return False
        
        # Constraint 4: Max 10 periods per day per group
        if self.group_day_count[(group_id, day)] >= 10:
            return False
        
        return True
    
    def _assign_class(
        self,
        group_id: str,
        timeslot_id: str,
        subject_id: str,
        teacher_id: str,
        room_id: str
    ):
        """Assign a class and update state"""
        entry = ScheduleEntry(
            group_id=group_id,
            timeslot_id=timeslot_id,
            subject_id=subject_id,
            teacher_id=teacher_id,
            room_id=room_id
        )
        self.schedule.append(entry)
        
        # Update busy maps
        self.teacher_busy[(teacher_id, timeslot_id)] = True
        self.room_busy[(room_id, timeslot_id)] = True
        self.group_busy[(group_id, timeslot_id)] = True
        
        # Update day count
        day = self.timeslot_map.get(timeslot_id, {}).get("day", "")
        self.group_day_count[(group_id, day)] += 1
    
    def _unassign_last(self):
        """Remove the last assignment (backtrack)"""
        if not self.schedule:
            return
        
        entry = self.schedule.pop()
        
        # Clear busy maps
        del self.teacher_busy[(entry.teacher_id, entry.timeslot_id)]
        del self.room_busy[(entry.room_id, entry.timeslot_id)]
        del self.group_busy[(entry.group_id, entry.timeslot_id)]
        
        # Update day count
        day = self.timeslot_map.get(entry.timeslot_id, {}).get("day", "")
        self.group_day_count[(entry.group_id, day)] -= 1
        
        self.stats["backtrack_count"] += 1
    
    def _find_best_slot(self, req: Dict) -> Optional[Tuple[str, str, str]]:
        """
        Find the best valid slot for a class requirement
        Returns (timeslot_id, teacher_id, room_id) or None if not found
        
        Uses Least Constraining Value heuristic:
        - Prefer timeslots that leave more options for future assignments
        """
        group_id = req["group_id"]
        subject_id = req["subject_id"]
        teachers = req["teachers"]
        room_ids = list(self.rooms.keys())
        
        if not teachers:
            return None
        
        best_options = []
        
        for ts in self.available_timeslots:
            timeslot_id = ts["timeslot_id"]
            
            # Skip if group is already busy
            if self.group_busy.get((group_id, timeslot_id), False):
                continue
            
            for teacher_id in teachers:
                # Skip if teacher is busy
                if self.teacher_busy.get((teacher_id, timeslot_id), False):
                    continue
                
                for room_id in room_ids:
                    if self._is_valid_assignment(group_id, timeslot_id, teacher_id, room_id):
                        # Calculate how constraining this choice is
                        # (count how many other slots this blocks)
                        constraint_score = self._calculate_constraint_score(
                            timeslot_id, teacher_id, room_id
                        )
                        best_options.append((timeslot_id, teacher_id, room_id, constraint_score))
        
        if not best_options:
            return None
        
        # Sort by constraint score (least constraining first)
        best_options.sort(key=lambda x: x[3])
        
        # Return the least constraining option
        return best_options[0][:3]
    
    def _calculate_constraint_score(
        self, 
        timeslot_id: str, 
        teacher_id: str, 
        room_id: str
    ) -> int:
        """
        Calculate how constraining a choice is
        Lower score = less constraining = better choice
        """
        score = 0
        
        # Count how many other timeslots share this teacher
        for ts in self.available_timeslots:
            if ts["timeslot_id"] != timeslot_id:
                if not self.teacher_busy.get((teacher_id, ts["timeslot_id"]), False):
                    score += 1
        
        # Count how many other timeslots share this room
        for ts in self.available_timeslots:
            if ts["timeslot_id"] != timeslot_id:
                if not self.room_busy.get((room_id, ts["timeslot_id"]), False):
                    score += 1
        
        return -score  # Negative because we want more options available
    
    def run(self, max_backtracks: int = 1000) -> List[Dict]:
        """
        Run the heuristic scheduling algorithm
        """
        # Create and sort requirements
        requirements = self._create_class_requirements()
        self.stats["total_classes"] = len(requirements)
        
        if not requirements:
            return []
        
        # Reset state
        self.schedule = []
        self.teacher_busy = {}
        self.room_busy = {}
        self.group_busy = {}
        self.group_day_count = defaultdict(int)
        
        # Schedule each class
        i = 0
        backtrack_count = 0
        
        while i < len(requirements):
            # Re-sort remaining requirements by difficulty
            remaining = requirements[i:]
            sorted_remaining = self._sort_by_difficulty(remaining)
            requirements = requirements[:i] + sorted_remaining
            
            req = requirements[i]
            slot = self._find_best_slot(req)
            
            if slot:
                timeslot_id, teacher_id, room_id = slot
                self._assign_class(
                    group_id=req["group_id"],
                    timeslot_id=timeslot_id,
                    subject_id=req["subject_id"],
                    teacher_id=teacher_id,
                    room_id=room_id
                )
                i += 1
            else:
                # Backtrack
                if backtrack_count >= max_backtracks or i == 0:
                    self.stats["failed"] = len(requirements) - len(self.schedule)
                    break
                
                self._unassign_last()
                i -= 1
                backtrack_count += 1
        
        self.stats["scheduled"] = len(self.schedule)
        self.stats["constraints_satisfied"] = len(self.schedule) == len(requirements)
        
        # Convert to output format
        return self._to_output_format()
    
    def _to_output_format(self) -> List[Dict]:
        """Convert schedule entries to output dict format"""
        return [
            {
                "group_id": entry.group_id,
                "timeslot_id": entry.timeslot_id,
                "subject_id": entry.subject_id,
                "teacher_id": entry.teacher_id,
                "room_id": entry.room_id
            }
            for entry in self.schedule
        ]
    
    def get_stats(self) -> Dict:
        """Get algorithm statistics"""
        return self.stats
