# GEM Mobile for ERPNext v15

Publish the contents of this directory at the root of a GitHub repository named gem_mobile. The package targets Frappe Framework 15.121.3 through the end of v15 and requires ERPNext and Frappe HR on the site.

On Frappe Cloud, add the repository and branch under the private bench group's Apps tab. Deploy the bench update, then choose GEM Mobile under the target site's Apps > Install App. On a provider-managed bench, supply the repository URL to the provider for installation.

Android starts a visible foreground location service after the employee opts in. The service can run after leaving or dismissing the app. Android force-stop, a device restart, revoked permissions or system termination can end updates. The service keeps credentials only in memory. Use Stop sharing in the notification or app to end updates. At check-out, Stop sharing at check-out is selected by default. Clearing it explicitly continues sharing. On the next check-in, the employee chooses again.

The server validates the employee's current check-in or explicitly continued check-out and stores one location per employee for up to 90 seconds. The manager map refreshes every 20 seconds and applies Employee read permissions and the assigned HR Manager role.

Verify on two employee phones and one manager phone. Opt in on both employee phones, dismiss one app, and move the devices. Confirm both names appear under the map and each row selects its marker. Check out with stop selected on one phone and cleared on the other. Confirm only the continuing employee remains. Stop from its notification and verify the point disappears. Also verify an employee who declines sharing never appears.

## Mobile check-in and check-out

Deploy version 1.1.0 to the bench and update the site before distributing the corresponding APK. The app posts to gem_mobile.attendance.punch and gets a fresh GPS fix at confirmation. The server uses the authenticated employee and site time. The Employee Checkin before-insert hook also validates older GEM Mobile submissions. Background location updates do not trigger attendance punches.

For an assigned Remote shift, the office radius does not apply. Otherwise both IN and OUT require a position within 50 metres of any configured physical Office Location. Coordinates come from the latitude and longitude fields. The Remote Location placeholder is excluded. A missing shift uses the office rule. Missing valid office coordinates blocks office punches. Normal ERPNext document permissions and site validations still apply.

On staging, verify both punch directions inside and outside the boundary with an office employee, and verify a Remote-assigned employee can punch away from the branches.
