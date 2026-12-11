"""Check mobile punch eligibility without creating attendance in a live site."""
import importlib.util
import math
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class OfficeFenceTests(unittest.TestCase):
    def setUp(self):
        self.frappe = MagicMock()
        self.frappe.whitelist.side_effect = lambda **kwargs: lambda function: function
        self.frappe.throw.side_effect = lambda message, *args: (_ for _ in ()).throw(ValueError(message))
        self.frappe.db.get_value.return_value = "EMP1"
        self.shift = MagicMock()
        self.shift.get_employee_shift.return_value = {}
        utils = MagicMock()
        utils.now_datetime.return_value = datetime(2026,12,10,10)
        source = Path(__file__).resolve().parents[1] / "gem_mobile" / "attendance.py"
        spec = importlib.util.spec_from_file_location("attendance", source)
        self.api = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"frappe": self.frappe, "frappe.utils": utils,
            "hrms.hr.doctype.shift_assignment.shift_assignment": self.shift}):
            spec.loader.exec_module(self.api)
        self.offices = [SimpleNamespace(name="Branch A",latitude=10,longitude=80,radius=20),
                        SimpleNamespace(name="Branch B",latitude=20,longitude=81,radius=125)]
        self.assignments = []
        self.frappe.get_all.side_effect = lambda dt, **kw: self.offices if dt == "Office Location" else self.assignments

    def punch(self, lat, lng, direction="IN"):
        self.api.validate_mobile_punch(SimpleNamespace(device_id="GEM Mobile", employee="EMP1",
            log_type=direction, latitude=lat, longitude=lng))

    def test_both_directions_at_either_office_and_radius_boundary(self):
        for direction in ("IN", "OUT"):
            self.punch(10, 80, direction)
            self.punch(20 + math.degrees(124.99/6371008.8), 81, direction)
            with self.assertRaisesRegex(ValueError, "configured radius"):
                self.punch(20 + math.degrees(125.01/6371008.8), 81, direction)

    def test_remote_active_shift_is_exempt(self):
        self.shift.get_employee_shift.return_value = {"shift_type": SimpleNamespace(name="Remote")}
        self.punch(22, 83, "OUT")
        self.frappe.get_all.assert_not_called()

    def test_date_assignment_only_exempts_exclusively_remote(self):
        self.assignments.append(SimpleNamespace(shift_type="Remote"))
        self.punch(22,83)
        self.assignments.append(SimpleNamespace(shift_type="Office"))
        with self.assertRaisesRegex(ValueError, "configured radius"):
            self.punch(22,83)

    def test_missing_invalid_coordinates_and_remote_placeholder(self):
        for lat in (None, float('nan'), 91):
            with self.assertRaisesRegex(ValueError, "GPS"):
                self.punch(lat,80)
        self.offices[:] = [SimpleNamespace(name="Remote Location", latitude=10, longitude=80)]
        with self.assertRaisesRegex(ValueError, "No office"):
            self.punch(10,80)
