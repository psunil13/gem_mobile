"""Contract tests for clean installs and sites with existing Server Scripts."""
from datetime import datetime
import importlib.util
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace as Row
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1] / "gem_mobile"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.f = MagicMock()
        self.f.whitelist.side_effect = lambda **kw: lambda fn: fn
        self.f.session.user = "staff@example.org"
        self.f.db.get_value.return_value = "EMP-1"
        self.f.get_roles.return_value = []
        self.f.throw.side_effect = PermissionError
        self.scripts = MagicMock()
        self.scripts.get_server_script_map.return_value = {}
        self.handler = MagicMock()
        self.leave = MagicMock()
        self.custom = MagicMock()
        modules = patch.dict(sys.modules, {
            "frappe": self.f, "frappe.handler": self.handler,
            "frappe.utils": Row(now_datetime=lambda: datetime(2026, 12, 31, 15), get_datetime=lambda t:t),
            "frappe.core.doctype.server_script.server_script_utils": self.scripts,
            "hrms.hr.doctype.leave_application.leave_application": self.leave,
            "frappe.custom.doctype.custom_field.custom_field": self.custom,
        })
        modules.start()
        self.addCleanup(modules.stop)
        self.api = load("self_service")

    def test_routes_and_install(self):
        hooks = load("hooks")
        self.assertEqual(len(hooks.override_whitelisted_methods), 3)
        for key, path in hooks.override_whitelisted_methods.items():
            self.assertEqual(path, "gem_mobile.self_service." + key)
            self.assertTrue(callable(getattr(self.api, key)))
        self.assertEqual(hooks.after_install, hooks.after_migrate)
        setup = load("setup")
        setup.install_customizations()
        setup.install_customizations()
        for call in self.custom.create_custom_fields.call_args_list:
            self.assertFalse(call.kwargs["update"])
            self.assertEqual(sum(map(len, call.args[0].values())), 7)

    def test_directory(self):
        self.f.get_all.return_value = [{"name":"E2","employee_name":"Test"}]
        self.assertEqual(self.api.get_employee_connect_directory()["employees"][0]["employee_id"], "E2")
        query = self.f.get_all.call_args.kwargs
        self.assertEqual(query["filters"], {"status":"Active"})
        self.assertFalse({"cell_number","personal_email","user_id"} & set(query["fields"]))

    def test_unmapped(self):
        self.f.db.get_value.return_value = None
        with self.assertRaises(PermissionError):
            self.api.get_employee_connect_directory()
        self.assertEqual(self.api.get_my_leave_balances()["leave_balances"], [])
        self.assertEqual(self.api.get_my_attendance_summary()["today"]["working_minutes"], 0)
        self.f.get_roles.return_value = ["HR Manager"]
        self.f.get_list.return_value = []
        self.api.get_employee_connect_directory()
        self.f.get_list.assert_called_once()
        self.f.get_all.assert_not_called()

    def test_leave(self):
        self.leave.get_leave_details.return_value = {"leave_allocation":{"Annual":{
            "total_leaves":10,"remaining_leaves":6.5,"leaves_taken":3}}}
        row = self.api.get_my_leave_balances()["leave_balances"][0]
        self.assertEqual((row["allocated"],row["used"],row["balance"],row["percentage"]),(10,3,6.5,65))
        self.assertEqual(self.leave.get_leave_details.call_args.args[0],"EMP-1")

    def test_month_and_minutes(self):
        punches = [Row(time=datetime(2026,12,31,h),log_type=k) for h,k in [(9,"IN"),(12,"OUT"),(13,"IN"),(14,"OUT")]]
        self.f.get_all.side_effect = [["Present","Half Day","Work From Home","Absent"],punches,[],punches[:3]]
        result = self.api.get_my_attendance_summary()
        self.assertEqual(result["attendance"], {"present":2,"absent":1,"half_day":1})
        self.assertEqual(result["today"]["working_minutes"],300)
        self.assertEqual(self.api.get_my_attendance_summary()["today"]["working_minutes"],360)
        for call in self.f.get_all.call_args_list:
            self.assertEqual(call.kwargs["filters"]["employee"], "EMP-1")

    def test_existing_scripts(self):
        for key in load("hooks").override_whitelisted_methods:
            self.scripts.get_server_script_map.return_value = {"_api":{key:"existing"}}
            getattr(self.api,key)()
            self.handler.run_server_script.assert_called_with("existing")
