# API.md — MyCityAI API Contract

> **This file is the agreement between the Citizen App, the Municipal Dashboard and the backends.**
> If code and this file disagree, this file wins. Change it only through a Pull Request approved by both owners (see [Rules.md](Rules.md#3-api-contract-rules)).

**Version:** 0.1.22 (draft) · **Last updated:** 2026-12-03

---

## Contents
1. [Conventions](#1-conventions)
2. [Shared enums](#2-shared-enums)
3. [Data models](#3-data-models)
4. [Auth](#4-auth)
5. [Citizen endpoints](#5-citizen-endpoints) — used by Citizen App
6. [Staff endpoints](#6-staff-endpoints) — used by Municipal Dashboard
7. [Announcements](#7-announcements)
8. [Public statistics](#8-public-statistics)
9. [Infrastructure insights](#9-infrastructure-insights)
10. [Real-time: WebSocket & push](#10-real-time-websocket--push)
11. [Bridge API (Police → Municipal)](#11-bridge-api-police--municipal)
12. [Police system API (internal)](#12-police-system-api-internal)
13. [Change log](#13-change-log)

---

## 1. Conventions

| Item | Rule |
|---|---|
| Municipal base URL (dev) | `http://localhost:8000/api/v1` (phone on same Wi-Fi: `http://<laptop-ip>:8000/api/v1`) |
| Police base URL (dev) | `http://localhost:9000/api/v1` |
| Format | JSON, UTF-8. File uploads use `multipart/form-data` |
| Field names | `snake_case` |
| IDs | integers (`id`). Human-readable complaint code in `code`, e.g. `"KMC-2026-04187"` |
| Timestamps | ISO 8601 with timezone, e.g. `"2026-10-02T09:12:00+05:30"` |
| Coordinates | `lat`, `lng` as decimal degrees (numbers) |
| Auth header | `Authorization: Bearer <access_token>` |
| Optional fields | Always present in responses; value `null` when empty (never omitted) |
| Unknown values | Clients must not crash on unknown enum values — show a generic label |

### Pagination
List endpoints accept `?page=1&page_size=20` (max 100) and return:
```json
{ "items": [ ... ], "page": 1, "page_size": 20, "total": 134 }
```

### Error format (all errors)
```json
{ "error": { "code": "COMPLAINT_NOT_FOUND", "message": "Complaint 4187 not found", "details": null } }
```

| HTTP | `code` examples | Meaning |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Bad input (`details` lists fields as `{ "field", "message" }`) |
| 400 | `OTP_INVALID`, `OTP_EXPIRED` | Wrong / expired OTP |
| 401 | `INVALID_CREDENTIALS` | Wrong staff username or password |
| 401 | `UNAUTHORIZED`, `TOKEN_EXPIRED` | Missing / invalid / expired token |
| 403 | `FORBIDDEN` | Logged in, but role not allowed |
| 404 | `*_NOT_FOUND` | Resource does not exist (or not visible to this user) |
| 409 | `INVALID_STATUS_TRANSITION` | e.g. closing an unresolved complaint |
| 400 | `PHOTO_NOT_LIVE` | Photo not taken with the camera on the spot (only when `REQUIRE_LIVE_PHOTOS=true`); `details` lists each problem |
| 413 | `FILE_TOO_LARGE` | Upload over limit (photos: 8 MB) |
| 429 | `RATE_LIMITED` | Too many requests (e.g. OTP) |
| 500 | `INTERNAL_ERROR` | Server bug |

---

## 2. Shared enums

The same lists live in machine-readable form in [`shared/constants.json`](../shared/constants.json). **Both apps must use these exact strings.**

### 2.1 `role`
| Value | Who | Uses |
|---|---|---|
| `citizen` | Public | Citizen App |
| `officer` | Department officer / field staff, e.g. junior engineer, sanitary inspector (has `department`) | Dashboard |
| `dept_head` | Head of department, e.g. city engineer, health officer (has `department`) | Dashboard |
| `ward_rep` | Corporator / nagarsevak (has `ward_id`) — elected, **watches and follows up only** | Dashboard |
| `mayor` | Mayor / nagaradhyaksha — elected, **watches and follows up only** | Dashboard |
| `admin` | Commissioner (corporation) / Chief Officer (municipal council): top of the administration | Dashboard |
| `auditor` | Local Fund Audit / internal auditor — **reads everything, changes nothing**; audit trail (§6.15) | Dashboard |

**Administration vs elected members.** Executive power over the staff lies with the commissioner / chief officer (Maharashtra Municipal Corporations Act 1949 s.67(3); Municipal Councils Act 1965 s.77). So only the administration (`officer` → `dept_head` → `admin`) acts on complaints: assign, change status, escalate, remind, decide appeals and reviews, block citizens, move wards, create work orders. `ward_rep` and `mayor` see their scope, add follow-up comments and post announcements, but never direct the staff (`403`).

### 2.2 `department`
`water` · `roads` · `waste` · `electricity` · `drainage` · `health` · `other`

### 2.3 `category` (what the issue is)
| Category | Default department | Default SLA |
|---|---|---|
| `pothole` | roads | 48 h |
| `road_damage` | roads | 72 h |
| `garbage` | waste | 24 h |
| `illegal_dumping` | waste | 48 h |
| `water_leakage` | water | 24 h |
| `no_water_supply` | water | 12 h |
| `pipeline_burst` | water | 6 h |
| `contaminated_water` | water | 12 h |
| `streetlight` | electricity | 72 h |
| `power_outage` | electricity | 12 h |
| `drainage_overflow` | drainage | 24 h |
| `waterlogging` | drainage | 12 h |
| `fallen_tree` | roads | 24 h |
| `stray_animals` | health | 72 h |
| `other` | other | 72 h |

### 2.4 `status` and allowed transitions
```
new ──► assigned ──► in_progress ──► resolved ──► closed
 │          │             │              │
 │          └─────────────┴──► rejected  └──► reopened ──► assigned / in_progress
 └──► merged   (duplicate merged into another complaint)

rejected ──► appealed ──► rejected (appeal upheld) / reopened (appeal accepted)
rejected ──► reopened (head of department / admin overturn after a random check or re-report)
```
| Status | Meaning | Who sets it |
|---|---|---|
| `new` | Submitted, AI classified, not yet assigned | System |
| `merged` | Duplicate; see `merged_into_id` | System |
| `assigned` | Officer / field staff assigned | Officer |
| `in_progress` | Work started | Officer |
| `resolved` | Fixed; after-photo uploaded and passed the AI check (or AI could not check) | Officer (needs proof) |
| `closed` | Citizen confirmed, or no response within 72 h of `resolved` | Citizen / System |
| `reopened` | Citizen says not fixed | Citizen |
| `rejected` | Invalid / not municipal responsibility (reason required) | Officer |
| `appealed` | Citizen challenged the rejection; the head of department / admin decides (§5.7, §6.13). SLA clock stopped | Citizen |

Invalid transitions return `409 INVALID_STATUS_TRANSITION`.

### 2.5 `priority_level` (derived from `priority_score` 0–100)
| Level | Score | Colour |
|---|---|---|
| `low` | 0–39 | green |
| `medium` | 40–69 | amber |
| `high` | 70–89 | red |
| `critical` | 90–100 | dark red |

### 2.6 `escalation_level`
`0` = officer · `1` = dept_head (head of department) · `2` = admin (commissioner / chief officer)

### 2.7 `announcement_priority`
`emergency` (push + pinned) · `important` (push) · `general` (feed only)

### 2.8 `language`
`en` · `mr` (Marathi) · `hi` (Hindi)

### 2.9 `source` (where a complaint came from)
`citizen_app` · `police_bridge` · `sensor` (Utilities agent) · `staff` (entered by staff)

---

## 3. Data models

### 3.1 `User`
```json
{
  "id": 42,
  "name": "Er. S. Kulkarni",
  "phone": "+919876543210",
  "role": "officer",
  "department": "water",
  "ward_id": null,
  "language": "en",
  "created_at": "2026-10-02T09:00:00+05:30"
}
```
`department` only for `officer` and `dept_head`; `ward_id` for `citizen` (home ward) and `ward_rep`.
Staff list only (§6.7), for officers: `"available": true` (`false` = on leave, skipped by auto-assignment) and `"open_complaints": 3` (assigned to them and not finished: `assigned`, `in_progress`, `reopened`), and `"on_leave_until": "2026-12-05"` (last day of the approved leave covering today, §6.18; `null` when working).

### 3.2 `Ward`
The 20 official KMC 2025 wards (prabhags). Each elects 4 corporators (ward 20: 5) = 81 seats.
```json
{
  "id": 12, "number": 12, "name": "Prabhag 12",
  "rep_user_id": 7,
  "seats": 4,
  "areas": ["Rajarampuri", "Laxmipuri"],
  "center": { "lat": 16.696706, "lng": 74.227543 },
  "reps": [ { "id": 7, "name": "Prabhag 12 Corporator 1" }, { "id": 31, "name": "Prabhag 12 Corporator 2" } ]
}
```
`areas`: localities in the ward (approximate, from OpenStreetMap — show them so people recognise their ward). `center`: a point well inside the ward (map label). `rep_user_id` = first of `reps` (kept for older clients).

### 3.3 `Location`
```json
{ "lat": 16.6968, "lng": 74.2433, "address": "Near Rajarampuri bus stop", "ward_id": 12 }
```
`address` may be `null`. `ward_id` is computed by the backend from the coordinates with the **official ward boundaries** (§4.4, about 20–40 m accurate); staff can correct it (§6.14).

### 3.4 `Complaint` (full — what the dashboard sees)
```json
{
  "id": 4187,
  "code": "KMC-2026-04187",
  "source": "citizen_app",
  "description": "Big pothole near bus stop, two-wheelers falling at night",
  "category": "pothole",
  "department": "roads",
  "location": { "lat": 16.6968, "lng": 74.2433, "address": "Near Rajarampuri bus stop", "ward_id": 12 },
  "photo_url": "/media/complaints/4187/photo.jpg",
  "photo_check": {
    "live": true, "source": "exif", "captured_at": "2026-09-28T09:11:40+05:30",
    "accuracy_m": null, "distance_m": null, "problems": []
  },
  "status": "in_progress",
  "priority_score": 82,
  "priority_level": "high",
  "ai": {
    "category_confidence": 0.94,
    "detected_objects": ["pothole"],
    "summary": "Large pothole at bus stop causing two-wheeler falls at night",
    "severity": 72,
    "sensitive_location": true,
    "model": "yolo",
    "detections": [ { "label": "pothole", "confidence": 0.91, "box": [0.33, 0.68, 0.59, 0.87] } ]
  },
  "duplicate_count": 3,
  "merged_into_id": null,
  "assigned_to": { "id": 42, "name": "Er. V. Patil" },
  "sla_hours": 48,
  "sla_due_at": "2026-09-30T09:12:00+05:30",
  "escalation_level": 0,
  "proof": null,
  "feedback": null,
  "reporter": { "id": 101, "name": "Ravi P.", "phone_masked": "+91******3210" },
  "created_at": "2026-09-28T09:12:00+05:30",
  "updated_at": "2026-09-29T11:40:00+05:30"
}
```

- `photo_url` is a path on the backend (prefix it with the server origin, e.g. `http://<host>:8000/media/...`). It is `null` for complaints without a photo (`police_bridge`, `sensor`, `staff` sources).
- `ai.model`: `"yolo"` when our local YOLO model detected objects in the photo, `"gemini"` when Google Gemini analysed it, `"keywords"` for the text-only fallback. Category priority: citizen's choice > YOLO > Gemini > keywords. `ai.summary` comes from Gemini only (else `null`).
- `photo_check`: result of the live-photo rules (§5.6). `source`: `exif` (GPS stored in the photo), `app` (GPS reported by the app) or `none`. `problems` is empty when `live` is true.
- `ai.detections`: objects found by YOLO — `label` (a category), `confidence`, `box` = `[x1, y1, x2, y2]` as fractions (0–1) of the photo's width/height, so apps can draw boxes at any size.
- `priority_score` = AI severity (0–100) + boosts: +5 per merged duplicate (max +20), +15 near a school/hospital/bus stop etc., up to +15 as the SLA deadline approaches, up to +10 × `ai.forecast_risk` (Utilities agent, §6.10). Capped at 100.

### 3.5 `CitizenComplaint` (what the Citizen App sees)
Same as `Complaint` **minus** `reporter`, `escalation_level`, `assigned_to.id` and all `ai` fields except `category_confidence` and `summary`. Citizens see their own complaints, plus any complaint their report was merged into (`merged_into_id`).

### 3.6 `TimelineEvent`
```json
{
  "id": 9001,
  "complaint_id": 4187,
  "type": "status_changed",
  "from_status": "assigned",
  "to_status": "in_progress",
  "note": "Team on site",
  "actor": { "id": 42, "name": "Er. V. Patil", "role": "officer" },
  "created_at": "2026-09-29T11:40:00+05:30"
}
```
`type`: `created` · `classified` · `merged` · `assigned` · `status_changed` · `escalated` · `proof_uploaded` · `proof_verified` · `feedback` · `reopened` · `comment` · `auto_reply` · `reminder`

`comment` and `reminder` are staff-only: the citizen timeline never contains them.

### 3.7 `Proof`
```json
{
  "after_photo_url": "/media/complaints/4187/after-1759200000.jpg",
  "note": "Pothole filled and levelled",
  "ai_verified": true,
  "ai_confidence": 0.91,
  "reason": "Pothole seen before is no longer visible",
  "method": "yolo",
  "uploaded_at": "2026-09-30T08:00:00+05:30"
}
```
`ai_verified`: `true` = AI confirmed the fix · `false` = AI says not fixed (latest failed attempt) · `null` = AI could not check (the citizen's confirmation is the check).
`method`: `identical` (same photo as the complaint) · `yolo` (our model: problem seen before, gone after) · `gemini` (before/after comparison) · `none`.
Complaints also carry `resolved_at` (time of the last resolution, `null` otherwise).
`review` (after §6.5a, else absent): `{ "decision": "accept", "by_id": 3, "by_name": "City Engineer", "note": null, "at": "…" }`.

### 3.8 `Feedback`
```json
{ "rating": 4, "comment": "Fixed quickly", "action": "confirm", "created_at": "2026-09-30T10:00:00+05:30" }
```
`action`: `confirm` (→ `closed`), `reopen` (→ `reopened`, `comment` required) or `auto_closed` (system closed it 72 h after resolution without an answer). `rating` 1–5 or `null`.

### 3.9 `Announcement`
```json
{
  "id": 310,
  "title": { "en": "Water Supply Delayed", "mr": "पाणीपुरवठा उशिरा", "hi": "जल आपूर्ति में देरी" },
  "message": { "en": "Supply delayed by 2 hours today (pipeline repair). New timing: 8–10 AM.", "mr": "...", "hi": "..." },
  "priority": "important",
  "department": "water",
  "ward_ids": [12],
  "city_wide": false,
  "author": { "id": 42, "name": "Er. S. Kulkarni", "role": "officer" },
  "source": "staff",
  "ai_drafted": true,
  "valid_from": "2026-10-02T06:00:00+05:30",
  "valid_until": "2026-10-02T12:00:00+05:30",
  "recurrence": null,
  "linked_categories": ["no_water_supply"],
  "created_at": "2026-10-02T05:30:00+05:30"
}
```
- `title` / `message` always contain `en`; `mr` / `hi` may be `null` until translated.
- `source`: `staff` · `police_bridge` · `system`.
- `status`: `published` or `draft` (AI draft waiting for approval — never shown to citizens).
- `recurrence`: `null` or `{ "rule": "daily" | "weekly", "days": ["mon","tue"], "time": "06:00" }` — a schedule to display (e.g. daily water timetable); it does not re-send notifications.
- `linked_categories`: while active, new complaints in these categories from these wards get an automatic reply.

---

## 4. Auth

### 4.1 Citizen login (phone OTP) — *Citizen App*
**`POST /auth/otp/request`**
```json
{ "phone": "+919876543210" }
```
→ `200 { "sent": true, "expires_in": 300 }` · In development the OTP is always `123456` and is also printed in the backend log.
Requesting again within 30 s → `429 RATE_LIMITED`.

**SMS delivery** (`SMS_PROVIDER` = `msg91` \| `twofactor`, with `SMS_API_KEY` and the DLT-approved `SMS_TEMPLATE`): the backend makes a random 6-digit code and the provider only delivers it; the fixed development code then no longer works. Without a provider the fixed development code is used — but with `APP_ENV=production` the request is refused instead.
Errors: `503 SMS_NOT_CONFIGURED` (production without an SMS provider), `502 SMS_FAILED` (the provider did not accept the message — nothing is stored, try again).

**`POST /auth/otp/verify`**
```json
{ "phone": "+919876543210", "otp": "123456" }
```
→ `200`
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": { "...User..." },
  "is_new_user": true
}
```

Errors: `400 OTP_INVALID` (wrong code), `400 OTP_EXPIRED`, `429 RATE_LIMITED` (after 5 wrong attempts — request a new OTP), `403 FORBIDDEN` (phone belongs to a staff account).
A new citizen has `name: null` and `ward_id: null` — the app should ask for name and ward and save them with `PATCH /auth/me`.

### 4.2 Staff login — *Dashboard*
**`POST /auth/login`**
```json
{ "username": "kulkarni.water", "password": "••••••" }
```
→ same response shape as 4.1 (without `is_new_user`). Wrong username/password → `401 INVALID_CREDENTIALS`. After 5 wrong passwords in a row (`LOGIN_MAX_FAILURES`) the account is locked for 15 minutes (`LOGIN_LOCK_MINUTES`): `423 ACCOUNT_LOCKED` with `details.retry_after_minutes`, even with the right password. Every attempt is in the audit trail (§6.15).

### 4.3 Common
| Method | Path | Body / Response |
|---|---|---|
| `POST` | `/auth/refresh` | `{ "refresh_token": "..." }` → new tokens |
| `GET` | `/auth/me` | → `User` |
| `PATCH` | `/auth/me` | `{ "name"?, "language"?, "ward_id"? }` → `User` (`ward_id` only for citizens; staff → `403`) |
| `POST` | `/auth/device-token` | `{ "token": "ExponentPushToken[...]", "platform": "android" }` → `204` (Citizen App, for push — see §10.2) |
| `DELETE` | `/auth/device-token` | same body → `204` (call on logout) |
| `DELETE` | `/auth/me` | Citizen closes the account (DPDP Act): name, phone and ward removed, account disabled, push tokens deleted → `204`. Complaints stay as municipal records without the person's details; the same number can sign up again as a new account. Staff → `403` |

JWT payload:
```json
{ "sub": "42", "role": "officer", "department": "water", "ward_id": null, "type": "access", "exp": 1759400000 }
```
`type` is `access` or `refresh`; a refresh token is rejected on normal endpoints.

### 4.4 Wards — *Citizen App + Dashboard*
**`GET /wards`** — no login required (used by the ward picker on first login)
```json
{ "items": [ { "id": 12, "number": 12, "name": "Rajarampuri", "rep_user_id": 7 } ] }
```
Sorted by `number`. `rep_user_id` is `null` when the ward has no representative.

**`GET /wards/boundaries`** — no login. GeoJSON `FeatureCollection`, one `Polygon` per ward (coordinates `[lng, lat]`), `properties: { number, name, seats, areas, center: [lat, lng] }`. Digitised from the State Election Commission's final ward map (2025) and aligned to satellite imagery. For maps in the app / dashboard.

**`GET /wards/locate?lat=16.6967&lng=74.2275`** — no login → `{ "ward": 12, "inside_city": true, "border_distance_m": 379.2 }`, or `{ "ward": null, "inside_city": false }` outside KMC limits. Lets the app show "You are in Prabhag 12" (or "outside KMC limits") before the citizen takes the photo.

---

### 4.5 City — *public*
**`GET /city`** — which municipal body this deployment serves (`CITY` in the backend `.env`: `kmc` | `kagal`). One deployment = one body.
```json
{ "key": "kagal", "name": "Kagal Nagar Parishad", "name_mr": "कागल नगरपरिषद", "town": "Kagal", "town_mr": "कागल",
  "code": "KGL", "kind": "council", "head_of_body": "Nagaradhyaksha", "member": "Nagarsevak",
  "wards_official": false, "has_road_map": true, "center": [16.5776, 74.316], "zoom": 14 }
```
`code` is the complaint number prefix (`KGL-2026-00001`). `wards_official: false` = approximate prabhag map drawn by the team (show a notice); `GET /wards/boundaries` serves the city's map.

## 5. Citizen endpoints
Backend file: `municipal/backend/app/routes/citizen.py` · Role: `citizen`

### 5.1 Pre-check a photo (optional, before submit)
**`POST /citizen/complaints/analyze`** — `multipart/form-data`: `photo` (file), `lat`, `lng`

Shows the AI category and duplicate warning before the citizen presses Submit.
```json
{
  "suggested_category": "pothole",
  "department": "roads",
  "confidence": 0.94,
  "priority_level": "high",
  "summary": "Large pothole at bus stop",
  "is_civic_issue": true,
  "detections": [ { "label": "pothole", "confidence": 0.91, "box": [0.33, 0.68, 0.59, 0.87] } ],
  "nearby_duplicates": [ { "id": 4180, "code": "KMC-2026-04180", "category": "pothole", "distance_m": 18, "status": "assigned" } ],
  "active_announcement": null
}
```
If an active announcement explains the issue (e.g. planned water shutdown), `active_announcement` contains that `Announcement` and the app should show it (from Phase 6).
`is_civic_issue: false` means the AI thinks the photo shows no municipal problem — the app can ask the citizen to retake it, but submitting is still allowed. `nearby_duplicates` lists open same-category complaints within 50 m (max 5). Nothing is saved by this call.

### 5.2 Submit complaint
**`POST /citizen/complaints`** — `multipart/form-data`

| Field | Type | Required |
|---|---|---|
| `photo` | image (jpg/png, ≤ 8 MB) | yes |
| `description` | string (≤ 1000 chars) | no |
| `lat`, `lng` | number | yes |
| `address` | string | no |
| `category` | `category` | no — AI decides if missing |
| `language` | `language` | no (default user's language) |
| `captured_at` | ISO 8601 datetime | **yes in production** — when the camera took the photo |
| `location_accuracy_m` | number | **yes in production** — GPS accuracy from the phone |
| `capture_source` | `camera` \| `gallery` | **yes in production** — always `camera` (see §5.6) |

→ `201` `CitizenComplaint`. If it duplicates an open complaint (same category, within 50 m, similar text when available): `status = "merged"`, `merged_into_id` set. The citizen can open the original with `GET /citizen/complaints/{merged_into_id}` and receives its push notifications.
A missing `category` is chosen by the AI (or the keyword fallback); a category the citizen picked is kept. Non-JPG/PNG photo → `400 VALIDATION_ERROR`; over 8 MB → `413 FILE_TOO_LARGE`.

**Outside the city:** a location outside KMC limits (more than 60 m beyond the city line) → `400 OUTSIDE_CITY_LIMITS` (also on `/analyze`). Gandhinagar, Shiroli, Uchgaon etc. belong to their gram panchayat / council.

**Anti-spam** (also on `/analyze`, checked before any AI runs):
- `429 DAILY_LIMIT_REACHED` — max `DAILY_COMPLAINT_LIMIT` (default **10**) complaints per citizen in 24 h; `details: { "limit": 10, "retry_after_minutes": 312 }`.
- `403 ACCOUNT_BLOCKED` — a head of department / admin blocked this citizen for repeated false complaints (§6.13). They can still log in and see their complaints.
- Citizens whose trust score is below 40 (§6.13) are not refused; their new complaints get −10 priority and `ai.reporter_trust` is set.

### 5.6 Live photo rules (deployment)
In production (`REQUIRE_LIVE_PHOTOS=true`) every complaint photo and every repair proof must be **taken with the camera on the spot, just now**. Otherwise → `400 PHOTO_NOT_LIVE` with the reasons in `details`. In development the same checks run and are stored in `photo_check`, but the photo is accepted (so testing with gallery photos works).

A photo passes when all of these hold:
1. `capture_source` is not `gallery`.
2. It was taken in the last **15 min** (EXIF time if the photo has it, else `captured_at`); not in the future (2 min clock tolerance).
3. It has a location: **EXIF GPS** in the photo, else `lat`/`lng` from the app with `location_accuracy_m` ≤ **30 m** (`MAX_GPS_ACCURACY_M`; near a ward line a vaguer fix can pick the wrong ward).
4. If the photo has EXIF GPS, it is within **100 m** of the reported `lat`/`lng`.
5. Repair proof only: the photo is within **100 m of the complaint location**.

**Citizen App (Expo) — how to comply:**
- Use **`ImagePicker.launchCameraAsync({ exif: true, quality: 0.8 })`** only. Do **not** offer `launchImageLibraryAsync` (no gallery button).
- Right after the shot, get the position with **`Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High })`** and send `lat`, `lng`, `location_accuracy_m = coords.accuracy`, `captured_at = new Date().toISOString()`, `capture_source = "camera"`.
- Call `POST /citizen/complaints/analyze` with the same fields first: its `photo_check` tells the user what to fix (e.g. "wait for a better GPS fix") before submitting.

Privacy: the backend reads the EXIF and then stores/serves the photo **without** EXIF (no exact GPS, phone model or serial in public files).

Limitation: a modified app could fake these fields; tamper-proofing needs device attestation (e.g. Google Play Integrity) — out of scope for the prototype.

### 5.3 My complaints
| Method | Path | Response |
|---|---|---|
| `GET` | `/citizen/complaints?status=&page=` | paginated `CitizenComplaint` |
| `GET` | `/citizen/complaints/{id}` | `CitizenComplaint` |
| `GET` | `/citizen/complaints/{id}/timeline` | `{ "items": [TimelineEvent] }` — staff `comment` events are internal and not included |

### 5.4 Feedback (confirm or reopen)
**`POST /citizen/complaints/{id}/feedback`** — only when status is `resolved`
```json
{ "action": "reopen", "rating": 2, "comment": "Pothole is back after rain" }
```
→ `200` `CitizenComplaint`. Errors: `409` if not `resolved`, `400` if `reopen` without `comment`, `403` if the user is only following a merged complaint (only the original reporter answers). Without an answer the complaint closes automatically 72 h after resolution.

### 5.7 Appeal a rejection
**`POST /citizen/complaints/{id}/appeal`** — reporter only, status `rejected`, once per complaint, within **7 days** (`APPEAL_DAYS`) of the rejection
```json
{ "reason": "The pole has a KMC number plate, it is a corporation light" }
```
`reason`: 5–500 chars. → `200` `CitizenComplaint` with `status: "appealed"`. The **head of the department** (else the admin) decides — never the officer who rejected it. **Second appeal (RTS Act 2015 s.9):** if the head upholds the rejection, the citizen can appeal once more (same endpoint, again within `APPEAL_DAYS` of that decision — `appeal_until` is set again); only the `admin` (Chief Officer / Commissioner) decides it (`dept_head` → `403`). After that, `409 ALREADY_APPEALED`. `appeal.level`: `1` | `2`; staff `review.level` the same. The citizen gets the usual status push when it is decided: `reopened` (appeal accepted, new SLA) or back to `rejected` (appeal upheld, with the reason in the timeline).
Errors: `409 INVALID_STATUS_TRANSITION` (not rejected), `409 ALREADY_APPEALED`, `409 APPEAL_WINDOW_CLOSED`, `404` (not your complaint).

New optional `CitizenComplaint` fields:
```json
{
  "appeal_until": "2026-10-23T01:00:03+05:30",
  "appeal": { "reason": "The pole has a KMC number plate…", "status": "pending", "note": null }
}
```
`appeal_until`: set while an appeal is still possible (status `rejected`, not appealed, window open) — show an **Appeal** button until then; otherwise `null`. `appeal`: `null` until appealed; `status` `pending` · `accepted` · `rejected`, `note` = the head of department's / admin's reason. Timeline event types `appealed` and `review_decided` are visible to the citizen.

### 5.5 Home screen summary
**`GET /citizen/home`**
```json
{
  "open_complaints": 2,
  "recent_complaints": [ "...CitizenComplaint (max 3)..." ],
  "announcements": [ "...Announcement (max 5, active, my ward)..." ],
  "ward": { "id": 12, "number": 12, "name": "Rajarampuri" }
}
```

---

## 6. Staff endpoints
Backend files: `routes/complaints_staff.py`, `routes/ward.py`, `routes/mayor.py` · Roles: `officer`, `dept_head`, `ward_rep`, `mayor`, `admin`

### 6.1 Visibility (applied automatically by the backend)
| Role | Sees |
|---|---|
| `officer` | complaints where `department` = own department |
| `dept_head` | complaints where `department` = own department |
| `ward_rep` | complaints where `location.ward_id` = own ward |
| `mayor`, `admin` | all complaints |

### 6.2 Complaint queue
**`GET /staff/complaints`**

Query params (all optional): `status`, `category`, `department`, `ward_id`, `priority_level`, `escalation_level`, `escalated` (`true` = escalation inbox: open and level ≥ 1), `reminded` (`true` = open and reminded by a head of department / admin, not acted on yet), `sla` (`overdue` \| `due_soon`), `q` (text search), `sort` (`priority` default \| `created_at` \| `sla_due_at`), `open` (`true` = hide finished complaints: `closed`, `rejected`, `merged`; ignored when `status` is given), `assigned` (`me` = assigned to the caller \| `unassigned`), `page`, `page_size`

→ paginated `Complaint`. Without a `status` filter, `merged` reports are left out (they are listed under their original via §6.3 duplicates); use `status=merged` to see them.

### 6.3 Complaint detail
| Method | Path | Response |
|---|---|---|
| `GET` | `/staff/complaints/{id}` | `Complaint` |
| `GET` | `/staff/complaints/{id}/timeline` | `{ "items": [TimelineEvent] }` |
| `GET` | `/staff/complaints/{id}/duplicates` | `{ "items": [Complaint] }` reports merged into this one (oldest first) |

### 6.4 Update complaint
**`PATCH /staff/complaints/{id}`**
```json
{ "status": "in_progress", "assigned_to_id": 42, "note": "Team on site", "category": null, "department": null }
```
All fields optional. Roles: `officer`, `dept_head` (own department), `admin`; `ward_rep`, `mayor` → `403`.

Rules:
- **Who assigns** (work is allotted from above):
  - `officer` may only **take** an unassigned complaint (`assigned_to_id` = own id) or **return** their own complaint while it is `assigned` (`assigned_to_id: null`, `note` = reason required → back to `new`). Anything else → `403 FORBIDDEN`.
  - `officer` changes `status` only on complaints assigned to them (`403` otherwise); `rejected` stays allowed on unassigned complaints of their department.
  - `dept_head` (own department) and `admin` assign and **reassign**; reassigning a complaint that already has an officer, or unassigning it, requires `note` (reason, `400` otherwise).
- Only `new`, `assigned`, `in_progress` and `reopened` complaints can be assigned; anything else (resolved, closed, rejected, appealed, merged) → `409 INVALID_STATUS_TRANSITION`.
- Setting `assigned_to_id` on a `new`/`reopened` complaint also moves it to `assigned`. The assignee must be an active officer of the complaint's department (else `400`).
- **Auto-assignment** (scheduler, daily at `AUTO_ASSIGN_AT`, default 09:00 IST): every `new`, unassigned complaint created at least 60 min earlier goes to the department's **available** officer (not marked `available: false`, not on approved leave today, §6.18) who **received the fewest complaints in the last 30 days**, finished or not (ties: lowest id) — an equal share for everyone; an officer with a long pending list is not skipped, the head of department reassigns their work. Timeline: `assigned` event without actor, note "Auto-assigned: no officer took it". The officer and the head get a staff notification (§6.12, type `assignment`); the citizen gets the `assigned` push (§10.2). If the run fails it is retried at the next scheduler tick the same day.
- `status` must follow §2.4 transitions, else `409 INVALID_STATUS_TRANSITION`.
- `resolved` is only reachable through the proof upload (§6.5); `closed`, `reopened` and `merged` are set by the citizen / system, never by staff → `409`.
- `rejected` requires `note` (`400` otherwise). A `note` without a status change is stored as a comment.
- Changing `category`/`department` re-routes the complaint (only while `new`/`assigned`/`reopened`, else `409`). Moving to another department clears the assignee and returns an `assigned` complaint to `new`.
→ `Complaint`

### 6.5 Upload resolution proof
**`POST /staff/complaints/{id}/proof`** — `multipart/form-data`: `after_photo` (file), `note`, and the live-photo fields `lat`, `lng`, `captured_at`, `location_accuracy_m`, `capture_source` (§5.6 — the photo must be taken **within 100 m of the complaint**). A geotag at the complaint location also counts as "same place" for the AI check.

Only while the complaint is `in_progress` (else `409`), and **only by the officer it is assigned to** (`403 FORBIDDEN` for anyone else, including the head of department and admin — they verify, §6.5a). The AI checks the after-photo (see §3.7 `method`):
- `ai_verified: true` or `null` (could not check) → status becomes `resolved`, the reporter (and followers) get a `feedback_request` push.
- `ai_verified: false` → stays `in_progress`; the reason is added to the timeline. Upload a better photo to try again.
```json
{ "complaint": { "...Complaint..." }, "verification": { "ai_verified": false, "ai_confidence": 0.88, "reason": "Pothole still visible (88%)", "method": "yolo", "photo_check": { "live": true, "source": "app", "distance_m": 12.4, "problems": [] } } }
```
`proof.photo_check` on the complaint keeps the same result.

### 6.5a Verify resolution proof (head of department / admin)
**`POST /staff/complaints/{id}/proof-review`** `{ "decision": "accept" | "send_back", "note": "…" }` — roles `dept_head` (own department), `admin`; only while `resolved` with a proof (else `409 INVALID_STATUS_TRANSITION`).
- `accept` → `proof.review` is stored; timeline `comment` "Proof accepted by …".
- `send_back` → `note` required (`400`); status `resolved → in_progress` (timeline `status_changed` with the reason), `resolved_at` cleared, the assigned officer gets a staff notification (type `rework`). The officer uploads a new proof.
→ `Complaint`

### 6.6 Comment / escalate
| Method | Path | Body |
|---|---|---|
| `POST` | `/staff/complaints/{id}/comments` | `{ "note": "Material ordered" }` |
| `POST` | `/staff/complaints/{id}/escalate` | `{ "reason": "Needs extra budget" }` — always one level **above the person escalating**: officer → head of department (1), head of department → admin (2), even if the complaint is still at level 0. Roles: `officer`, `dept_head`. → `Complaint` |
| `POST` | `/staff/complaints/{id}/remind` | `{ "note": "optional" }` — head of department / admin nudges the officers (live alert on officer dashboards, `reminder` timeline event). Max one per hour → else `429 REMINDED_RECENTLY`. → `Complaint` |

Escalate errors: `409 ALREADY_ESCALATED` (already above your level), `409 ALREADY_AT_TOP` (already with the admin), `409 INVALID_STATUS_TRANSITION` (not open), `403` for admin (the top) and for ward reps / mayor (not in the chain).

Automatic escalation (scheduler, every 5 min): when `sla_due_at` passes and the complaint is still open (not `resolved` / `closed` / `rejected` / `merged`), the Escalation Agent raises `escalation_level` by 1 (max 2), adds an `escalated` timeline event and gives the new level `escalation_extra_hours` (24 h) as the new `sla_due_at`. The first missed deadline is remembered and counted as an SLA breach.

### 6.7 Staff list (for assignment)
**`GET /staff/users?department=water&role=officer`** → `{ "items": [User] }` (officers include `available` and `open_complaints`, §3.1)

**`PATCH /staff/users/{id}`** `{ "available": false }` — mark an officer on leave / back. Roles: `dept_head` (officers of own department), `admin`. → `User`

### 6.8 Dashboard summaries
**`GET /staff/summary`** — KPI cards for the logged-in role
```json
{
  "open": 38,
  "due_soon": 7,
  "overdue": 3,
  "resolved_this_week": 64,
  "avg_resolution_hours": 21.4,
  "resolution_rate": 0.86,
  "escalated_to_me": 5,
  "satisfaction_avg": 4.1,
  "duplicates_merged": 1127
}
```
Scope as §6.1 (officer / dept_head: department, ward rep: ward, mayor/admin: city); optional `?ward_id=`. `escalated_to_me` is `null` for officers, ward reps and the mayor (dept_head: open with level ≥ 1 in the department, admin: open with level 2). `avg_resolution_hours` / `satisfaction_avg` are `null` when there is no data. `resolution_rate` = resolved or closed ÷ all (merged and rejected not counted).

**`GET /staff/summary/departments?ward_id=`** — sorted best resolution rate first (ranking)
```json
{ "items": [ { "department": "water", "total": 64, "open": 6, "overdue": 1, "resolved": 58, "resolution_rate": 0.91, "avg_resolution_hours": 19.0, "sla_breaches": 8 } ] }
```

**`GET /staff/summary/wards`** — mayor / admin only (heatmap); every ward, by number
```json
{ "items": [ { "ward_id": 7, "number": 7, "name": "Mahadwar Road", "lat": 16.6955, "lng": 74.2375, "total": 1256, "pending": 41, "overdue": 6, "escalated": 3, "resolved": 1215, "resolution_rate": 0.68 } ] }
```

**`GET /staff/summary/categories?ward_id=`**
```json
{ "items": [ { "category": "garbage", "count": 52 } ] }
```

### 6.9 AI suggestions panel
Backend file: `routes/utilities.py` · Scope as §6.1 (officer / dept_head: department, ward rep: ward, mayor/admin: all).

**`GET /staff/ai-suggestions?status=open`** (`open` default · `dismissed` · `actioned` · `all`; newest first, max 50)
```json
{
  "items": [
    {
      "id": 78,
      "type": "anomaly",
      "title": "Possible leak / illegal connection in Ward 12 (Rajarampuri)",
      "body": "Flow 38% above normal in 5 of the last 6 hours (sensor W12-FLOW). Extra flow when demand is low usually means a leak or an illegal connection.",
      "department": "water",
      "ward_id": 12,
      "ref": { "sensor_id": 23, "ward_id": 12, "direction": "up", "deviation": 0.38, "since": "2026-10-05T10:00:00+00:00" },
      "status": "open",
      "created_at": "2026-10-05T15:02:11+00:00",
      "updated_at": "2026-10-05T16:02:09+00:00"
    }
  ]
}
```
`type`: `anomaly` (implemented, Phase 8) · planned: `announcement_draft` · `auto_replies` · `hotspot` · `escalation_risk`
Anomaly titles: water flow up → "Possible leak / illegal connection", water flow down → "Water supply drop", power load up → "Overload risk", power load down → "Possible power outage". While the problem continues, the same suggestion is updated (not duplicated).

**`POST /staff/ai-suggestions/{id}/dismiss`** → `204` (any staff in scope)
**`POST /staff/ai-suggestions/{id}/work-order`** → `201` `Complaint` with `source: "sensor"`, no reporter, at the sensor location (leak → `water_leakage`, supply drop → `no_water_supply`, power → `power_outage`), `ai.forecast_risk: 1`. The suggestion becomes `actioned` and `ref.complaint_id` is set. Officer / dept_head / admin only (ward rep, mayor `403`); `409 SUGGESTION_CLOSED` if already handled.

### 6.10 Utilities: sensors and forecast
One water flow (`W<ward>-FLOW`, m3/h, department `water`) and one power load (`P<ward>-LOAD`, kW, `electricity`) sensor per ward — simulated in the prototype (`python -m app.simulate_sensors`).

**`GET /staff/utilities/sensors?kind=&ward_id=`** (scope as §6.1)
```json
{ "items": [ { "id": 23, "code": "W12-FLOW", "name": "Water flow · Ward 12 Rajarampuri", "kind": "water_flow", "unit": "m3/h", "department": "water", "ward_id": 12, "lat": 16.697, "lng": 74.253, "capacity": 312.4, "last_value": 141.2, "last_ts": "2026-10-05T16:00:00+00:00", "status": "anomaly", "forecast_peak": 233.0, "capacity_risk": 0.0 } ] }
```
`status`: `normal` · `anomaly` (open anomaly suggestion) · `no_data`. `capacity_risk` (0–1): 0 below 85 % of capacity, 1 at capacity.

**`GET /staff/utilities/sensors/{id}?hours=168`** (24 – 504)
```json
{
  "sensor": { "...Sensor..." },
  "readings": [ { "ts": "2026-10-05T16:00:00+00:00", "value": 141.2, "expected": 102.5 } ],
  "forecast": { "method": "lstm", "points": [ { "ts": "2026-10-05T17:00:00+00:00", "value": 118.0 } ] }
}
```
`expected` = normal value for that hour (average of the same hour in previous weeks). `forecast.method`: `lstm` (trained model, ml/forecasting) or `seasonal` (fallback). 24 hourly points.

**Forecast risk → priority:** for new water / electricity complaints, `ai.forecast_risk` = 1 while an anomaly is open for that ward and department, otherwise the ward sensor's `capacity_risk`. Adds up to +10 to `priority_score` (§3.4).

### 6.12 Staff notifications (dashboard bell)
Saved per staff member, so reminders and escalations are not lost when the person was offline. Created for:
- **reminder** → active officers of the complaint's department (the sender is not notified)
- **escalation to head of department (1)** → the department's head(s) + officers
- **escalation to admin (2)** → admin, the department's head(s) and officers
- ward reps and the mayor are not notified (not in the chain); they see escalations on their dashboard

| Method | Path | Result |
|---|---|---|
| `GET` | `/staff/notifications?unread=false` | `{ "items": [StaffNotification], "unread": 3 }` — newest first, max 50 |
| `POST` | `/staff/notifications/{id}/read` | `204` (only your own) |
| `POST` | `/staff/notifications/read-all` | `204` |

```json
{ "id": 12, "type": "reminder", "complaint_id": 871, "title": "Reminder: Streetlight KMC-2026-00871", "body": "Ward 16 Representative: please fix tonight", "read_at": null, "created_at": "2026-10-16T00:31:16+05:30" }
```
`type`: `reminder` · `escalation` · `appeal` · `review` · `assignment` · `rework` · `leave` (`complaint_id` is `null` for `leave`). Opening a complaint (`GET /staff/complaints/{id}`) marks its notifications read. Dashboards refresh the bell on WS `complaint.reminder` / `complaint.escalated`.

**Complaint field `last_reminded_at`** (staff view, §3.4): set by `/remind`, cleared when the department acts — status or assignment change (`PATCH`), proof upload, or a comment by an officer / dept_head / admin (not by a ward rep or the mayor). Dashboards show a "Reminded" badge while it is set.

### 6.13 Fairness: rejection reviews, officer accountability, citizen trust
Officers cannot quietly bury complaints, and citizens cannot flood the system.

**A rejection gets a second look** (`review_pending: true`, head of department's bell — admin if the department has no head — + "Appeals & reviews" list) when:
- `appeal` — the citizen appealed (§5.7)
- `audit` — chosen at random (`REJECTION_AUDIT_RATE`, default 10 % of rejections)
- `re_reported` — someone reports the same category within 50 m in the next 30 days (`REREPORT_DAYS`)

While `appealed`, the department cannot change the status (`409 APPEAL_PENDING`).

**`POST /staff/complaints/{id}/review`** — dept_head (own department), admin
```json
{ "decision": "overturned", "note": "Pole has KMC plate no. 12-114" }
```
`decision`: `upheld` (rejection stays; an appeal goes back to `rejected`) · `overturned` (→ `reopened`, full new SLA). `note` 3–500 chars. → `200` `Complaint`. Notifies the officer who rejected it + the department (bell type `review`). Errors: `409 NO_PENDING_REVIEW`, `403`.

**`GET /staff/complaints?review=pending`** — complaints waiting for a review decision.

New staff `Complaint` fields (§3.4): `rejected_by` `{id, name}` · `review` `{reason, appeal_reason, related_code, requested_at, decision, decided_at, note}` · `review_pending` · `reporter.blocked` · `reporter_trust` (only on `GET /staff/complaints/{id}`).

**Reporter trust** `{ "score": 70, "level": "good", "confirmed_false": 0, "resolved": 0 }` — starts at 70, +3 per resolved complaint, −20 per **confirmed** false complaint (rejection upheld after appeal/review, or not appealed within 7 days) in the last 90 days; 0–100. `level`: `good` ≥ 70 · `watch` ≥ 40 · `low`. Rejections still open to appeal, under review or overturned do not count, so an unfair officer cannot lower a citizen's score.

**`POST /staff/citizens/{user_id}/block`** `{ "reason": "Repeated fake photos" }` / **`POST /staff/citizens/{user_id}/unblock`** — dept_head (citizens who reported to their department), admin → `User` with `blocked_at`, `blocked_reason`. Blocked citizens get `403 ACCOUNT_BLOCKED` on submit.

**`GET /staff/summary/officers?ward_id=`** — officer accountability (scope as §6.8)
```json
{ "items": [ { "officer_id": 6, "name": "A. Shinde", "department": "electricity", "resolved": 0, "rejected": 1, "appealed": 1, "overturned": 1, "pending_reviews": 0, "rejection_rate": 1.0, "overturn_rate": 1.0 } ] }
```
Sorted by `overturned`, then `rejection_rate`. Bell types (§6.12) add `appeal` and `review`.

### 6.14 Wards: boundaries, shared ward rep inbox
Complaints get their ward from the official boundaries (§4.4). Every ward has 4 ward reps (ward 20: 5); **all of them see the ward's complaints** (one shared view). They follow up with comments; the last rep who followed up is shown and counted. Acting on the complaint is the administration's job (§2.1).

New staff `Complaint` fields (§3.4):
```json
{
  "ward_check": { "border_distance_m": 8.2, "near_border": true, "moved": false },
  "rep_handled_by": { "id": 33, "name": "Prabhag 12 Corporator 3" },
  "rep_handled_at": "2026-10-16T01:41:00+05:30"
}
```
`ward_check.near_border`: the point is closer than 30 m (or the GPS accuracy) to a ward line, or just outside the city line — the dashboard asks staff to check the ward. `rep_handled_by`: set when a ward rep adds a follow-up comment.

| Method | Path | Role | Purpose |
|---|---|---|---|
| `GET` | `/staff/complaints?handled=false` | staff | Complaints no ward rep has acted on yet (`true` = acted on) |
| `POST` | `/staff/complaints/{id}/ward` | officer, dept_head, admin | Move to the correct ward: `{ "ward_id": 6, "note": "Shop is across the road" }` → `Complaint`. Timeline event `ward_changed` ("Prabhag 12 → Prabhag 6: …"), `ward_check.moved = true`, `rep_handled_by` cleared for the new ward. `409 SAME_WARD` |
| `GET` | `/staff/summary/reps?ward_id=` | ward_rep (own ward only), mayor, admin | Ward rep follow-ups (below; `reminders`, `escalated_to_mayor`, `reviews_decided` stay 0 since 0.1.14) |

```json
{ "items": [ { "user_id": 33, "name": "Prabhag 12 Corporator 3", "ward_id": 12, "actions": 4, "reminders": 1, "escalated_to_mayor": 0, "reviews_decided": 1, "escalations_answered": 2, "avg_response_hours": 3.5 } ] }
```
An escalation to the ward (by an officer or the scheduler) is *answered* by the first rep of that ward who acts on the complaint afterwards; `avg_response_hours` is the average time to that first action.

Accounts (dev seed): `wardrep.<n>` = seat 1, `wardrep.<n>.<seat>` = seats 2–4 (ward 20: up to 5); names are placeholders ("Prabhag 12 Corporator 3"), not the real corporators.

### 6.11 Sensor readings (machine to machine)
**`POST /sensors/readings`** — header `X-Sensor-Key: <SENSOR_API_KEY>` (no user login; `401 INVALID_SENSOR_KEY`)
```json
{ "readings": [ { "sensor": "W12-FLOW", "ts": "2026-10-05T16:00:00+05:30", "value": 141.2 } ] }
```
Hourly values (`ts` = start of the hour, rounded down; sending the same hour again overwrites it). Max 5000 per request. Unknown code → `400 UNKNOWN_SENSOR`.
→ `{ "stored": 1, "suggestions": [78] }` — the Utilities agent checks every sensor that got data (Isolation Forest on the deviation from normal over the last 6 hours) and returns the suggestions it created or updated. Dashboards get WS `suggestion.created`.

### 6.16 Same-road complaints — suggestions, the officer decides
Each complaint gets the **road** it is on from the city's offline road map (OpenStreetMap, `app/data/<city>_roads.geojson`): nearest road within 35 m; touching ways with the same name (or both unnamed, same class) are one road. Staff `Complaint` adds `road: { "key": "osm:407439512", "name": "Bazar Line Road" } | null` (`name` null for unnamed lanes; `road` null without a road map or off the roads).

| Method | Path | Roles | Body / Response |
|---|---|---|---|
| `GET` | `/staff/road-suggestions` | officer, dept_head (own department), admin | `{ "items": [ { "road_key", "road_name", "category", "department", "span_m": 258, "complaints": [Complaint, …] } ] }` — open complaints (`new`/`assigned`/`in_progress`/`reopened`), same category, same road, chained within 500 m; ≥ 2 per group; biggest first. Without a road map: same category within 250 m (`road_key: null`). **Nothing is merged automatically.** |
| `POST` | `/staff/complaints/{id}/merge` | officer, dept_head, admin | `{ "complaint_ids": [2, 3], "note": "Same stretch, one patching job" }` (1–50 ids, note 3–500) → main `Complaint`. Each listed complaint becomes `merged` into `{id}` (timeline event `merged` with the note, citizen push `merged`); the main's `duplicate_count` rises and its citizens all follow it (§10.2). Errors: `400` (other department, itself, empty), `409 INVALID_STATUS_TRANSITION` (not open), `403` ward rep / mayor / auditor |

### 6.17 RTS register (Right to Public Services)
| Method | Path | Roles |
|---|---|---|
| `GET` | `/staff/reports/rts-register?month=2026-11` | officer, dept_head (own department), admin, auditor |
| `GET` | `/staff/reports/rts-register.csv?month=2026-11` | same; CSV (UTF-8 BOM), register rows then the department summary |

Every complaint **received** in the month (Indian calendar), merged reports excluded (they count under their main complaint):
```json
{ "month": "2026-11", "generated_at": "…",
  "summary": [ { "department": "roads", "received": 12, "disposed_in_time": 7, "disposed_late": 2, "pending_in_time": 2,
                 "pending_late": 1, "rejected": 1, "first_appeals": 1, "second_appeals": 0, "appeals_accepted": 0, "in_time_rate": 0.778 } ],
  "items": [ { "code": "KGL-2026-00001", "received_at": "…", "category": "pothole", "department": "roads", "ward": 7,
               "designated_officer": "Er. V. Patil", "time_limit_hours": 48, "due_at": "…", "outcome": "pending",
               "disposed_at": null, "within_time_limit": true, "hours_taken": 20.5, "delay_hours": 0,
               "escalation_level": 0, "reports": 3, "appeal_level": 0, "appeal_decision": null } ] }
```
`due_at` = received + the notified limit (`sla_hours`), before any escalation extension. Disposed = resolved/closed (`resolved_at`) or rejected (`rejected_at`); pending rows are judged against now. `400` for a bad month.

### 6.18 Officer leave (head of department approves)
The officer asks for leave; the head of their department approves or rejects it. While an approved leave covers today (IST), the daily auto-assignment (§6.4) gives the officer no complaints. Heads can still assign by hand, and `PATCH /staff/users/{id}` (§6.7) still marks someone unavailable without a request.

| Method | Path | Roles | Result |
|---|---|---|---|
| `POST` | `/staff/leave` `{ "start_date": "2026-12-10", "end_date": "2026-12-12", "reason": "Family function" }` | officer | `201` `LeaveRequest` (`pending`) |
| `GET` | `/staff/leave?status=pending` | officer (own), dept_head (own department), admin (all) | `{ "items": [LeaveRequest] }`, latest start first, max 100 |
| `POST` | `/staff/leave/{id}/decide` `{ "decision": "approve" \| "reject", "note": "…" }` | dept_head (own department), admin | `LeaveRequest`; `note` required to reject |
| `POST` | `/staff/leave/{id}/cancel` | the officer who asked | `LeaveRequest` (`cancelled`) |

```json
{ "id": 4, "officer": { "id": 31, "name": "Roads Officer 2" }, "department": "roads", "start_date": "2026-12-10", "end_date": "2026-12-12",
  "days": 3, "reason": "Family function", "status": "approved", "decided_by": { "id": 12, "name": "Head, Roads" },
  "decided_at": "…", "decision_note": null, "created_at": "…" }
```
`status`: `pending` · `approved` · `rejected` · `cancelled`. Dates are inclusive, IST.
- **Request:** start today or later, at most 180 days ahead, at most 60 days long; `400 BAD_DATES` otherwise. `409 LEAVE_OVERLAP` if it overlaps the officer's pending or approved leave.
- **Decide:** pending only (`409 LEAVE_NOT_PENDING`); `403` for a head of another department; `400 NOTE_REQUIRED` to reject without a note.
- **Cancel:** pending or approved leave that has not ended (`409 LEAVE_NOT_CANCELLABLE`).
- **Notifications** (§6.12, type `leave`): a request → the department's head(s) (the admin when the department has none); a decision → the officer; cancelling approved leave → the head(s).

### 6.15 Audit trail (audit, RTS accountability, CERT-In logs)
Backend files: `routes/audit.py`, `services/audit.py`, `core/audit_middleware.py` · Roles: `admin`, `auditor`.

Written automatically, never by clients. One row per: staff sign-in (`login.success`, `login.failed`, `login.locked`), every `POST`/`PATCH`/`PUT`/`DELETE` (e.g. `complaint.update`, `complaint.escalate`, `complaint.review`, `citizen.block`, `announcement.publish`, `complaint.create` by a citizen), every view of a complaint by staff (`complaint.view`), every audit-log read or export, and every refused staff request (`….denied`, `access.denied`). Stored: time (UTC), actor id / role / username (citizens: masked phone), action, route, record type + id, HTTP status, IP, browser. **Never stored:** request bodies, passwords, OTPs, tokens, photos, descriptions.

Tamper evidence: `hash = sha256(prev_hash + row)`; the first row's `prev_hash` is 64 zeros. In PostgreSQL a trigger refuses `UPDATE`, `DELETE` and `TRUNCATE` on the table. Rows are never deleted by the app (CERT-In needs ≥ 180 days; keep them as long as the municipal records).

| Method | Path | Response |
|---|---|---|
| `GET` | `/audit/log?actor=&action=&entity_id=&since=&until=&page=&page_size=` | `Page<AuditEntry>`, newest first. `actor` / `action` match part of the text; `since` / `until` are Indian calendar dates `YYYY-MM-DD` (`until` inclusive); `page_size` ≤ 200 |
| `GET` | `/audit/log.csv` (same filters) | CSV, oldest first, UTF-8 with BOM, all columns including `prev_hash` and `hash` (max 100 000 rows) |
| `GET` | `/audit/verify` | `{ "ok": true, "checked": 1840, "first_bad_id": null, "last_hash": "9f2c…" }` — `ok: false` + `first_bad_id` when a row was changed or removed |

```json
{ "id": 812, "at": "2026-11-19T08:41:02.118Z", "actor_id": 6, "actor_role": "officer", "actor_name": "officer.roads",
  "action": "complaint.update", "method": "PATCH", "route": "/api/v1/staff/complaints/{complaint_id}",
  "entity_type": "complaint", "entity_id": "1302", "status_code": 200, "ip": "106.210.4.17",
  "user_agent": "Mozilla/5.0 …", "details": null, "prev_hash": "4be1…", "hash": "9f2c…" }
```

---

## 7. Announcements
Backend file: `routes/announcements.py`

| Method | Path | Role | Purpose |
|---|---|---|---|
| `GET` | `/announcements?ward_id=12&active=true&page=` | citizen, staff | Feed. Citizens: own ward (or `ward_id`) + city-wide, published only, emergency first. Staff: their scope incl. drafts. `active=false` adds expired / scheduled ones. All languages are always returned — the app picks `title[lang] ?? title.en`. |
| `GET` | `/announcements/{id}` | citizen, staff | One announcement |
| `POST` | `/announcements` | officer, dept_head, ward_rep, mayor | Create |
| `PATCH` | `/announcements/{id}` | author, mayor | Edit |
| `DELETE` | `/announcements/{id}` | author, mayor | Remove |
| `POST` | `/announcements/draft` | officer, dept_head, ward_rep, mayor | AI draft from short text |
| `POST` | `/announcements/{id}/publish` | officer, dept_head, ward_rep, mayor | Approve an AI draft |

**`POST /announcements`**
```json
{
  "title_en": "Water Supply Delayed",
  "message_en": "Supply delayed by 2 hours today (pipeline repair). New timing: 8–10 AM.",
  "priority": "important",
  "department": "water",
  "ward_ids": [12],
  "city_wide": false,
  "valid_from": "2026-10-02T06:00:00+05:30",
  "valid_until": "2026-10-02T12:00:00+05:30",
  "recurrence": null,
  "linked_categories": ["no_water_supply"],
  "auto_translate": true
}
```
Permission limits: officer / dept_head → `department` must be their own · ward_rep → `ward_ids` must be exactly `[own ward]` · `city_wide: true` → mayor/admin only (`403` otherwise). Either `ward_ids` or `city_wide` is required (`400`).
→ `201` `Announcement`. With `auto_translate` and a Gemini key, `mr` / `hi` are filled immediately; otherwise they stay `null`.
`important` and `emergency` announcements push to citizens of the covered wards (city-wide: all citizens), each in their own language (`type: "announcement"`, see §10.2). `general` ones only appear in the feed.
Edit / delete: the author or the mayor/admin. Errors: `404 ANNOUNCEMENT_NOT_FOUND`, `409 ALREADY_PUBLISHED` (publishing twice).

**`POST /announcements/draft`**
```json
{ "text": "pipeline repair ward 12, water 2 hrs late, new time 8-10", "department": "water", "ward_ids": [12] }
```
→ `201` `Announcement` with `status: "draft"` (not visible to citizens until `POST /{id}/publish`). `ai_drafted: true` when Gemini wrote it; without Gemini the note itself becomes the message (`ai_drafted: false`).

**Auto-reply:** while an announcement is active, a new complaint whose category is in its `linked_categories` from a covered ward gets a timeline event `auto_reply` with the announcement text (in the complaint's language), and `POST /citizen/complaints/analyze` returns it as `active_announcement` so the app can show it before submitting. The complaint is still created.

---

## 8. Public statistics
Backend file: `routes/stats.py` · **No login required** (Citizen App "City Stats" tab + public web page + dashboard)

**`GET /stats/public?period=2026`** (`period`: `YYYY` or `YYYY-MM`)
```json
{
  "period": "2026",
  "total_complaints": 48905,
  "resolved": 42117,
  "pending": 5893,
  "resolution_rate": 0.861,
  "avg_resolution_hours": 27,
  "satisfaction_avg": 4.0,
  "ratings_count": 31420,
  "monthly": [ { "month": "2026-09", "received": 6482, "resolved": 5391 } ],
  "by_department": [ { "department": "water", "total": 6100, "resolution_rate": 0.91, "avg_resolution_hours": 19.0 } ],
  "top_wards": [ { "ward_id": 16, "number": 16, "name": "Tarabai Park", "resolved": 612, "resolution_rate": 0.95 } ],
  "generated_at": "2026-10-05T10:00:00+00:00"
}
```
Default `period`: the current year. Invalid period → `400`. Counts complaints created in the period (merged / rejected excluded); `monthly` lists every month of the period up to now (city time, IST). `top_wards`: best 5 by resolution rate. `avg_resolution_hours` / `satisfaction_avg` may be `null`.
No personal data is ever returned by this endpoint.

---

## 9. Infrastructure insights
Backend file: `routes/insights.py` · Roles: `dept_head`, `mayor`, `admin` (read), `ward_rep` (own ward); work orders: `admin` only. Data comes from the police bridge (§11).

| Method | Path | Response |
|---|---|---|
| `GET` | `/insights/hotspots?period=2026-09` | accident hotspots |
| `GET` | `/insights/congestion?period=2026-09` | congestion patterns |
| `GET` | `/insights/recommendations` | AI recommendations |
| `POST` | `/insights/recommendations/{id}/work-order` | creates a `staff`-source complaint for the right department |
| `GET` | `/insights/impact/{location_id}` | before/after accident counts |

**Hotspot item**
```json
{ "location_id": "dabholkar-corner", "name": "Dabholkar Corner", "lat": 16.70, "lng": 74.24, "ward_id": 11, "accidents": 14, "months": 3, "peak_hours": "19-21" }
```
**Recommendation item**
```json
{ "id": 5, "location_id": "dabholkar-corner", "title": "Accident hotspot: Dabholkar Corner", "reason": "14 accidents in 3 months, 71% between 7–9 PM", "actions": ["street lighting", "speed breaker", "zebra crossing"], "status": "open" }
```

---

## 10. Real-time: WebSocket & push

### 10.1 Dashboard WebSocket
**`WS /ws/dashboard?token=<access_token>`** (no `/api/v1` prefix, e.g. `ws://localhost:8000/ws/dashboard?token=...`) — server pushes events the user is allowed to see (same scope as §6.1). `data` is the staff `Complaint` (§3.4).

Close codes: `4401` = token missing/invalid/expired → refresh the token and reconnect · `4403` = role not allowed (citizens) → don't retry.
```json
{ "event": "complaint.created", "data": { "...Complaint..." }, "at": "2026-10-02T09:12:03+05:30" }
```
| `event` | When |
|---|---|
| `complaint.created` | New complaint in my scope |
| `complaint.updated` | Status / assignment / priority changed |
| `complaint.escalated` | Escalated one level (automatic or manual); `data.escalation_level` is the new level |
| `suggestion.created` | AI suggestion created or updated (`data` = suggestion §6.9), same scope rules |
| `complaint.reminder` | A head of department / admin sent a reminder (shown to officers of that department) |
| `complaint.feedback` | Citizen confirmed or reopened |
| `announcement.published` | New announcement in my department / ward |
| `suggestion.created` | New AI suggestion *(from Phase 6)* |
| `insight.updated` | New bridge statistics arrived *(from Phase 9)* |

`complaint.updated` is also sent for comments and re-routing (when a complaint moves department, the old department's dashboards get it too so they can drop it from their queue).

Client should reconnect with backoff (1 s, 2 s, 5 s, 10 s…) and re-fetch the queue after reconnecting.

### 10.2 Citizen push notifications (Expo push service)
The Citizen App is built with Expo, so the backend sends notifications through the **Expo push service** — it works in Expo Go during development and needs no Firebase setup.

App side: request permission and get the token with `Notifications.getExpoPushTokenAsync()` (expo-notifications), then `POST /auth/device-token` with `{ "token": "ExponentPushToken[...]", "platform": "android" }`. Only Expo push tokens are accepted (`400` otherwise). Call `DELETE /auth/device-token` on logout.

Sent today for these status changes: `assigned` (also after auto-assignment), `in_progress`, `rejected` (body includes the reason), `resolved` (as `type: "feedback_request"` — open the complaint with Confirm / Reopen buttons) and `closed` when the system closes a resolved complaint after 72 h without a reply. The message is in the citizen's `language`. More types arrive with later phases.

Push `data` payload:
```json
{ "type": "complaint_status", "complaint_id": "4187", "status": "in_progress", "title": "Complaint KMC-2026-04187", "body": "Repair work has started" }
```
| `type` | Opens screen |
|---|---|
| `complaint_status` | Complaint details |
| `announcement` | Announcement details (`announcement_id`) |
| `feedback_request` | Complaint details with Rate/Reopen visible |

`data` values are always strings.

---

## 11. Bridge API (Police → Municipal)
Backend file: `municipal/backend/app/routes/bridge.py` · Called **only** by the police backend. JSON Schema: [`shared/bridge-schema/`](../shared/bridge-schema/)

**Security**
- HTTPS in production.
- Header `X-Bridge-Key: <shared secret>` and `X-Bridge-Signature: sha256=<HMAC of raw body with secret>`; `X-Bridge-Timestamp` within ±5 min.
- Strict schema: **unknown fields are rejected (400)**. No field may contain images, video, faces, number plates or personal data.
- One-way: the municipal backend exposes **no** endpoint that returns police data.

### 11.1 `POST /bridge/events`
```json
{
  "event_id": "pol-2026-10-02-0091",
  "type": "road_closure",
  "occurred_at": "2026-10-02T19:41:00+05:30",
  "location": { "lat": 16.6968, "lng": 74.2433, "area": "Dabholkar Corner" },
  "affected_ward_ids": [11, 12],
  "details": { "reason": "accident", "until": "2026-10-02T22:00:00+05:30", "diversion": "Use Tarabai Park route" }
}
```
| `type` | `details` fields | Municipal action |
|---|---|---|
| `road_closure` | `reason`, `until`, `diversion` | Auto `emergency` announcement to `affected_ward_ids` |
| `road_reopened` | — | Ends the related announcement |
| `infra_issue` | `issue` (`waterlogging` \| `fallen_tree` \| `broken_signal` \| `pothole` \| `road_damage`) | Creates complaint with `source: "police_bridge"` |

→ `202 { "accepted": true, "event_id": "pol-2026-10-02-0091" }` · Duplicate `event_id` → `200` (idempotent).

### 11.2 `POST /bridge/stats`
Sent daily (prototype: on demand).
```json
{
  "period": "2026-09",
  "accident_hotspots": [ { "location_id": "dabholkar-corner", "name": "Dabholkar Corner", "lat": 16.70, "lng": 74.24, "accidents": 14, "peak_hours": "19-21" } ],
  "congestion": [ { "road": "Station Road", "peak_windows": ["09-11", "18-20"], "avg_speed_kmph": 8 } ]
}
```
→ `202 { "accepted": true }`

---

## 12. Police system API (internal)
Base: `http://localhost:9000/api/v1` · Used only by `police/dashboard` · Separate users, database (`mycity_police`), secrets and server. Code: `police/backend/app/routes/api.py`. Errors use the same `{ "error": {code, message, details} }` shape.

**Roles:** `operator` (watch, acknowledge, request clips, report issues) · `supervisor` (+ approve/reject clips, view clips, close/reopen roads, drills, audit) · `admin` (+ monthly statistics to the municipality). Login locks for 15 min after 5 wrong passwords (`423 ACCOUNT_LOCKED`).

| Method | Path | Roles | Purpose |
|---|---|---|---|
| `POST` | `/auth/login` | — | `{username, password}` → `{access_token, user}` (8 h token, police-only) |
| `GET` | `/auth/me` | all | current user |
| `GET` | `/cameras` | all | `{items: [{id, name, lat, lng, online, recording: false, vehicles, people, est_speed_kmph, stream_path}]}` |
| `GET` | `/cameras/{id}/stream?token=` | all | live MJPEG relayed from RAM, **never recorded** (token in the query: an `<img>` cannot send headers) |
| `GET` | `/alerts?status=new,acknowledged&type=&camera_id=&page=` | all | page of alerts, newest first |
| `GET` | `/alerts/{id}` | all | one alert |
| `PATCH` | `/alerts/{id}` | all | `{action: acknowledge / dispatch / dismiss, note?}` |
| `POST` | `/alerts/simulate` | supervisor, admin | `{camera_id, type: accident / congestion / crowd}` → drill alert (`simulated: true`, left out of statistics by default) |
| `POST` | `/alerts/{id}/evidence-request` | all | `{reason}` (5–500) → `201`. `409 EVIDENCE_GONE` when the alert's video already left memory, `409 EVIDENCE_ALREADY_REQUESTED` |
| `POST` | `/alerts/{id}/close-road` | supervisor, admin | `{reason, hours, diversion?, camera_id?}` → closure; sends bridge `road_closure` (§11.1) |
| `GET` | `/evidence-requests?status=` | all | requests with their alert |
| `POST` | `/evidence-requests/{id}/approve` · `/reject` | supervisor, admin, **not the requester** (`403 FOUR_EYES`) | `{note?}` → approve saves the clip encrypted |
| `GET` | `/evidence` | supervisor, admin | saved clips `{id, alert_id, sha256, size_bytes, frames, created_at, expires_at, deleted_at}` |
| `GET` | `/evidence/{id}` | supervisor, admin | decrypted `video/mp4`, audit-logged; `410 EVIDENCE_DELETED` after retention |
| `GET` / `POST` | `/road-closures` · `/road-closures/{id}/reopen` | all / supervisor, admin | reopen sends bridge `road_reopened` with `related_event_id` |
| `POST` | `/infra-issues` | all | `{camera_id, issue}` → bridge `infra_issue` (municipal complaint) |
| `GET` | `/bridge/messages` | supervisor, admin | everything sent to the municipality, with the result |
| `GET` / `POST` | `/bridge/stats-preview?period=2026-11&include_simulated=` · `/bridge/stats` | admin | monthly anonymous statistics (§11.2) — the preview is exactly what is sent |
| `GET` | `/audit-log?page=` · `/audit-log/verify` | supervisor, admin | append-only, hash-chained |
| `WS` | `/ws/alerts?token=` | all | events `alert.created`, `alert.updated`, `evidence.requested`, `road.closed`, `road.reopened` |

Alert model (text only — there is no image field):
```json
{ "id": 581, "camera_id": "CAM-01", "type": "accident", "confidence": 0.91,
  "location": { "lat": 16.579176, "lng": 74.312935, "area": "Kagal S.T. Stand" },
  "status": "new", "evidence": "none", "simulated": false, "details": { "vehicles": 7, "people": 0, "est_speed_kmph": 6.3 },
  "note": null, "handled_by": null, "evidence_in_memory": true, "created_at": "2026-11-19T19:41:00+05:30", "updated_at": "…" }
```
`type`: `accident` · `congestion` · `crowd` · `fight` (reserved) · `infra_issue` · `status`: `new` · `acknowledged` · `dispatched` · `dismissed` · `evidence`: `none` · `requested` · `saved` · `rejected` · `expired`.

**Privacy rules (enforced in code):** frames are analysed in RAM (pretrained COCO YOLO: vehicles and people only; no face recognition, no number plates). Each alert keeps its last 30 s of frames in RAM for `EVIDENCE_HOLD_MINUTES` (15); a clip is written only after a supervisor approves, AES-256-GCM encrypted, SHA-256 fingerprinted, and deleted after `EVIDENCE_RETENTION_DAYS` (30). The accident rule is experimental and off by default (`ACCIDENT_RULE`). Estimated speeds are uncalibrated.

---

## 13. Change log
| Version | Date | Change | Approved by |
|---|---|---|---|
| 0.1.0 | 2026-10-02 | First draft | — |
| 0.1.1 | 2026-10-02 | Added `GET /wards` (§4.4), OTP/login error codes, `type` in JWT payload | Paras · *Friend: pending* |
| 0.1.22 | 2026-12-03 | OTP by SMS provider (`SMS_PROVIDER`), `503 SMS_NOT_CONFIGURED` in production without one, `502 SMS_FAILED` (§4.1); queue filters `open`, `assigned` (§6.2); only open complaints can be assigned (§6.4); citizen push on auto-assignment and auto-close (§10.2) | Paras · *Friend: citizen app shows appeals (§5.7), handles the new OTP errors* |
| 0.1.21 | 2026-12-03 | Officer leave requests approved by the head of department (§6.18); auto-assignment skips officers on approved leave; staff list `on_leave_until` (§3.1); staff notification type `leave` | Paras · *Friend: not affected (dashboard + backend only)* |
| 0.1.20 | 2026-12-02 | Assignment follows the hierarchy: officers take / return, heads and admin assign / reassign with a reason (§6.4); proof only by the assigned officer (§6.5); proof review `accept` / `send_back` (§6.5a, `proof.review`); officer availability and open counts (§3.1, §6.7, `PATCH /staff/users/{id}`); daily auto-assignment at 09:00; staff notification types `assignment`, `rework` | Paras · *Friend: not affected (dashboard + backend only)* |
| 0.1.19 | 2026-11-20 | §12 Police system API in detail (Phase 9 built) | Paras · *police only, no app change* |
| 0.1.18 | 2026-11-19 | `DELETE /auth/me` (citizen closes account); app shows a privacy notice before sign-in | Paras · *Friend: pending (app changes made on Paras's request: login notice, Close my account in Profile)* |
| 0.1.17 | 2026-11-19 | RTS: second appeal to the admin (§5.7, `appeal.level`, `review.level`); monthly RTS register (§6.17, JSON + CSV) | Paras · *Friend: pending (app: show "Second appeal" when `appeal.level` is 1 and `appeal_until` is set)* |
| 0.1.16 | 2026-11-19 | City profiles (`GET /city`, §4.5; `CITY=kmc|kagal`): Kagal Nagar Parishad with approximate prabhags, `KGL-` numbers. Same-road suggestions and officer-decided merge (§6.16), `Complaint.road`; push for `merged` | Paras · *Friend: pending (app: city name from `EXPO_PUBLIC_CITY_NAME`)* |
| 0.1.15 | 2026-11-19 | Audit trail (§6.15: `/audit/log`, `/audit/log.csv`, `/audit/verify`, hash-chained, append-only); role `auditor` (read-only, `shared/constants.json`); staff sign-in lockout `423 ACCOUNT_LOCKED`; ward reps / mayor can no longer dismiss AI suggestions | Paras · *Friend: pending (app unaffected)* |
| 0.1.14 | 2026-11-19 | Hierarchy follows the administration (KMC commissioner's feedback): new role `dept_head`; escalation levels 1 = `dept_head`, 2 = `admin` (`shared/constants.json`); appeals, reviews, blocking, reminders by `dept_head` / `admin`; `ward_rep` and `mayor` watch and comment only (`403` on PATCH, escalate, remind, review, block, move ward, work orders); `409 ALREADY_AT_MAYOR` → `ALREADY_AT_TOP` | Paras · *Friend: pending (app unaffected)* |
| 0.1.13 | 2026-10-16 | Official KMC 2025 wards: `Ward` adds `seats`, `areas`, `center`, `reps`; `GET /wards/boundaries` (GeoJSON) and `/wards/locate`; complaints outside KMC limits → `400 OUTSIDE_CITY_LIMITS`; GPS accuracy ≤ 30 m; shared ward rep inbox (§6.14: `ward_check`, `rep_handled_by`, `handled` filter, move ward, `/staff/summary/reps`); timeline event `ward_changed` (`shared/constants.json`) | Paras · *Friend: pending (app: outside-city error, better GPS fix, ward names)* |
| 0.1.12 | 2026-10-16 | Fairness (§6.13): status `appealed` (+ `shared/constants.json` transitions), citizen appeal (§5.7, `appeal_until`, `appeal`), review decisions, random audits, re-report flags, officer accountability, reporter trust, blocking, daily complaint limit (`429 DAILY_LIMIT_REACHED`, `403 ACCOUNT_BLOCKED`) | Paras · *Friend: pending (app needs Appeal button + new errors)* |
| 0.1.11 | 2026-10-16 | Escalate goes one level above the escalating person; `last_reminded_at` + `reminded` filter; staff notifications (§6.12) | Paras · *Friend: not affected* |
| 0.1.10 | 2026-10-05 | Utilities agent: `GET /staff/ai-suggestions` real fields (`department`, `ward_id`, `status`, timestamps), `work-order`, `/staff/utilities/sensors*`, `POST /sensors/readings`, `ai.forecast_risk`, WS `suggestion.created` | Paras · *Friend: not affected* |
| 0.1.9 | 2026-10-05 | Escalation implemented (automatic + manual, errors, `reminder` event, `escalated` filter), summary fields (`resolution_rate`, department `total/overdue`, ward `lat/lng/total/overdue/escalated`), public stats `pending` / `generated_at`, WS `complaint.reminder` | Paras · *Friend: pending* |
| 0.1.8 | 2026-10-05 | Announcements implemented: feed rules (no `lang` param — all languages returned), drafts + publish, per-language pushes, auto-reply via `linked_categories`, `/citizen/home` announcements | Paras · *Friend: pending* |
| 0.1.7 | 2026-10-05 | **Live photo rules** (§5.6): camera-only, geotagged, ≤ 15 min old; new form fields on complaint submit/analyze/proof, `photo_check` in responses, `PHOTO_NOT_LIVE` error; EXIF stripped before storing | Paras · *Friend: pending* |
| 0.1.6 | 2026-10-02 | Resolution proof with AI check (`proof.reason/method`, `ai_verified` may be `null`), `resolved_at`, feedback rules, auto-close 72 h, `reopened → in_progress` allowed | Paras · *Friend: pending* |
| 0.1.5 | 2026-10-02 | Local YOLO detection: `ai.model` adds `"yolo"`, new `ai.detections` (boxes) in complaints and the analyze response | Paras · *Friend: pending* |
| 0.1.4 | 2026-10-02 | AI triage live: `ai.severity/sensitive_location/model`, priority formula, analyze response adds `summary` + `is_civic_issue`, duplicate merging + citizens can view the original | Paras · *Friend: pending* |
| 0.1.3 | 2026-10-02 | Push via Expo push tokens (not raw FCM); `DELETE /auth/device-token`; WebSocket close codes and implemented events | Paras · *Friend: pending* |
| 0.1.2 | 2026-10-02 | `photo_url` nullable for non-photo sources; documented complaint submit errors, PATCH rules and roles; citizen timeline excludes internal comments | Paras · *Friend: pending* |

> To change this contract: open a PR that edits this file + adds a row here. Prefer **adding** optional fields over renaming/removing (see [Rules.md](Rules.md#3-api-contract-rules)).
