"""
Export Service for Schedule System
Supports CSV, Excel, and PDF (timetable grid format using fpdf2)
"""
import io
import csv
import os
from datetime import datetime
from typing import List, Dict, Tuple, Any
from pathlib import Path

# For Excel export
try:
    import openpyxl
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

# For PDF export (fpdf2)
try:
    from fpdf import FPDF
    HAS_FPDF = True
except ImportError:
    HAS_FPDF = False


class ThaiPDF(FPDF):
    """Custom PDF class with Thai font support"""
    
    def __init__(self, font_path: str = None):
        super().__init__(orientation='L', unit='mm', format='A4')
        self.font_path = font_path
        self._setup_thai_font()
    
    def _setup_thai_font(self):
        """Setup Thai font"""
        # List of possible Thai font paths
        font_search_paths = [
            # Project directory (recommended)
            self.font_path,
            './fonts/THSarabunNew/THSarabunNew.ttf',
            './fonts/Sarabun-Regular.ttf',
            './THSarabunNew.ttf',
            './Sarabun-Regular.ttf',
            # macOS
            '/Library/Fonts/THSarabunNew.ttf',
            '/Library/Fonts/Sarabun-Regular.ttf',
            '/System/Library/Fonts/Supplemental/Sarabun.ttf',
            os.path.expanduser('~/Library/Fonts/THSarabunNew.ttf'),
            os.path.expanduser('~/Library/Fonts/Sarabun-Regular.ttf'),
            # Linux
            '/usr/share/fonts/truetype/thai/THSarabunNew.ttf',
            '/usr/share/fonts/truetype/tlwg/Sarabun-Regular.ttf',
            '/usr/share/fonts/truetype/tlwg/TlwgTypo-Regular.ttf',
            '/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf',
            # Windows
            'C:/Windows/Fonts/THSarabunNew.ttf',
            'C:/Windows/Fonts/tahoma.ttf',
        ]
        
        for font_path in font_search_paths:
            if font_path and os.path.exists(font_path):
                try:
                    self.add_font('Thai', '', font_path, uni=True)
                    self.add_font('Thai', 'B', font_path, uni=True)  # Use same for bold
                    self.thai_font_loaded = True
                    print(f"[PDF] Loaded Thai font from: {font_path}")
                    return
                except Exception as e:
                    print(f"[PDF] Failed to load font {font_path}: {e}")
                    continue
        
        # Fallback - no Thai font
        self.thai_font_loaded = False
        print("[PDF] WARNING: No Thai font found. Thai text may not display correctly.")
        print("[PDF] Please download THSarabunNew.ttf and place it in ./fonts/ directory")
    
    def set_thai_font(self, size: int = 12, bold: bool = False):
        """Set Thai font with size"""
        if self.thai_font_loaded:
            style = 'B' if bold else ''
            self.set_font('Thai', style, size)
        else:
            self.set_font('Helvetica', 'B' if bold else '', size)


