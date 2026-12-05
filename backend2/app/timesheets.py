from datetime import date, timedelta
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.attendance import ATTENDANCE_TIMEZONE, attendance_view
from app.models import Attendance, User


def build_timesheet(
    employee: User,
    records: list[Attendance],
    month: int,
    year: int,
) -> BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Timesheet"

    month_name = date(year, month, 1).strftime("%B")
    title_fill = PatternFill("solid", fgColor="22563F")
    header_fill = PatternFill("solid", fgColor="EAF4EC")
    sheet.merge_cells("A1:E1")
    title = sheet["A1"]
    title.value = "Employee Timesheet"
    title.font = Font(bold=True, size=16, color="FFFFFF")
    title.fill = title_fill
    title.alignment = Alignment(horizontal="center")

    complete_seconds = 0
    incomplete_count = 0
    attendance_rows = []
    for record in records:
        view = attendance_view(record, employee)
        complete = view.check_in_at is not None and view.check_out_at is not None
        if complete:
            complete_seconds += view.working_seconds
        else:
            incomplete_count += 1
        attendance_rows.append((view, complete))

    summary = [
        ("Employee Name", employee.full_name, "Employee Code", employee.employee_code),
        ("Department", employee.department, "Report Period", f"{month_name} {year}"),
        ("Total Working Hours", timedelta(seconds=complete_seconds), "Days with Attendance", len(records)),
        ("Incomplete Records", incomplete_count, None, None),
    ]
    for row_number, values in enumerate(summary, start=3):
        for column, value in enumerate(values, start=1):
            if value is not None:
                cell = sheet.cell(row=row_number, column=column, value=value)
                if column in (1, 3):
                    cell.font = Font(bold=True, color="385344")
        if row_number == 5:
            sheet.cell(row=row_number, column=2).number_format = "[h]:mm"

    header_row = 8
    headers = ("Attendance Date", "Check-in", "Check-out", "Working Hours", "Status")
    for column, value in enumerate(headers, start=1):
        cell = sheet.cell(row=header_row, column=column, value=value)
        cell.font = Font(bold=True, color="22563F")
        cell.fill = header_fill

    for row_number, (view, complete) in enumerate(attendance_rows, start=header_row + 1):
        check_in = view.check_in_at.astimezone(ATTENDANCE_TIMEZONE) if view.check_in_at else None
        check_out = view.check_out_at.astimezone(ATTENDANCE_TIMEZONE) if view.check_out_at else None
        values = (
            view.work_date,
            check_in.time() if check_in else None,
            check_out.time() if check_out else None,
            timedelta(seconds=view.working_seconds) if complete else None,
            "Complete" if complete else "Incomplete",
        )
        for column, value in enumerate(values, start=1):
            sheet.cell(row=row_number, column=column, value=value)
        sheet.cell(row=row_number, column=1).number_format = "dd-mmm-yyyy"
        sheet.cell(row=row_number, column=2).number_format = "hh:mm"
        sheet.cell(row=row_number, column=3).number_format = "hh:mm"
        sheet.cell(row=row_number, column=4).number_format = "[h]:mm"

    for column, width in enumerate((20, 16, 16, 18, 16), start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = f"A{header_row + 1}"
    sheet.auto_filter.ref = f"A{header_row}:E{header_row + len(attendance_rows)}"

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output
