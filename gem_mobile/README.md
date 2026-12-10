# GEM Mobile for ERPNext

Install the Frappe app in this directory on the bench serving the mobile app's configured ERPNext site. The site must already have the Employee and Employee Checkin DocTypes. With the package available as a Git repository rooted at this directory, use the normal bench deployment:

    bench get-app <gem_mobile repository URL>
    bench --site <site> install-app gem_mobile
    bench restart

The mobile client posts its current coordinates after an opted-in check-in and every 25 seconds while the app is in the foreground. The server verifies ownership and the latest check-in and stores one point per employee in the site cache for up to 90 seconds. The map refreshes every 20 seconds and applies ERPNext Employee read permissions and an assigned HR Manager role. Check-out invalidates the check-in used for updates. After restarting the app, an employee can explicitly resume sharing from their active check-in.

To verify deployment, sign in with an employee test account, opt in, and open the map on a second device with an authorized manager account. Verify the point disappears after stopping sharing or checking out, and that a second employee who checks in without opting in never appears.
