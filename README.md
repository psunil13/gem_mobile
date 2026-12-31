# GEM Mobile for ERPNext v15

Install on a Frappe v15 bench with ERPNext and Frappe HR installed. Add the psunil13/gem_mobile main branch to the bench and deploy. Install GEM Mobile on each new site. For existing sites, update the bench and migrate the site. Confirm the site's Apps page shows the deployed commit.

## Included automatically

- The APK's get_employee_connect_directory, get_my_leave_balances and get_my_attendance_summary calls are handled by Python methods. No Server Script configuration is required. Existing enabled scripts under those names retain priority for eligible users.
- Active employees see the active work directory, including company email and profile image. HR Managers without an employee link need Employee read access and see permitted records. The built-in directory excludes personal email and phone numbers.
- Employees see their own HRMS leave allocations and submitted attendance from the first of the month through today. Work From Home counts as present. Worked Today runs from the first IN to the latest OUT, or to site time while checked in.
- Install and migration add missing fields only. Department gets custom_enable_live_tracking. Shift Location gets custom_radius_range, custom_latitude_coordinates and custom_longitude_coordinates. Employee Checkin gets custom_latitude_line, custom_longitude_line and custom_map. Existing field settings and client records remain untouched.

## Client-specific setup

1. Link active Employee records to the correct user accounts. Assign HR Manager only where appropriate. Configure standard ERP permissions for Employee Checkin creation and reading, leave, attendance and payroll. Provide the client's leave allocations and HR data.
2. Populate the three custom Shift Location fields with the client's latitude, longitude and positive radius in metres. Verify precision before use. The legacy Office Location records and standard coordinate fields are not used. Missing locations block non-Remote punches.
3. A submitted active assignment with Remote as Shift Type or Shift Location permits GEM mobile check-in and check-out anywhere with a valid GPS fix. Otherwise the punch must fall within any configured Shift Location. Outside shift hours all assignments covering the date must qualify for the Remote exemption.
4. Enable Live Tracking on participating departments. Sharing is off by default and requires the employee's opt-in and device permissions. Checkout can continue sharing. Uncheck and confirm to stop at checkout. Only HR Managers can access the map for permitted active employees. Movement alerts require permission to read Employee Checkin coordinates.
5. Verify employee and HR logins on a test site. Check the three API responses, directory filters, leave and attendance totals, both punches and department tracking visibility. No client data or credentials are included. The hidden chat and friend features are outside this installation.
