"""Check mobile punch eligibility without creating attendance in a live site."""
import importlib.util
import json
import math
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class BaseCheckin:
    def validate_distance_from_shift_location(self):
        raise ValueError("assigned branch only")


class ShiftLocationTests(unittest.TestCase):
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
            "hrms.hr.doctype.employee_checkin.employee_checkin": SimpleNamespace(EmployeeCheckin=BaseCheckin),
            "hrms.hr.doctype.shift_assignment.shift_assignment": self.shift}):
            spec.loader.exec_module(self.api)
        self.locations = [SimpleNamespace(name="Branch A",custom_latitude_coordinates=10,custom_longitude_coordinates=80,custom_radius_range=20),
                        SimpleNamespace(name="Branch B",custom_latitude_coordinates=20,custom_longitude_coordinates=81,custom_radius_range=125)]
        self.assignments = []
        self.frappe.get_all.side_effect = lambda dt, **kw: self.locations if dt == "Shift Location" else self.assignments

    def punch(self, lat, lng, direction="IN"):
        self.api.validate_mobile_punch(SimpleNamespace(device_id="GEM Mobile", employee="EMP1",
            log_type=direction, latitude=lat, longitude=lng))

    def test_both_directions_at_either_office_and_radius_boundary(self):
        for direction in ("IN", "OUT"):
            self.punch(10, 80, direction)
            self.punch(20 + math.degrees(124.99/6371008.8), 81, direction)
            with self.assertRaisesRegex(ValueError, "configured radius"):
                self.punch(20 + math.degrees(125.01/6371008.8), 81, direction)

    def test_remote_and_office_persist_the_device_fix_for_both_directions(self):
        for shift, lat, lon in [("Remote", -12.345678, 79.876543), ("Office", 10, 80)]:
            self.shift.get_employee_shift.return_value = {"shift_type": SimpleNamespace(name=shift)}
            for direction in ("IN", "OUT"):
                doc = SimpleNamespace(employee="EMP1", device_id="GEM Mobile", log_type=direction,
                                      latitude=lat, longitude=lon)
                self.api.validate_mobile_punch(doc)
                self.assertEqual((doc.custom_latitude_line, doc.custom_longitude_line), (lat, lon))
                feature = json.loads(doc.custom_map)["features"][0]
                self.assertEqual(feature["geometry"]["coordinates"], [lon, lat])
        for direction in ("IN", "OUT"):
            with self.assertRaisesRegex(ValueError, "configured radius"):
                self.punch(22, 83, direction)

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
        self.locations[:] = [SimpleNamespace(name="Remote", custom_latitude_coordinates=0, custom_longitude_coordinates=0, custom_radius_range=0)]
        with self.assertRaisesRegex(ValueError, "No Shift Location"):
            self.punch(10,80)

    def test_assigned_branch_does_not_restrict_other_locations(self):
        self.shift.get_employee_shift.return_value = {"shift_type": SimpleNamespace(name="Day"), "shift_location":"Branch A"}
        doc = self.api.MobileEmployeeCheckin()
        doc.employee, doc.device_id = "EMP1", "GEM Mobile"
        doc.latitude, doc.longitude = 20, 81
        doc.is_new = lambda: True
        for doc.log_type in ("IN", "OUT"):
            self.api.validate_mobile_punch(doc)
            doc.validate_distance_from_shift_location()
        doc.device_id = "Other"
        with self.assertRaisesRegex(ValueError, "assigned branch"):
            doc.validate_distance_from_shift_location()

    def test_standard_coordinates_cannot_authorize_punch(self):
        branch = self.locations[0]
        branch.custom_latitude_coordinates = branch.custom_longitude_coordinates = branch.custom_radius_range = 0
        branch.latitude, branch.longitude, branch.checkin_radius = 10, 80, 20
        with self.assertRaisesRegex(ValueError, "configured radius"):
            self.punch(10, 80)
        branch.custom_latitude_coordinates, branch.custom_longitude_coordinates, branch.custom_radius_range = 11, 81, 30
        self.punch(11, 81)
        with self.assertRaisesRegex(ValueError, "configured radius"):
            self.punch(10, 80)

    def test_remote_location_on_regular_shift_for_both_punches(self):
        self.assignments = [SimpleNamespace(shift_type="GS Madhurawada", shift_location=" Remote ")]
        start = datetime(2026, 12, 9, 22)
        self.shift.get_employee_shift.return_value = {
            "shift_type": SimpleNamespace(name="GS Madhurawada"), "start_datetime": start}
        for direction in ("IN", "OUT"):
            self.punch(22, 83, direction)
            query = self.frappe.get_all.call_args.kwargs
            self.assertEqual(query["filters"]["shift_type"], "GS Madhurawada")
            self.assertEqual(query["filters"]["start_date"], ["<=", start.date()])
            self.assertIn("shift_location", query["fields"])
        self.assignments[0].shift_location = "Madhurawada"
        for direction in ("IN", "OUT"):
            with self.assertRaisesRegex(ValueError, "configured radius"):
                self.punch(22, 83, direction)
            self.punch(20, 81, direction)

    def test_remote_location_outside_hours_and_mixed_assignments(self):
        self.assignments = [SimpleNamespace(shift_type="Day", shift_location="REMOTE")]
        for direction in ("IN", "OUT"):
            self.punch(22, 83, direction)
        self.assignments.append(SimpleNamespace(shift_type="Night", shift_location="Office"))
        with self.assertRaisesRegex(ValueError, "configured radius"):
            self.punch(22, 83)
