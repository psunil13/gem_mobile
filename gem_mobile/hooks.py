app_name = "gem_mobile"
app_title = "GEM Mobile"
app_publisher = "GEM HR"
app_description = "Employee location sharing"

required_apps = ["erpnext", "hrms"]
override_doctype_class = {"Employee Checkin": "gem_mobile.attendance.MobileEmployeeCheckin"}
doc_events = {
    "Employee Checkin": {"before_insert": "gem_mobile.attendance.validate_mobile_punch"}
}

after_install = "gem_mobile.setup.install_customizations"
after_migrate = "gem_mobile.setup.install_customizations"
