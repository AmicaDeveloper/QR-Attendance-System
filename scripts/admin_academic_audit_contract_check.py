"""Replays API contracts for SUPER_ADMIN, ACADEMIC_ADMIN, and AUDIT_REVIEWER pages against a running backend.

Usage:
    DEMO_PASSWORD=... python scripts/admin_academic_audit_contract_check.py
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

B = os.environ.get("KUQR_API", "http://127.0.0.1:5173/api/v1")
PW = os.environ.get("DEMO_PASSWORD", "demo-pass-123")
fails = []

def call(method, path, token=None, params=None, body=None):
    url = B + path + ("?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        r = urllib.request.urlopen(req)
        data, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        data, status = e.read(), e.code
    return status, (json.loads(data) if data else None)

def check(label, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + label + (f"  [{extra}]" if extra else ""))
    if not ok:
        fails.append(label)

def keys(obj, wanted):
    return all(k in obj for k in wanted)

def login(email):
    s, j = call("POST", "/auth/login/", body={"email": email, "password": PW})
    assert s == 200, f"Login failed for {email}: {s} {j}"
    return j["data"]["access"]

def run():
    print("=" * 60)
    print("Kampala University QR Attendance - Contract Check")
    print("Roles: Super Admin, Academic Admin, Audit Reviewer")
    print("Target API:", B)
    print("=" * 60)

    try:
        admin_tok = login("admin@demo.test")
        acad_tok = login("academic@demo.test")
        audit_tok = login("audit@demo.test")
        student_tok = login("student1@demo.test")
    except Exception as e:
        print(f"Authentication failed: {e}")
        print("Ensure the backend and seed data are running. (manage.py seed_demo_data --password ...)")
        sys.exit(1)

    # 1. Super Administrator Contract Checks
    print("\n[1] Super Administrator Contract Checks")
    s, j = call("GET", "/analytics/admin/", admin_tok)
    d = j.get("data", {})
    check("admin dashboard endpoint", s == 200 and keys(d, ["totals", "sessions_by_status", "attendance", "distribution", "by_department", "usage_trend", "pending_corrections", "recent_activity"]))
    check("admin dashboard totals", keys(d.get("totals", {}), ["students", "lecturers", "departments", "programmes", "courses", "attendance_sessions"]))

    s, j = call("GET", "/users/", admin_tok, {"page_size": 10})
    check("users list endpoint", s == 200 and isinstance(j.get("data"), list) and len(j.get("data", [])) > 0)
    if j.get("data"):
        check("user object shape", keys(j["data"][0], ["id", "email", "full_name", "is_active", "is_locked", "roles"]))

    s, j = call("GET", "/departments/", admin_tok)
    check("departments list endpoint", s == 200 and isinstance(j.get("data"), list))

    s, j = call("GET", "/programmes/", admin_tok)
    check("programmes list endpoint", s == 200 and isinstance(j.get("data"), list))

    s, j = call("GET", "/courses/", admin_tok)
    check("courses list endpoint", s == 200 and isinstance(j.get("data"), list))

    s, j = call("GET", "/attendance/sessions/", admin_tok)
    check("sessions list endpoint", s == 200 and isinstance(j.get("data"), list))

    s, j = call("GET", "/attendance/rules/", admin_tok)
    check("attendance rules list endpoint", s == 200 and isinstance(j.get("data"), list))
    if j.get("data"):
        check("rule object shape", keys(j["data"][0], ["id", "late_after_minutes", "token_ttl_seconds", "refresh_interval_seconds", "low_attendance_threshold"]))

    s, j = call("GET", "/announcements/", admin_tok)
    check("announcements list endpoint", s == 200 and isinstance(j.get("data"), list))

    s, j = call("GET", "/audit-logs/", admin_tok, {"page_size": 10})
    check("audit logs list endpoint", s == 200 and isinstance(j.get("data"), list))
    if j.get("data"):
        check("audit log object shape", keys(j["data"][0], ["id", "action", "outcome", "created_at"]))

    s, j = call("GET", "/audit-logs/actions/", admin_tok)
    check("audit log actions endpoint", s == 200 and isinstance(j.get("data"), list))

    # 2. Academic Administrator Contract Checks
    print("\n[2] Academic Administrator Contract Checks")
    s, j = call("GET", "/analytics/academic/", acad_tok)
    ad = j.get("data", {})
    check("academic dashboard endpoint", s == 200 and keys(ad, ["attendance", "distribution", "departments", "programmes", "courses", "lecturers", "exceptions", "follow_up"]))
    check("academic exceptions metrics", keys(ad.get("exceptions", {}), ["pending_corrections", "manual_entries"]))
    check("academic follow-up students", keys(ad.get("follow_up", {}), ["min_sessions", "total", "students"]))

    s, j = call("GET", "/courses/", acad_tok)
    check("academic courses scoped access", s == 200 and isinstance(j.get("data"), list))

    # 3. Privacy / Audit Reviewer Contract Checks
    print("\n[3] Privacy / Audit Reviewer Contract Checks")
    s, j = call("GET", "/analytics/audit/", audit_tok)
    aud = j.get("data", {})
    check("audit dashboard endpoint", s == 200 and keys(aud, ["days", "events", "by_outcome", "security", "sensitive_activity", "top_actions", "trend", "top_actors"]))
    check("audit security metrics", keys(aud.get("security", {}), ["failed_logins", "denied_logins", "accounts_locked", "rejected_check_ins"]))

    s, j = call("GET", "/attendance/revisions/", audit_tok)
    check("attendance revisions endpoint", s == 200 and isinstance(j.get("data"), list))
    if j.get("data"):
        check("revision object shape", keys(j["data"][0], ["id", "record", "course_code", "student_registration_number", "previous_status", "new_status", "reason"]))

    # 4. Strict RBAC Enforcement Checks
    print("\n[4] Strict Server-Side RBAC Enforcement Checks")
    s, _ = call("GET", "/analytics/admin/", student_tok)
    check("student blocked from admin dashboard", s == 403, f"HTTP {s}")

    s, _ = call("GET", "/audit-logs/", student_tok)
    check("student blocked from audit logs", s == 403, f"HTTP {s}")

    s, _ = call("POST", "/users/", audit_tok, body={"email": "hacker@test.com", "full_name": "Unauthorized User"})
    check("audit reviewer blocked from creating users", s == 403, f"HTTP {s}")

    s, _ = call("POST", "/attendance/rules/", acad_tok, body={"late_after_minutes": 20})
    check("academic admin blocked from modifying global rules", s == 403, f"HTTP {s}")

    print("\n" + "=" * 60)
    if fails:
        print(f"FAILED ({len(fails)} checks failed)")
        sys.exit(1)
    else:
        print("ALL CONTRACT CHECKS PASSED SUCCESSFULLY")
        print("=" * 60)

if __name__ == "__main__":
    run()