class ExportService:
    """Service for exporting schedule data to various formats"""
    
    DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    DAYS_TH = {
        "Mon": "จันทร์",
        "Tue": "อังคาร",
        "Wed": "พุธ",
        "Thu": "พฤหัสบดี",
        "Fri": "ศุกร์",
        "Monday": "จันทร์",
        "Tuesday": "อังคาร",
        "Wednesday": "พุธ",
        "Thursday": "พฤหัสบดี",
        "Friday": "ศุกร์",
    }
    PERIODS = list(range(1, 12))  # 1-11
    PERIOD_TIMES = {
        1: "8:00-9:00",
        2: "9:00-10:00",
        3: "10:00-11:00",
        4: "11:00-12:00",
        5: "12:00-13:00",  # พักเที่ยง
        6: "13:00-14:00",
        7: "14:00-15:00",
        8: "15:00-16:00",
        9: "16:00-17:00",
        10: "17:00-18:00",
        11: "18:00-19:00",
    }
    LUNCH_PERIOD = 5
    
    def __init__(self, schedule_data: List[Dict[str, Any]], font_path: str = None):
        """
        Initialize with enriched schedule data
        
        Args:
            schedule_data: List of schedule entries
            font_path: Optional path to Thai TTF font file
        """
        self.data = schedule_data
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.font_path = font_path
    
    def _get_day_th(self, day: str) -> str:
        """Convert English day to Thai"""
        return self.DAYS_TH.get(day, day)
    
    def _build_timetable_grid(self, group_id: str) -> Dict[str, Dict[int, Dict]]:
        """Build a timetable grid for a specific group"""
        group_data = [d for d in self.data if d.get("group_id") == group_id]
        
        grid = {}
        for day in self.DAYS:
            grid[day] = {}
            for period in self.PERIODS:
                grid[day][period] = None
        
        for entry in group_data:
            day = entry.get("day", "")
            period = entry.get("period")
            
            if period is not None:
                try:
                    period = int(period)
                except (ValueError, TypeError):
                    continue
            
            if day in grid and period in grid[day]:
                grid[day][period] = entry
        
        return grid
    
    def _get_all_groups(self) -> List[Dict[str, str]]:
        """Get unique groups from data"""
        seen = set()
        groups = []
        for entry in self.data:
            gid = entry.get("group_id")
            if gid and gid not in seen:
                seen.add(gid)
                groups.append({
                    "group_id": gid,
                    "group_name": entry.get("group_name", gid)
                })
        return sorted(groups, key=lambda x: x["group_id"])
    
    # =========================================================================
    # CSV Export
    # =========================================================================
    def to_csv(self) -> Tuple[bytes, str]:
        """Export to CSV format"""
        output = io.StringIO()
        
        fieldnames = [
            "group_id", "group_name", "day", "period", "start", "end",
            "subject_id", "subject_name", "teacher_id", "teacher_name",
            "room_id", "room_name"
        ]
        
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        
        for row in self.data:
            writer.writerow(row)
        
        content = output.getvalue().encode('utf-8-sig')
        filename = f"schedule_{self.timestamp}.csv"
        
        return content, filename
    
    # =========================================================================
    # Excel Export
    # =========================================================================
    def to_excel(self) -> Tuple[bytes, str]:
        """Export to Excel format with timetable grid per group"""
        if not HAS_OPENPYXL:
            raise ImportError("openpyxl is required for Excel export")
        
        wb = openpyxl.Workbook()
        
        # Styles
        header_font = Font(bold=True, size=12)
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font_white = Font(bold=True, size=12, color="FFFFFF")
        center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        lunch_fill = PatternFill(start_color="FFC000", end_color="FFC000", fill_type="solid")
        
        groups = self._get_all_groups()
        
        for i, group in enumerate(groups):
            if i == 0:
                ws = wb.active
                ws.title = group["group_id"][:31]
            else:
                ws = wb.create_sheet(title=group["group_id"][:31])
            
            grid = self._build_timetable_grid(group["group_id"])
            
            # Title
            ws.merge_cells('A1:L1')
            ws['A1'] = f"ตารางเรียน - {group['group_name']} ({group['group_id']})"
            ws['A1'].font = Font(bold=True, size=14)
            ws['A1'].alignment = center_align
            
            # Header row - Period numbers
            ws['A2'] = "คาบ/วัน"
            ws['A2'].font = header_font_white
            ws['A2'].fill = header_fill
            ws['A2'].alignment = center_align
            ws['A2'].border = thin_border
            
            for col, period in enumerate(self.PERIODS, start=2):
                cell = ws.cell(row=2, column=col, value=period)
                cell.font = header_font_white
                cell.fill = header_fill
                cell.alignment = center_align
                cell.border = thin_border
            
            # Header row - Time ranges
            ws['A3'] = ""
            ws['A3'].border = thin_border
            for col, period in enumerate(self.PERIODS, start=2):
                cell = ws.cell(row=3, column=col, value=self.PERIOD_TIMES.get(period, ""))
                cell.font = Font(size=9)
                cell.alignment = center_align
                cell.border = thin_border
            
            # Data rows
            for row_idx, day in enumerate(self.DAYS, start=4):
                day_cell = ws.cell(row=row_idx, column=1, value=self._get_day_th(day))
                day_cell.font = header_font
                day_cell.alignment = center_align
                day_cell.border = thin_border
                
                for col, period in enumerate(self.PERIODS, start=2):
                    cell = ws.cell(row=row_idx, column=col)
                    cell.alignment = center_align
                    cell.border = thin_border
                    
                    if period == self.LUNCH_PERIOD:
                        cell.value = "พักเที่ยง"
                        cell.fill = lunch_fill
                    else:
                        entry = grid[day].get(period)
                        if entry:
                            cell.value = f"{entry.get('subject_name', '')}\n{entry.get('teacher_name', '')}\n{entry.get('room_name', '')}"
                        else:
                            cell.value = ""
            
            # Adjust column widths
            ws.column_dimensions['A'].width = 12
            for col in range(2, 13):
                ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 15
            
            # Adjust row heights
            for row in range(4, 9):
                ws.row_dimensions[row].height = 50
        
        output = io.BytesIO()
        wb.save(output)
        content = output.getvalue()
        filename = f"schedule_{self.timestamp}.xlsx"
        
        return content, filename
    
    # =========================================================================
    # PDF Export (fpdf2 - timetable grid)
    # =========================================================================
    def to_pdf(self) -> Tuple[bytes, str]:
        """Export to PDF format with timetable grid per group"""
        if not HAS_FPDF:
            raise ImportError("fpdf2 is required for PDF export. Install with: pip install fpdf2")
        
        pdf = ThaiPDF(font_path=self.font_path)
        pdf.set_auto_page_break(auto=True, margin=10)
        
        groups = self._get_all_groups()
        
        for idx, group in enumerate(groups):
            pdf.add_page()
            
            # Title
            pdf.set_thai_font(18, bold=True)
            pdf.cell(0, 10, 'ตารางเรียน', ln=True, align='C')
            
            pdf.set_thai_font(14)
            pdf.cell(0, 8, f"{group['group_name']} ({group['group_id']})", ln=True, align='C')
            pdf.ln(5)
            
            # Build timetable
            grid = self._build_timetable_grid(group["group_id"])
            self._draw_timetable(pdf, grid)
        
        # Output
        content = pdf.output()
        filename = f"schedule_{self.timestamp}.pdf"
        
        return bytes(content), filename
    
    def _draw_timetable(self, pdf: ThaiPDF, grid: Dict):
        """Draw timetable grid"""
        # Table dimensions
        start_x = 10
        start_y = pdf.get_y()
        day_col_width = 22
        period_col_width = 23
        header_height = 8
        time_height = 6
        row_height = 28
        
        # Colors
        header_bg = (68, 114, 196)  # Blue
        time_bg = (217, 226, 243)   # Light blue
        day_bg = (226, 239, 218)    # Light green
        lunch_bg = (255, 192, 0)    # Yellow/Orange
        
        # Draw header row (period numbers)
        pdf.set_fill_color(*header_bg)
        pdf.set_text_color(255, 255, 255)
        pdf.set_thai_font(10, bold=True)
        
        # Day/Period header
        x = start_x
        pdf.set_xy(x, start_y)
        pdf.cell(day_col_width, header_height + time_height, 'คาบ/วัน', border=1, align='C', fill=True)
        x += day_col_width
        
        # Period headers
        for period in self.PERIODS:
            pdf.set_xy(x, start_y)
            pdf.cell(period_col_width, header_height, str(period), border=1, align='C', fill=True)
            x += period_col_width
        
        # Time row
        pdf.set_fill_color(*time_bg)
        pdf.set_text_color(0, 0, 0)
        pdf.set_thai_font(7)
        
        x = start_x + day_col_width
        y = start_y + header_height
        
        for period in self.PERIODS:
            pdf.set_xy(x, y)
            time_str = self.PERIOD_TIMES.get(period, "")
            pdf.cell(period_col_width, time_height, time_str, border=1, align='C', fill=True)
            x += period_col_width
        
        # Data rows
        y = start_y + header_height + time_height
        
        for day_idx, day in enumerate(self.DAYS):
            x = start_x
            
            # Day cell
            pdf.set_fill_color(*day_bg)
            pdf.set_text_color(0, 0, 0)
            pdf.set_thai_font(10, bold=True)
            pdf.set_xy(x, y)
            pdf.cell(day_col_width, row_height, self._get_day_th(day), border=1, align='C', fill=True)
            x += day_col_width
            
            # Period cells
            for period in self.PERIODS:
                pdf.set_xy(x, y)
                
                if period == self.LUNCH_PERIOD:
                    # Lunch cell - draw merged cell on first day only
                    if day_idx == 0:
                        pdf.set_fill_color(*lunch_bg)
                        pdf.set_thai_font(10, bold=True)
                        total_height = row_height * len(self.DAYS)
                        pdf.cell(period_col_width, total_height, 'พักเที่ยง', border=1, align='C', fill=True)
                    # Skip for other days (already drawn)
                else:
                    entry = grid[day].get(period)
                    if entry:
                        self._draw_class_cell(pdf, x, y, period_col_width, row_height, entry)
                    else:
                        # Empty cell
                        pdf.set_fill_color(250, 250, 250)
                        pdf.cell(period_col_width, row_height, '', border=1, fill=True)
                
                x += period_col_width
            
            y += row_height
    
    def _draw_class_cell(self, pdf: ThaiPDF, x: float, y: float, width: float, height: float, entry: Dict):
        """Draw a class cell with subject, teacher, room"""
        pdf.set_fill_color(255, 255, 255)
        pdf.set_xy(x, y)
        pdf.cell(width, height, '', border=1, fill=True)
        
        # Subject (bold)
        pdf.set_thai_font(7, bold=True)
        pdf.set_text_color(0, 0, 0)
        subject = entry.get('subject_name', '')[:15]  # Truncate if too long
        pdf.set_xy(x + 1, y + 2)
        pdf.cell(width - 2, 5, subject, align='C')
        
        # Teacher
        pdf.set_thai_font(6)
        pdf.set_text_color(80, 80, 80)
        teacher = entry.get('teacher_name', '')[:18]
        pdf.set_xy(x + 1, y + 9)
        pdf.cell(width - 2, 5, teacher, align='C')
        
        # Room
        pdf.set_text_color(21, 101, 192)  # Blue
        room = entry.get('room_name', '')
        pdf.set_xy(x + 1, y + 16)
        pdf.cell(width - 2, 5, room, align='C')
        
        # Reset text color
        pdf.set_text_color(0, 0, 0)