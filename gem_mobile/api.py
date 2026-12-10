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


@frappe.whitelist(methods=["POST"])
def publish(checkin, latitude, longitude, after_checkout=False):
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"})
    current = latest(employee) if employee else None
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
        if point and time.time() - point["updated"] < 90:
            current = latest(employee.name)
            if current and current.name == point["checkin"] and current.log_type == point.get("log_type", "IN"):
                result.append(dict(point, employee=employee.name, label=employee.employee_name))
    return sorted(result, key=lambda person: (person["label"] or person["employee"]).casefold())
