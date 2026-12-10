"""Office-radius enforcement for GEM mobile punches on Frappe HR v15."""
import math

import frappe
from frappe.utils import now_datetime
from hrms.hr.doctype.shift_assignment.shift_assignment import get_employee_shift

RADIUS_METRES = 50


def coordinates(latitude, longitude):
    try:
        lat, lon = float(latitude), float(longitude)
    except (ValueError, TypeError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def distance_metres(point, office):
    lat, lon = map(math.radians, point)
    office_lat, office_lon = map(math.radians, office)
    a = (math.sin((lat - office_lat) / 2) ** 2
         + math.cos(lat) * math.cos(office_lat) * math.sin((lon - office_lon) / 2) ** 2)
    return 6371008.8 * 2 * math.asin(math.sqrt(min(1.0, a)))


def remote_assignment(employee, timestamp):
    # HRMS resolves overlapping date ranges and shifts spanning midnight.
    shift = get_employee_shift(employee, timestamp, consider_default_shift=False)
    if shift:
        return shift["shift_type"].name.strip().casefold() == "remote"

    # Outside shift hours, a date assigned exclusively to Remote is still remote.
    day = timestamp.date()
    rows = frappe.get_all("Shift Assignment",
        filters={"employee": employee, "docstatus": 1, "status": "Active", "start_date": ["<=", day]},
        or_filters=[["end_date", "is", "not set"], ["end_date", ">=", day]],
        fields=["shift_type"])
    return bool(rows) and all((row.shift_type or "").strip().casefold() == "remote" for row in rows)


def validate_mobile_punch(doc, method=None):
    if doc.device_id != "GEM Mobile":
        return
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"})
    if not employee or employee != doc.employee:
        frappe.throw("A linked active employee is required to punch.", frappe.PermissionError)
    point = coordinates(doc.latitude, doc.longitude)
    if point is None:
        frappe.throw("A current GPS location is required to punch.")
    timestamp = now_datetime()
    doc.time = timestamp
    if remote_assignment(employee, timestamp):
        return
    offices = frappe.get_all("Office Location", fields=["name", "latitude", "longitude"])
    distances = []
    for office in offices:
        if office.name.strip().casefold() == "remote location":
            continue
        target = coordinates(office.latitude, office.longitude)
        if target is not None and target != (0, 0):
            distances.append(distance_metres(point, target))
    if not distances:
        frappe.throw("No office coordinates are configured. Contact HR before punching.")
    if min(distances) > RADIUS_METRES:
        frappe.throw("Move within 50 metres of a registered office to check in or out.")


@frappe.whitelist(methods=["POST"])
def punch(log_type, latitude, longitude):
    if log_type not in ("IN", "OUT"):
        frappe.throw("Choose check-in or check-out.")
    point = coordinates(latitude, longitude)
    if point is None:
        frappe.throw("A current GPS location is required to punch.")
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"})
    if not employee:
        frappe.throw("A linked active employee is required to punch.", frappe.PermissionError)
    doc = frappe.get_doc({"doctype": "Employee Checkin", "employee": employee, "log_type": log_type,
                          "time": now_datetime(), "latitude": point[0], "longitude": point[1],
                          "device_id": "GEM Mobile"})
    doc.insert()
    return {"name": doc.name, "log_type": doc.log_type, "time": doc.time,
            "latitude": doc.latitude, "longitude": doc.longitude}
