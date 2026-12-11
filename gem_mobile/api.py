import math
import time

import frappe


def latest(employee):
    return frappe.db.get_value(
        "Employee Checkin", {"employee": employee}, ["name", "log_type"],
        order_by="time desc, creation desc", as_dict=True,
    )


def cache_key(employee):
    return "gem_mobile_location:" + employee


def department_allows_tracking(employee):
    department = frappe.db.get_value("Employee", employee, "department") if employee else None
    return bool(department and frappe.db.get_value("Department", department, "custom_enable_live_tracking") == 1)


@frappe.whitelist()
def tracking_enabled():
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"})
    return department_allows_tracking(employee)


@frappe.whitelist(methods=["POST"])
def publish(checkin, latitude, longitude, after_checkout=False):
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"})
    if not department_allows_tracking(employee):
        frappe.throw("Live tracking is disabled for your department.", frappe.PermissionError)
    current = latest(employee)
    expected = "OUT" if str(after_checkout).lower() in ("1", "true") else "IN"
    if not current or current.name != checkin or current.log_type != expected:
        frappe.throw("This check-in is no longer active.", frappe.PermissionError)
    lat, lon = float(latitude), float(longitude)
    if not (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180):
        frappe.throw("Invalid coordinates")
    frappe.cache().set_value(cache_key(employee), {
        "checkin": checkin, "log_type": expected, "latitude": lat, "longitude": lon, "updated": int(time.time()),
    }, expires_in_sec=90)


@frappe.whitelist(methods=["POST"])
def stop(checkin=None):
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"})
    if employee:
        key = cache_key(employee)
        point = frappe.cache().get_value(key)
        if point and (not checkin or point["checkin"] == checkin):
            frappe.cache().delete_value(key)


@frappe.whitelist()
def locations():
    if not frappe.db.exists("Has Role", {"parent": frappe.session.user, "parenttype": "User", "parentfield": "roles", "role": "HR Manager"}):
        frappe.throw("An HR Manager role is required.", frappe.PermissionError)
    result = []
    for employee in frappe.get_list("Employee", filters={"status": "Active"},
                                    fields=["name", "employee_name"], limit_page_length=0):
        point = frappe.cache().get_value(cache_key(employee.name))
        if point and department_allows_tracking(employee.name) and time.time() - point["updated"] < 90:
            current = latest(employee.name)
            if current and current.name == point["checkin"] and current.log_type == point.get("log_type", "IN"):
                result.append(dict(point, employee=employee.name, label=employee.employee_name))
    return sorted(result, key=lambda person: (person["label"] or person["employee"]).casefold())


@frappe.whitelist(methods=["POST"])
def employee_filter_grants(doctype):
    """Return Employee IDs explicitly granted to this session for this record type."""
    if doctype not in {"Attendance", "Attendance Request", "Leave Application", "Salary Slip", "Expense Claim", "Task"}:
        frappe.throw("Unknown employee filter.")
    grants = frappe.get_all("User Permission", filters={
        "user": frappe.session.user, "allow": "Employee",
    }, fields=["for_value", "applicable_for", "apply_to_all_doctypes"])
    rows = []
    for grant in grants:
        if not (grant.apply_to_all_doctypes or grant.applicable_for == doctype):
            continue
        row = {"name": grant.for_value}
        if doctype == "Task" and frappe.has_permission("Employee", "read", doc=grant.for_value):
            users = frappe.get_list("Employee", filters={"name": grant.for_value}, fields=["user_id"])
            if users:
                row.update(users[0])
        rows.append(row)
    return rows


@frappe.whitelist()
def employee_occasions():
    """Expose annual occasions to employees without granting Employee document access."""
    from frappe.utils import getdate
    active = {"status": "Active"}
    if not frappe.db.exists("Employee", dict(active, user_id=frappe.session.user)):
        if not frappe.has_permission("Employee", "read") or "HR Manager" not in frappe.get_roles():
            frappe.throw("Employee access is required.", frappe.PermissionError)
    events = []
    today = getdate()
    for person in frappe.get_all("Employee", filters=active,
                                 fields=["employee_name", "date_of_birth", "date_of_joining"],
                                 order_by="employee_name asc"):
        for kind, value in (("birthday", person.date_of_birth), ("anniversary", person.date_of_joining)):
            if value and getdate(value) <= today:
                date = getdate(value)
                events.append({"employee_name": person.employee_name, "kind": kind,
                               "month": date.month, "day": date.day,
                               "starts_next_year": date.year == today.year})
    return events
