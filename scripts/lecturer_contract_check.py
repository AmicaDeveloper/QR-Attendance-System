"""Replays the requests the LECTURER pages make (same paths, parameters and body shapes) against a running backend and checks that
each response carries the fields the pages read. Catches front/back mismatches that mocked tests cannot.

Usage: DEMO_PASSWORD=... python3 scripts/lecturer_contract_check.py   (dev stack running; uses the synthetic demo accounts)"""
import datetime, json, os, sys, urllib.error, urllib.parse, urllib.request

B = os.environ.get("KUQR_API", "http://127.0.0.1:5173/api/v1")
PW = os.environ["DEMO_PASSWORD"]
fails = []

def call(method, path, token=None, params=None, body=None, raw=False):
    url = B + path + ("?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token: req.add_header("Authorization", "Bearer " + token)
    try:
        r = urllib.request.urlopen(req); data, status, ctype = r.read(), r.status, r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        data, status, ctype = e.read(), e.code, e.headers.get("Content-Type", "")
    if raw: return status, ctype, data
    return status, (json.loads(data) if data else None)

def check(label, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + label + (f"  [{extra}]" if extra else ""))
    if not ok: fails.append(label)

def keys(obj, wanted): return all(k in obj for k in wanted)

s, j = call("POST", "/auth/login/", body={"email": "lecturer@demo.test", "password": PW}); T = j["data"]["access"]
iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")
now = datetime.datetime.now(datetime.timezone.utc)

# ---- dashboard
s, j = call("GET", "/analytics/lecturer/", T); d = j["data"]
check("dashboard fields", s == 200 and keys(d, ["attendance", "distribution", "total_enrolled_students", "courses", "today_classes", "active_sessions", "recent_sessions", "trend", "follow_up"]))
check("dashboard course row fields", keys(d["courses"][0], ["id", "code", "title", "enrolled", "sessions_closed", "rate", "threshold", "below_threshold"]))
if d["trend"]: check("trend row fields", keys(d["trend"][0], ["course_code", "date", "rate"]))
if d["follow_up"]["students"]: check("follow-up row fields", keys(d["follow_up"]["students"][0], ["student", "course", "registration_number", "name", "course_code", "total", "attended", "rate", "threshold"]))
cid = d["courses"][0]["id"]
s, j = call("GET", "/analytics/lecturer/", T, {"course": cid}); check("dashboard course filter accepted", s == 200)
# ---- courses
s, j = call("GET", "/courses/", T, {"page_size": 100, "ordering": "code"}); c = j["data"][0]
check("course list fields", s == 200 and keys(c, ["id", "code", "title", "semester_label", "year_of_study", "credit_units", "assigned_lecturers"]) and "pagination" in j)
s, j = call("GET", f"/courses/{cid}/", T); check("course detail", s == 200 and j["data"]["assigned_lecturers"][0].get("name"))
# ---- roster
s, j = call("GET", "/enrolments/", T, {"course": cid, "status": "ACTIVE", "page_size": 200, "ordering": "created_at"})
check("roster fields (no contact details for lecturers)", s == 200 and keys(j["data"][0], ["id", "student", "student_registration_number", "student_name"]) and "email" not in j["data"][0] and "phone" not in j["data"][0])
s, j = call("GET", "/enrolments/", T, {"course": cid, "status": "ACTIVE", "search": "demo", "page_size": 10}); check("roster search", s == 200 and len(j["data"]) > 0)
# ---- sessions list with the page's filter names
s, j = call("GET", "/attendance/sessions/", T, {"course": cid, "status": "CLOSED", "from_": iso(now - datetime.timedelta(days=60)), "to": iso(now), "page": 1, "ordering": "-scheduled_start"})
check("sessions list with from_/to/ordering", s == 200 and keys(j["data"][0], ["id", "course", "course_code", "title", "scheduled_start", "scheduled_end", "status", "lecturer_name"]), f"{len(j['data'])} rows")
s, j = call("GET", "/attendance/sessions/", T, {"search": "Lecture", "page_size": 10}); check("sessions search (used by the reports page)", s == 200)
# ---- schedule exactly as the form does (ISO with milliseconds, late_after_minutes null)
start = now + datetime.timedelta(minutes=10)
body = {"course": cid, "title": "Contract check", "scheduled_start": iso(start), "scheduled_end": iso(start + datetime.timedelta(minutes=50)), "late_after_minutes": None}
s, j = call("POST", "/attendance/sessions/", T, body=body); check("schedule session (form body shape)", s == 201, j["data"].get("status") if s == 201 else json.dumps(j)[:160]); sid = j["data"]["id"]
s, j = call("PATCH", f"/attendance/sessions/{sid}/", T, body={"title": "Contract check 2", "scheduled_start": iso(start), "scheduled_end": iso(start + datetime.timedelta(minutes=50)), "late_after_minutes": 10}); check("edit scheduled session", s == 200 and j["data"]["late_after_minutes"] == 10)
s, j = call("POST", f"/attendance/sessions/{sid}/open/", T); check("open session", s == 200 and j["data"]["status"] == "OPEN")
s, j = call("GET", f"/attendance/sessions/{sid}/", T); check("session detail fields", s == 200 and keys(j["data"], ["course_code", "title", "lecturer_name", "scheduled_start", "status"]))
s, j = call("POST", f"/attendance/sessions/{sid}/qr/", T); q = j["data"]; check("QR fields used by the display", keys(q, ["payload", "image", "expires_at", "refresh_in_seconds", "ttl_seconds"]))
s, j = call("GET", f"/attendance/sessions/{sid}/live/", T); lv = j["data"]
check("live fields", s == 200 and keys(lv, ["enrolled", "present", "late", "manual", "excused", "absent", "pending_review", "attendance_percentage", "recent"]))
# ---- manual entry exactly as the modal sends it
r_s, rj = call("GET", "/enrolments/", T, {"course": cid, "status": "ACTIVE", "search": "DEMO/005", "page_size": 10}); st = rj["data"][0]["student"]
s, j = call("POST", "/attendance/records/manual/", T, body={"session": sid, "student": st, "status": "MANUAL_ENTRY", "reason": "Contract check: phone battery dead"}); check("manual entry", s == 201 and j["data"]["method"] == "MANUAL", j["data"].get("operator_name") if s == 201 else json.dumps(j)[:160])
s, j = call("GET", f"/attendance/sessions/{sid}/live/", T); check("live shows the manual entry", j["data"]["manual"] == 1 and j["data"]["recent"][0]["method"] == "MANUAL")
s, j = call("POST", f"/attendance/sessions/{sid}/close/", T); check("close returns the summary the page shows", s == 200 and keys(j["data"]["summary"], ["enrolled", "checked_in", "marked_absent"]), str(j["data"]["summary"]))
# ---- records page
s, j = call("GET", "/attendance/records/", T, {"course": cid, "session": sid, "status": "ABSENT", "search": "demo", "date_from": iso(now - datetime.timedelta(days=1)), "date_to": iso(now + datetime.timedelta(days=1)), "page": 1, "ordering": "-session__scheduled_start"})
rec = j["data"][0]; check("records list with the page's filters", s == 200 and keys(rec, ["id", "session_date", "course_code", "student_name", "student_registration_number", "status", "method", "pending_correction", "operator_name"]), f"{len(j['data'])} rows")
s, j = call("POST", f"/attendance/records/{rec['id']}/correct/", T, body={"status": "EXCUSED", "reason": "Contract check: medical note"}); check("correct a record", s == 200 and j["data"]["status"] == "EXCUSED")
s, j = call("GET", f"/attendance/records/{rec['id']}/", T); rv = j["data"]["revisions"]
check("record detail shows revisions with actor and reason", s == 200 and keys(rv[0], ["previous_status", "new_status", "actor_name", "reason", "created_at"]) and rv[0]["previous_status"] == "ABSENT")
# ---- corrections page
s, j = call("GET", "/attendance/corrections/", T, {"status": "PENDING", "page": 1, "ordering": "created_at"}); check("corrections list", s == 200 and "pagination" in j)
# ---- reports page
s, j = call("GET", "/reports/", T); cat = {r["type"]: r for r in j["data"]["reports"]}
check("catalogue for a lecturer", s == 200 and set(cat) == {"students", "courses", "sessions", "absenteeism", "late", "corrections"}, ", ".join(sorted(cat)))
check("catalogue parameters cover everything the form renders", all(p in cat["courses"]["parameters"] for p in ["course", "date_from", "date_to", "detail"]) and "student" in cat["students"]["parameters"] and {"session", "lecturer"} <= set(cat["sessions"]["parameters"]) and "min_absences" in cat["absenteeism"]["parameters"])
for rt, params in (("courses", {"course": cid, "detail": "true", "date_from": "2026-01-01"}), ("sessions", {"session": sid}), ("sessions", {}), ("absenteeism", {"min_absences": 1}), ("late", {"min_late": 1}), ("corrections", {"date_from": "2026-01-01"}), ("students", {"student": st, "course": cid})):
    s, j = call("GET", f"/reports/{rt}/", T, {**params, "output": "json"}); rp = j["data"] if s == 200 else {}
    check(f"report preview '{rt}' {list(params)}", s == 200 and keys(rp, ["title", "period", "reference", "info", "summary", "notes", "tables"]) and all(keys(t, ["title", "columns", "rows", "note"]) for t in rp.get("tables", [])), "" if s == 200 else json.dumps(j)[:140])
s, ctype, data = call("GET", "/reports/courses/", T, {"course": cid, "output": "pdf", "detail": "true"}, raw=True); check("course PDF download", s == 200 and data.startswith(b"%PDF"), f"{len(data)} bytes")
s, j = call("GET", "/lecturers/", T, {"search": "lec", "page_size": 10}); check("lecturer search used by the session report form", s == 200 and keys(j["data"][0], ["id", "staff_id", "full_name"]))
s, ctype, data = call("GET", "/reports/sessions/", T, {"session": sid, "output": "xlsx"}, raw=True); check("session Excel download", s == 200 and data[:2] == b"PK")
# ---- cannot see other lecturers' or departments' data
s, j = call("GET", "/departments/", T, {"page_size": 200}); check("selects load (departments)", s == 200)
s, j = call("GET", "/semesters/", T, {"page_size": 200}); check("selects load (semesters)", s == 200 and "academic_year_label" in j["data"][0])
s, j = call("GET", "/programmes/", T, {"page_size": 200}); check("selects load (programmes)", s == 200)
s, j = call("GET", "/users/", T); check("lecturer cannot list users", s == 403)
s, j = call("GET", "/audit-logs/", T); check("lecturer cannot read the audit log", s == 403)
print("\nALL CONTRACT CHECKS PASSED" if not fails else f"\n{len(fails)} CHECK(S) FAILED: {fails}")
sys.exit(1 if fails else 0)
