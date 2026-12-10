"""Excel rendering (openpyxl). Cell values are escaped against spreadsheet formula injection."""
from io import BytesIO

from django.conf import settings
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.core.exports import safe_cell

HEADER_FILL = PatternFill("solid", fgColor="14284B")
HEADER_FONT = Font(bold=True, color="FFFFFF")
MAX_ROWS = 50000
FORBIDDEN_SHEET_CHARS = set('[]:*?/\\')


def _sheet_name(title, used):
    name = "".join("-" if c in FORBIDDEN_SHEET_CHARS else c for c in title)[:31] or "Sheet"
    base, n = name, 2
    while name in used:
        name = f"{base[:28]}-{n}"
        n += 1
    used.add(name)
    return name


def _widths(ws, rows):
    for i in range(1, ws.max_column + 1):
        longest = max((len(str(c.value)) for c in ws[get_column_letter(i)][:300] if c.value is not None), default=8)
        ws.column_dimensions[get_column_letter(i)].width = min(max(longest + 2, 10), 60)


def render_xlsx(report, generated_by, reference):
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    used = {"Summary"}
    now = timezone.localtime()
    ws.append([settings.REPORT_INSTITUTION_NAME])
    ws.append([settings.REPORT_SYSTEM_NAME])
    ws.append([report.title])
    ws.append(["Period", report.period])
    ws.append(["Generated", f"{now:%d %b %Y %H:%M}", "By", safe_cell(generated_by), "Reference", reference])
    ws["A1"].font, ws["A3"].font = Font(bold=True, size=14), Font(bold=True, size=12)
    for title, pairs in (("Details", report.info), ("Statistics", report.summary)):
        if pairs:
            ws.append([])
            ws.append([title])
            ws.cell(ws.max_row, 1).font = Font(bold=True)
            for k, v in pairs:
                ws.append([safe_cell(k), safe_cell(v)])
    if report.notes:
        ws.append([])
        for n in report.notes:
            ws.append([safe_cell(n)])
    ws.append([])
    ws.append([settings.REPORT_DISCLAIMER])
    _widths(ws, None)
    ws.column_dimensions["A"].width = 38
    for table in report.tables:
        sheet = wb.create_sheet(_sheet_name(table.title, used))
        sheet.append(table.columns)
        for cell in sheet[1]:
            cell.fill, cell.font, cell.alignment = HEADER_FILL, HEADER_FONT, Alignment(wrap_text=True, vertical="top")
        for row in table.rows[:MAX_ROWS]:
            sheet.append([safe_cell(v) for v in row])
        sheet.freeze_panes = "A2"
        if table.note:
            sheet.append([])
            sheet.append([safe_cell(table.note)])
        _widths(sheet, table.rows)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
