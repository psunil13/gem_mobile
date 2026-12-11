"""Exercise the privacy boundary without a running Frappe bench."""
import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.frappe = MagicMock()
        self.frappe.whitelist.side_effect = lambda **kwargs: lambda fn: fn
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = PermissionError
        source = Path(__file__).resolve().parents[1] / "gem_mobile" / "api.py"
        spec = importlib.util.spec_from_file_location("tracking_api", source)
        self.api = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"frappe": self.frappe}):
            spec.loader.exec_module(self.api)
        self.policy = patch.object(self.api, "department_allows_tracking", return_value=True)
        self.allowed = self.policy.start()
        self.addCleanup(self.policy.stop)

    def test_employee_occasions_only_return_recurring_dates(self):
        from datetime import date
        today = date(2026, 12, 11)
        utils = MagicMock()
        utils.getdate.side_effect = lambda value=today: value
        self.frappe.db.exists.return_value = True
        self.frappe.get_all.return_value = [SimpleNamespace(employee_name="Example",
            date_of_birth=date(1990, 2, 17), date_of_joining=None)]
        with patch.dict(sys.modules, {"frappe.utils": utils}):
            events = self.api.employee_occasions()
        self.assertEqual(events, [dict(employee_name="Example", kind="birthday", month=2,
                                       day=17, starts_next_year=False)])
        self.assertEqual(self.frappe.get_all.call_args.kwargs["filters"], {"status": "Active"})
        self.frappe.db.exists.return_value = False
        self.frappe.has_permission.return_value = False
        with patch.dict(sys.modules, {"frappe.utils": utils}), self.assertRaises(PermissionError):
            self.api.employee_occasions()

    def test_disabled_department_blocks_publishing(self):
        self.allowed.return_value = False
        with self.assertRaises(PermissionError):
            self.api.publish("IN1", 17, 82)
        self.frappe.cache.return_value.set_value.assert_not_called()

    def test_checkout_rejects_late_update(self):
        self.frappe.db.get_value.side_effect = ["EMP1", SimpleNamespace(name="OUT2", log_type="OUT")]
        with self.assertRaises(PermissionError):
            self.api.publish("IN1", 17.0, 82.0)
        self.frappe.cache.return_value.set_value.assert_not_called()

    def test_only_current_checkin_can_publish(self):
        self.frappe.db.get_value.side_effect = ["EMP1", SimpleNamespace(name="IN2", log_type="IN")]
        with self.assertRaises(PermissionError):
            self.api.publish("IN1", 17.0, 82.0)

    def test_ordinary_account_cannot_list(self):
        self.frappe.db.exists.return_value = False
        with self.assertRaises(PermissionError):
            self.api.locations()
        self.frappe.db.exists.assert_called_once_with("Has Role", {"parent": self.frappe.session.user, "parenttype": "User", "parentfield": "roles", "role": "HR Manager"})
        self.frappe.get_list.assert_not_called()

    def test_opted_in_position_reaches_manager_map_and_stop_removes_it(self):
        employee = SimpleNamespace(name="EMP1", employee_name="Employee One")
        current = SimpleNamespace(name="IN1", log_type="IN")
        self.frappe.db.get_value.side_effect = lambda doctype, *a, **kw: employee.name if doctype == "Employee" else current
        self.frappe.get_list.return_value = [employee]
        cache = {}
        self.frappe.cache.return_value.set_value.side_effect = lambda k,v,**kw: cache.update({k:v})
        self.frappe.cache.return_value.get_value.side_effect = cache.get
        self.frappe.cache.return_value.delete_value.side_effect = cache.pop
        self.api.publish("IN1", 17.5, 83.1)
        self.assertEqual(self.api.locations()[0]["longitude"], 83.1)
        self.api.stop()
        self.assertEqual(self.api.locations(), [])

    def test_map_drops_stale_and_checked_out_points(self):
        self.frappe.get_list.return_value = [SimpleNamespace(name=i, employee_name=i) for i in ["active", "stale", "out"]]
        self.frappe.cache.return_value.get_value.side_effect = [
            {"updated": 999, "checkin": "IN1"}, {"updated": 900, "checkin": "IN2"},
            {"updated": 999, "checkin": "IN3"},
        ]
        self.frappe.db.get_value.side_effect = [
            SimpleNamespace(name="IN1", log_type="IN"), SimpleNamespace(name="OUT3", log_type="OUT"),
        ]
        with patch.object(self.api.time, "time", return_value=1000):
            self.assertEqual([p["employee"] for p in self.api.locations()], ["active"])

    def test_continue_after_checkout_is_explicit_and_visible(self):
        out = SimpleNamespace(name="OUT2", log_type="OUT")
        self.frappe.db.get_value.side_effect = lambda doctype, *a, **kw: "EMP1" if doctype == "Employee" else out
        self.api.publish("OUT2", 17.5, 83.1, after_checkout=True)
        point = self.frappe.cache.return_value.set_value.call_args.args[1]
        self.assertEqual(point["log_type"], "OUT")
        self.frappe.cache.return_value.get_value.return_value = point
        self.frappe.get_list.return_value = [SimpleNamespace(name="EMP1", employee_name="Employee One")]
        self.assertEqual(self.api.locations()[0]["employee"], "EMP1")
        with self.assertRaises(PermissionError):
            self.api.publish("OUT2", 17.5, 83.1)

    def test_manager_can_view_multiple_current_shares(self):
        employees = [SimpleNamespace(name=i, employee_name=i) for i in ("E1", "E2")]
        self.frappe.get_list.return_value = employees
        self.frappe.cache.return_value.get_value.side_effect = [
            {"checkin": e.name + "-IN", "updated": 999, "latitude": 17.5, "longitude": 83.1} for e in employees]
        self.frappe.db.get_value.side_effect = [SimpleNamespace(name=e.name + "-IN", log_type="IN") for e in employees]
        with patch.object(self.api.time, "time", return_value=1000):
            self.assertEqual([p["employee"] for p in self.api.locations()], ["E1", "E2"])
