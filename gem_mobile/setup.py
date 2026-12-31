"""Install missing fields only. Existing field settings and records are preserved."""
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def coordinate(fieldname, label, after):
    return dict(fieldname=fieldname, label=label, fieldtype="Float", precision="8", insert_after=after)


def install_customizations():
    create_custom_fields({
        "Department": [
            dict(fieldname="custom_enable_live_tracking", label="Enable Live Tracking",
                 fieldtype="Check", default="0", insert_after="department_name"),
        ],
        "Shift Location": [
            dict(fieldname="custom_radius_range", label="Radius Range", fieldtype="Float",
                 description="Allowed distance in metres", insert_after="checkin_radius"),
            coordinate("custom_latitude_coordinates", "Latitude Coordinates", "latitude"),
            coordinate("custom_longitude_coordinates", "Longitude Coordinates", "longitude"),
        ],
        "Employee Checkin": [
            dict(coordinate("custom_latitude_line", "Latitude Coordinates", "latitude"), read_only=1),
            dict(coordinate("custom_longitude_line", "Longitude Coordinates", "longitude"), read_only=1),
            dict(fieldname="custom_map", label="Punch Location", fieldtype="Geolocation",
                 read_only=1, insert_after="custom_longitude_line"),
        ],
    }, update=False)
