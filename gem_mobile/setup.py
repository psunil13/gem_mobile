"""Provision only missing mobile schema. Existing client records stay in place."""
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def install_customizations():
    create_custom_fields({"Department": [{
        "fieldname": "custom_enable_live_tracking", "label": "Enable Live Tracking",
        "fieldtype": "Check", "default": "0", "insert_after": "department_name",
    }]}, update=False)
    ensure_doctype("Office Location", [
        ("latitude", "Latitude", "Float"), ("longitude", "Longitude", "Float"),
        ("radius", "Radius (metres)", "Int"),
    ])



def ensure_doctype(name, fields):
    if frappe.db.exists("DocType", name):
        return
    frappe.get_doc({
        "doctype": "DocType", "name": name, "module": "Custom", "custom": 1,
        "autoname": "Prompt", "track_changes": 1,
        "fields": [dict(fieldname=key, label=label, fieldtype=kind,
                        **({"precision": "8"} if kind == "Float" else {}))
                   for key, label, kind in fields],
        "permissions": [dict(role="System Manager", read=1, write=1, create=1),
                        dict(role="HR Manager", read=1, write=1, create=1)],
    }).insert()
