"""Shift Location radius enforcement for GEM mobile punches on Frappe HR v15."""
import json
import math

import frappe
from frappe.utils import now_datetime
from hrms.hr.doctype.employee_checkin.employee_checkin import EmployeeCheckin
from hrms.hr.doctype.shift_assignment.shift_assignment import get_employee_shift


class MobileEmployeeCheckin(EmployeeCheckin):
    def validate_distance_from_shift_location(self):
        # The before_insert hook already checked this mobile punch against all
        # locations. HRMS otherwise checks just the first assigned location.
        if self.is_new() and self.device_id == "GEM Mobile":
            return
        return super().validate_distance_from_shift_location()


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


def _remote(value):
    return (value or "").strip().casefold() == "remote"


def remote_assignment(employee, timestamp):
    shift = get_employee_shift(employee, timestamp, consider_default_shift=False)
    filters = {"employee": employee, "docstatus": 1, "status": "Active"}
    day = timestamp.date()
    if shift:
        shift_type = shift["shift_type"].name
        if _remote(shift_type) or _remote(shift.get("shift_location")):
            return True
        # HRMS v15 returns shift timings without the assignment location.
        # Match the selected shift on its start date, including overnight work.
        filters["shift_type"] = shift_type
        day = (shift.get("start_datetime") or timestamp).date()

    filters["start_date"] = ["<=", day]
    rows = frappe.get_all("Shift Assignment", filters=filters,
        or_filters=[["end_date", "is", "not set"], ["end_date", ">=", day]],
        fields=["shift_type", "shift_location"])
    # Preserve the existing rule for mixed assignments outside shift hours.
    return bool(rows) and all(
        _remote(row.shift_type) or _remote(getattr(row, "shift_location", None))
        for row in rows
    )


def validate_mobile_punch(doc, method=None):
    if doc.device_id != "GEM Mobile":
        return
    employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"})
    if not employee or employee != doc.employee:
        frappe.throw("A linked active employee is required to punch.", frappe.PermissionError)
    point = coordinates(doc.latitude, doc.longitude)
    if point is None:
        frappe.throw("A current GPS location is required to punch.")
    # Mirror the validated device fix into the fields used by the ERP form.
    meta = frappe.get_meta("Employee Checkin")
    for field, value in zip(("custom_latitude_line", "custom_longitude_line"), point):
        if meta.has_field(field):
            setattr(doc, field, value)
    if meta.has_field("custom_map"):
        doc.custom_map = json.dumps({
            "type": "FeatureCollection",
            "features": [{"type": "Feature", "properties": {},
                          "geometry": {"type": "Point", "coordinates": [point[1], point[0]]}}],
        })
    timestamp = now_datetime()
    doc.time = timestamp
    if remote_assignment(employee, timestamp):
        return
    custom = ("custom_latitude_coordinates", "custom_longitude_coordinates", "custom_radius_range")
    location_meta = frappe.get_meta("Shift Location")
    if not all(location_meta.has_field(field) for field in custom):
        frappe.throw("Shift Location coordinate and radius fields are missing. Contact HR.")
    configured = False
    for location in frappe.get_all("Shift Location", fields=list(custom)):
        target = coordinates(location.custom_latitude_coordinates, location.custom_longitude_coordinates)
        try:
            radius = float(location.custom_radius_range)
        except (ValueError, TypeError):
            continue
        if target is None or target == (0, 0) or not math.isfinite(radius) or radius <= 0:
            continue
        configured = True
        if distance_metres(point, target) <= radius:
            return
    if not configured:
        frappe.throw("No Shift Location has valid coordinates and a positive radius. Contact HR.")
    frappe.throw("Move inside the configured radius of any Shift Location to check in or out.")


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
