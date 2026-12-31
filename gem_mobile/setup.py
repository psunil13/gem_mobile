"""Install missing fields only. Existing field settings and records are preserved."""
import frappe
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

    install_checkin_script()


def install_checkin_script():
    """Preserve site edits, disabled scripts and the original BTCT installation."""
    title = "GEM Mobile Employee Checkin Defaults"
    for name in (title, "BTCT Employee Checkin Defaults"):
        if frappe.db.exists("Client Script", name):
            return
    frappe.get_doc({
        "doctype": "Client Script",
        "name": title,
        "dt": "Employee Checkin",
        "view": "Form",
        "enabled": 1,
        "script": CHECKIN_SCRIPT,
    }).insert(ignore_permissions=True)


CHECKIN_SCRIPT = r"""(() => {
    const active = (frm, doc) => frm.doc === doc && frm.is_new() &&
        cur_frm === frm && frappe.get_route()[2] === doc.name;

    async function serverClock() {
        const res = await fetch('/api/method/ping', {cache: 'no-store'});
        const stamp = Date.parse(res.headers.get('Date'));
        if (!res.ok || !Number.isFinite(stamp)) frappe.throw(__('Unable to sync time. Please refresh.'));
        const start = performance.now();
        return () => moment.tz(stamp + performance.now() - start,
            frappe.boot.time_zone.system).format('YYYY-MM-DD HH:mm:ss');
    }

    async function nextPunch(frm, doc, time) {
        const employee = doc.employee;
        if (!employee) return;
        const day = time.slice(0, 10);
        const rows = await frappe.db.get_list('Employee Checkin', {
            fields: ['log_type'],
            filters: {employee, time: ['between', [day + ' 00:00:00', day + ' 23:59:59']]},
            order_by: 'time desc, creation desc', limit: 1
        });
        if (active(frm, doc) && doc.employee === employee)
            await frm.set_value('log_type', rows[0]?.log_type === 'IN' ? 'OUT' : 'IN');
    }

    function locate(frm, doc) {
        const warn = () => {
            if (active(frm, doc)) frm.set_intro(__('Allow browser location access and reopen this form.'), 'orange');
        };
        if (!navigator.geolocation) return warn();
        navigator.geolocation.getCurrentPosition(({coords}) => {
            if (!active(frm, doc)) return;
            const {latitude, longitude} = coords;
            const point = {type: 'Feature', properties: {},
                geometry: {type: 'Point', coordinates: [longitude, latitude]}};
            const geo = JSON.stringify({type: 'FeatureCollection', features: [point]});
            const values = {latitude, longitude, custom_map: geo, geolocation: geo,
                custom_latitude_line: latitude, custom_longitude_line: longitude};
            for (const key of Object.keys(values)) if (!frm.fields_dict[key]) delete values[key];
            frm.set_value(values);
        }, warn, {enableHighAccuracy: true, maximumAge: 0, timeout: 20000});
    }

    const times = frm => ['time', 'custom_date_time'].filter(key => frm.fields_dict[key]);
    frappe.ui.form.on('Employee Checkin', {
        async refresh(frm) {
            clearInterval(frm.gemTimer);
            frm.gemClock = null;
            for (const key of times(frm)) frm.set_df_property(key, 'read_only', 1);
            if (!frm.is_new()) return;
            const doc = frm.doc;
            locate(frm, doc);
            const now = await serverClock();
            if (!active(frm, doc)) return;
            frm.gemClock = now;
            const tick = () => {
                if (!active(frm, doc) || frm.gemClock !== now) return clearInterval(timer);
                if (frm.saving) return;
                const time = now();
                for (const key of times(frm)) {
                    const field = frm.fields_dict[key];
                    if (!field.df.read_only) frm.set_df_property(key, 'read_only', 1);
                    if (doc[key] !== time) {
                        doc[key] = time;
                        frm.refresh_field(key);
                    }
                    field.$input?.prop('disabled', true).prop('readonly', true);
                }
            };
            const timer = frm.gemTimer = setInterval(tick, 1000);
            tick();
            if (!doc.employee) {
                const {message} = await frappe.db.get_value('Employee',
                    {user_id: frappe.session.user, status: 'Active'}, 'name');
                if (active(frm, doc) && !doc.employee && message?.name)
                    return frm.set_value('employee', message.name);
            }
            await nextPunch(frm, doc, now());
        },
        employee(frm) {
            if (frm.is_new() && frm.gemClock) return nextPunch(frm, frm.doc, frm.gemClock());
        },
        async validate(frm) {
            if (!frm.is_new()) return;
            const doc = frm.doc, now = await serverClock();
            await nextPunch(frm, doc, now());
            if (active(frm, doc)) {
                const time = now();
                await frm.set_value(Object.fromEntries(times(frm).map(key => [key, time])));
            }
        }
    });
})();"""
