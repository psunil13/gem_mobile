"""Self-service endpoints compatible with the original GEM mobile API names."""
from datetime import timedelta

import frappe
from frappe.utils import get_datetime, now_datetime


def _employee():
    if frappe.session.user == "Guest":
        frappe.throw("Please sign in.", frappe.PermissionError)
    return frappe.db.get_value("Employee", {
        "user_id": frappe.session.user, "status": "Active",
    })


def _existing_script(name):
    # Legacy sites retain their configured responses, including friend visibility.
    from frappe.core.doctype.server_script.server_script_utils import get_server_script_map
    return get_server_script_map().get("_api", {}).get(name)


@frappe.whitelist()
def get_employee_connect_directory():
    from frappe.handler import run_server_script
    employee = _employee()
    manager = "HR Manager" in frappe.get_roles()
    if not employee and not (manager and frappe.has_permission("Employee", "read")):
        frappe.throw("An active employee or HR Manager is required.", frappe.PermissionError)
    script = _existing_script("get_employee_connect_directory")
    if script:
        return run_server_script(script)

    # Deliberately project only the active work directory, never private contacts.
    query = frappe.get_all if employee else frappe.get_list
    rows = query("Employee", filters={"status": "Active"},
                 fields=["name", "employee_name", "designation", "department",
                         "branch", "company_email", "image"],
                 order_by="employee_name asc", limit_page_length=0)
    return {"employees": [dict(row, employee_id=row["name"], is_friend=False) for row in rows]}


@frappe.whitelist()
def get_my_leave_balances():
    from frappe.handler import run_server_script
    from hrms.hr.doctype.leave_application.leave_application import get_leave_details

    employee = _employee()
    if not employee:
        return {"leave_balances": []}
    script = _existing_script("get_my_leave_balances")
    if script:
        return run_server_script(script)

    details = get_leave_details(employee, now_datetime().date())
    balances = []
    for name, values in details["leave_allocation"].items():
        total = values.get("total_leaves") or 0
        left = values.get("remaining_leaves") or 0
        balances.append({
            "leave_type": name, "allocated": total, "balance": left,
            "used": values.get("leaves_taken") or 0,
            "percentage": round(100 * left / total, 2) if total else 0,
        })
    return {"leave_balances": balances}


@frappe.whitelist()
def get_my_attendance_summary():
    from frappe.handler import run_server_script

    employee = _employee()
    counts = {"present": 0, "absent": 0, "half_day": 0}
    result = {"attendance": counts, "today": {"working_minutes": 0}, "includes_punch_minutes": True}
    if not employee:
        return result
    script = _existing_script("get_my_attendance_summary")
    if script:
        return run_server_script(script)

    now = now_datetime()
    today = now.date()
    statuses = frappe.get_all("Attendance", filters={
        "employee": employee, "docstatus": 1,
        "attendance_date": ["between", [today.replace(day=1), today]],
    }, pluck="status")
    for status in statuses:
        key = {"Present": "present", "Work From Home": "present",
               "Absent": "absent", "Half Day": "half_day"}.get(status)
        if key:
            counts[key] += 1

    punches = frappe.get_all("Employee Checkin", filters={
        "employee": employee, "time": ["between", [now.replace(hour=0, minute=0, second=0, microsecond=0), now]],
        "log_type": ["in", ["IN", "OUT"]],
    }, fields=["time", "log_type"], order_by="time asc, creation asc")
    first = next((p for p in punches if p.log_type == "IN"), None)
    if first:
        end = get_datetime(punches[-1].time) if punches[-1].log_type == "OUT" else now
        result["today"]["working_minutes"] = max(0, (end - get_datetime(first.time)) // timedelta(minutes=1))
    return result
