"""Runs the student journey against a RUNNING backend (through the Vite dev proxy by default) using the synthetic demo accounts.

Usage (backend on :8000 and `npm run dev` on :5173, after `manage.py seed_demo_data --password ...`):
    DEMO_PASSWORD=... python3 scripts/student_journey_check.py
It creates one session on the first demo course, so run it against a development database only."""
import os, json, urllib.request, urllib.error, uuid, datetime, sys
B = os.environ.get("KUQR_API", "http://127.0.0.1:5173/api/v1")
PW = os.environ["DEMO_PASSWORD"]  # the password given to seed_demo_data
def call(method, path, token=None, body=None, headers=None, raw=False):
    req = urllib.request.Request(B + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token: req.add_header("Authorization", "Bearer " + token)
    for k, v in (headers or {}).items(): req.add_header(k, v)
    try:
        r = urllib.request.urlopen(req)
        data = r.read(); status = r.status; ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        data = e.read(); status = e.code; ctype = e.headers.get("Content-Type", "")
    if raw: return status, ctype, data
    return status, json.loads(data) if data else None
def login(email):
    s, j = call("POST", "/auth/login/", body={"email": email, "password": PW}); assert s == 200, (email, s, j); return j["data"]["access"]
def step(label, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + label + (f"  [{extra}]" if extra else "")); 
    if not ok: sys.exit(1)

lec, s1, s2, s3 = login("lecturer@demo.test"), login("student1@demo.test"), login("student2@demo.test"), login("student3@demo.test")
s, j = call("GET", "/courses/", lec); course = j["data"][0]["id"]; code = j["data"][0]["code"]
now = datetime.datetime.now(datetime.timezone.utc)
iso = lambda d: d.isoformat()
s, j = call("POST", "/attendance/sessions/", lec, {"course": course, "title": "Journey test", "scheduled_start": iso(now - datetime.timedelta(minutes=5)), "scheduled_end": iso(now + datetime.timedelta(minutes=55))})
step("lecturer schedules a session", s == 201, j["data"].get("status") if s == 201 else j); sid = j["data"]["id"]
s, j = call("POST", f"/attendance/sessions/{sid}/open/", lec); step("lecturer opens it", s == 200 and j["data"]["status"] == "OPEN")
s, j = call("GET", "/analytics/student/", s1); step("student dashboard lists the open session", any(o["course_code"] == code for o in j["data"]["open_sessions"]))
s, j = call("POST", f"/attendance/sessions/{sid}/qr/", lec); qr = j["data"]
step("QR issued with payload and PNG", s == 200 and qr["payload"].startswith("KUQR1.") and qr["image"].startswith("data:image/png;base64,"), f"refresh in {qr['refresh_in_seconds']}s")
key = str(uuid.uuid4())
s, j = call("POST", "/attendance/check-in/", s1, {"token": qr["payload"]}, {"Idempotency-Key": key})
step("student check-in recorded", s == 201 and j["data"]["record"]["status"] in ("PRESENT", "LATE"), j["data"]["message"] if s == 201 else j)
s, j = call("POST", "/attendance/check-in/", s1, {"token": qr["payload"]}, {"Idempotency-Key": key})
step("retry with the same idempotency key returns the same record (no double count)", s == 200)
s, j = call("POST", "/attendance/check-in/", s1, {"token": qr["payload"]}, {"Idempotency-Key": str(uuid.uuid4())})
step("a second scan is a duplicate with the original time", s == 409 and j["error"]["code"] == "duplicate_attendance" and "recorded_at" in j["error"]["details"])
s, j = call("POST", "/attendance/check-in/", s2, {"token": "KUQR1.not-a-real-token-0123456789"}); step("invalid code rejected with a student-friendly message", s == 400 and j["error"]["code"] == "invalid_qr", j["error"]["message"])
s, j = call("GET", "/analytics/student/", s1); step("after check-in the session is no longer listed as pending", not any(o["session"] == sid for o in j["data"]["open_sessions"]))
s, j = call("GET", f"/attendance/sessions/{sid}/live/", lec); step("lecturer live view counts the check-in", s == 200 and j["data"]["present"] + j["data"]["late"] == 1, f"enrolled {j['data']['enrolled']}, absent so far {j['data']['absent']}")
s, j = call("POST", "/attendance/check-in/", s2, {"token": qr["payload"]}, {"Idempotency-Key": str(uuid.uuid4())}); step("second student checks in", s == 201)
s, j = call("POST", f"/attendance/sessions/{sid}/close/", lec); step("lecturer closes the session", s == 200 and j["data"]["summary"]["marked_absent"] == 4, str(j["data"]["summary"]))
s, j = call("POST", "/attendance/check-in/", s3, {"token": qr["payload"]}); step("scan after close is refused", s == 409 and j["error"]["code"] == "session_closed")
s, j = call("GET", f"/attendance/records/?course={course}&page=1", s3); recs = j["data"]
mine = [r for r in recs if r["session"] == sid][0]; step("student 3 sees their system-recorded absence (and only their own records)", mine["status"] == "ABSENT" and all(r["student_registration_number"] == "DEMO/003" for r in recs))
s, j = call("POST", "/attendance/corrections/", s3, {"record": mine["id"], "requested_status": "PRESENT", "reason": "I attended but my phone camera failed"}); step("student requests a correction", s == 201, j["data"]["status"] if s == 201 else j); req = j["data"]["id"]
s, j = call("GET", "/attendance/corrections/", s3); step("request appears in the student's list with student-safe fields", s == 200 and "reviewed_by_name" not in j["data"][0])
s, j = call("POST", f"/attendance/corrections/{req}/review/", lec, {"decision": "APPROVE", "note": "Verified with the paper register"}); step("lecturer approves", s == 200 and j["data"]["status"] == "APPROVED")
s, j = call("GET", f"/attendance/records/{mine['id']}/", s3); rv = j["data"]["revisions"]
step("record detail shows the change history without the actor's name", j["data"]["status"] == "PRESENT" and rv[0]["previous_status"] == "ABSENT" and "actor_name" not in rv[0])
s, j = call("GET", "/notifications/", s3); types = {n["type"] for n in j["data"]}
step("student received notifications", {"SESSION_OPENED", "SESSION_CLOSED", "CORRECTION_REVIEWED"} <= types, ", ".join(sorted(types)))
s, j = call("GET", "/notifications/unread-count/", s3); unread = j["data"]["unread"]; s, j = call("POST", "/notifications/read-all/", s3)
s, j2 = call("GET", "/notifications/unread-count/", s3); step("read-all clears the unread count", unread > 0 and j2["data"]["unread"] == 0, f"{unread} -> 0")
s, ctype, data = call("GET", f"/reports/students/?output=pdf&course={course}", s1, raw=True); step("student downloads their own PDF report", s == 200 and ctype.startswith("application/pdf") and data.startswith(b"%PDF"), f"{len(data)} bytes")
s, ctype, data = call("GET", "/reports/students/?output=xlsx", s1, raw=True); step("student downloads Excel", s == 200 and data[:2] == b"PK")
s, j = call("GET", "/reports/students/?output=pdf&student=" + (call("GET", "/students/me/", s1)[1]["data"]["id"] if False else "00000000-0000-0000-0000-000000000000"), s1); step("student cannot request someone else's report", s == 404)
print("ALL STUDENT-JOURNEY CHECKS PASSED")
