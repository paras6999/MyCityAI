# Memory.md — Project Progress Log

> **Purpose:** keeps humans and AI assistants up to date so nobody has to re-read the whole codebase.
> **Update it** at the end of every work session or merged PR: what changed, decisions made, what's next.
> Keep entries short. Newest entries at the top of the log.

---

## Current status
| Item | Value |
|---|---|
| Current phase | **Phase 9 — police system + bridge** built; whole ecosystem deployed on Google Cloud for the Kagal demo (see [Phases.md](Phases.md), [Deploy.md](Deploy.md)) |
| API contract version | 0.1.19 (police demo-video endpoints not added yet) |
| Last updated | 2026-11-22 |

### Built so far
| Part | State |
|---|---|
| `municipal/backend` | Phase 2 done: auth (Phase 1) + complaints & timeline tables (migration 0002), photo upload to `MEDIA_DIR`, citizen submit/list/detail/timeline/home, staff queue (role scope, filters, sort, pagination), PATCH with transition/assignment rules, comments, staff list, nearest-ward detection, `seed --demo`. Phase 3: `WS /ws/dashboard` (role-scoped events), device tokens, Expo push on status change (citizen's language). Phase 4: LangGraph triage (Gemini photo+text, keyword fallback), priority score, duplicate merging (≤50 m), `/citizen/complaints/analyze`, `/staff/complaints/{id}/duplicates`. Phase 4b: local YOLO detection step (placeholder HF pothole model + COCO animals, registry `ml/vision/models.json`). Phase 5: proof upload with AI check (identical / YOLO before-after + same-place OpenCV match / Gemini / not checked), citizen confirm-rate-reopen, auto-close 72 h via in-process scheduler. Phase 6: announcements. Phase 7: escalation agent (scheduler), manual escalate / remind, `/staff/summary*`, public `/stats/public`, `seed --history`. Phase 8: sensors + readings + AI suggestions (migration 0009), `POST /sensors/readings` (X-Sensor-Key), Isolation Forest anomalies → suggestions → work orders, seasonal / hybrid-LSTM forecast, `ai.forecast_risk` in priority, `python -m app.simulate_sensors`. 158 tests (+1 opt-in). |
| `municipal/dashboard` | Phase 2 done: login + role routes (Phase 1), officer complaint queue (filters in URL, search, sort, pagination), complaint detail (photo, details, Leaflet map, timeline), assign / start work / reject / comment; ward rep "All Complaints" (read-only + comment). Phase 3: live updates via WebSocket (auto-refresh, "New complaint" toast, Live/Reconnecting indicator, auto-reconnect + token refresh). Phase 4: AI analysis card, duplicate reports list, merged banner, AI summary in queue, YOLO boxes drawn on the photo. Phase 5: proof upload form (verdict toast), before/after card with AI verdict, citizen feedback (stars, reopen reason). Phase 6: announcements page. Phase 7: ward rep overview (KPIs, escalation inbox, departments, categories), mayor overview + ward heatmap + department ranking + final escalations + all complaints, officer escalations + performance, escalate / remind buttons, public `/stats` page (no login). Phase 8: AI suggestions panel (officer queue, overviews), Utilities page (sensor list, 7-day chart with normal pattern, 24 h forecast, capacity, anomaly band), work order button, live `suggestion.created` toasts. |
| `citizen-app` | Not started (folder + README only) |
| `police/*` | Not started — planned for Phase 9 |
| `ml/` | `vision/` (YOLO registry + training guide), `forecasting/` (hybrid LSTM training script + models.json) |
| Docs | PRD, Architecture, API, Rules, Phases, Design written |

### Next steps
1. Both: review API.md and approve v0.1 (or request changes)
2. Paras: add friend's GitHub username to CODEOWNERS, enable branch protection on `main`
3. Friend: Expo app skeleton with mock API (Phase 0)
4. Friend: Phases 1–3 — OTP login, ward picker, Report screen, My Complaints + detail + timeline, push (`getExpoPushTokenAsync` → `POST /auth/device-token`)
5. Paras: put a Gemini key in `municipal/backend/.env` (`GEMINI_API_KEY`) and try a real photo
6. Paras: Phase 9 — police system (separate server/DB), MediaMTX live view, alerts, evidence approval, anonymised bridge
7. ML team: follow docs/ML.md — collect/label data, train `mycityai-yolov8s-v1` on Colab, then swap it into `ml/vision/models.json` (no code change)
8. Future (Phases.md "Photo fraud protection"): detect live photos of a screen / AI images and add device integrity — the gap found when a laptop photo was used in the demo (dev mode only records live-photo checks; set `REQUIRE_LIVE_PHOTOS=true` for real use)

## Team
| Person | GitHub | Owns |
|---|---|---|
| Paras Pilankar | `paras6999` | `municipal/backend`, `municipal/dashboard` |
| Friend (name TBD) | `TBD` | `citizen-app` |

## Key decisions (do not change without discussion)
| Date | Decision | Why |
|---|---|---|
| 2026-09-29 | Two independent systems (Municipal + Police) joined by a one-way, anonymised bridge | Police data stays private; realistic separation |
| 2026-09-29 | Municipal dashboard = one web app with 3 role views (officer, ward rep, mayor) | Less code, same backend |
| 2026-09-29 | Stack: FastAPI + PostgreSQL + React + LangGraph; no Node backend, no MongoDB | Simpler, one language for AI + API |
| 2026-10-01 | Citizen side is a native app (React Native + Expo), not a PWA | Better camera/GPS/push; same React skills |
| 2026-10-01 | Police video: live view only, AI in RAM, clips saved only with supervisor approval | Privacy-by-design (DPDP Act principles) |
| 2026-10-02 | Monorepo with separate folders per system; API.md is the contract | Two people work in parallel without conflicts |
| 2026-10-02 | App name: **MyCityAI** | Team decision (repo name) |
| 2026-10-02 | AI = **Google Gemini** (photo+text in one call, embeddings); keyword fallback when unavailable; YOLO later | No trained YOLO models yet; one API covers vision + text |
| 2026-10-02 | **Own trained YOLO model is the main photo AI** (free, offline); Gemini optional (summary/translation); free HF pothole model as placeholder until ours is trained | No API cost, works offline, better for viva (own model + metrics) |
| 2026-10-05 | **Production photos must be live**: camera only, geotagged, ≤ 15 min old; proofs within 100 m of the complaint (`REQUIRE_LIVE_PHOTOS=true`; off in development) | Prevents fake complaints and fake repair proofs |
| 2026-10-02 | V-JEPA 2 (Meta, MIT) planned for police CCTV action recognition (fight/accident) in Phase 9 | YOLO sees objects, not actions |

## Deferred ideas (agreed for later)
- **Photo model v1** (Phase 9b): v0 overfits (train mAP@0.5 0.96 vs test 0.42, potholes 0.99 vs 0.34) — fix with more data (esp. Indian potholes) + small-data training settings. Details in ml/README.md.
- Citizen-confirmed complaints as free Kolhapur training data (photo + category confirmed by officer) — future scope.
- Visible geotag stamp on proof photos (GPS, date/time, complaint code, address printed on the image).
- Separate **field worker** role: sees only jobs assigned to them, uploads proof from a phone.
- Device attestation (Google Play Integrity) so a modified app cannot fake photo location.

## Open questions
- Friend's name and GitHub username (for CODEOWNERS)
- Cloud host for the demo backend (Render vs Railway) — or local only?
- Who builds the police system in Phase 9?

## Log
### 2026-12-03 — AI summary from every free model
- `ai.summary` is now filled for every model, not only Gemini / YOLO (`orchestrator.describe`): YOLO "Garbage detected in the photo by our model (61% confidence)" (no more "A garbage"; several finds "in 2 places"), CLIP "Photo looks like <its description> (72% match, our photo check)", keywords "Category from the description ("pipeline", "burst"); the photo models were not sure", citizen's own choice "Category chosen by the citizen" (+ what YOLO saw, if anything else).
- Dashboard queue: the second line shows the citizen's description unless Gemini / Utilities wrote the summary (our template lines only repeat the category). Keyword-model hint reworded.
- Live: summaries rewritten for existing complaints (stored AI data, no new model run).
- API.md §3.4 still says `ai.summary` is Gemini-only and lists no `clip` model: needs the user's OK to update.
### 2026-12-03 — Demo reports go through the AI like a citizen's
- New `app/services/intake.py` `file_complaint`: triage → trust penalty → complaint → photo (EXIF stripped) → merge / re-report check / announcement reply. `POST /citizen/complaints` keeps the checks (blocked, daily limit, in city, live photo) and calls it; behaviour unchanged.
- `--demo-photos` files its 11 recent reports through `file_demo_report` (camera photo, 8 m GPS, no category chosen), so YOLO / CLIP / keywords pick the category; then backdates the report and its own events. Older demo reports with a photo but no `ai` get `triage_demo_reports` (AI result stored; moved to the AI's category only while new / assigned / reopened).
- Fix: when CLIP picks the category, `ai.category_confidence` is CLIP's probability for that category (was the "is it a civic photo" score, nearly always 100%).
- Live (both towns, 22 demo reports): all kept their category. Photo models decided 18 (YOLO 14, CLIP 4); for the burst pipe and the waterlogged road no model was sure, so the description keywords decided (50%).
### 2026-12-03 — Demo photos + Gadhinglaj app channel
- `python -m app.seed --demo-photos`: 11 recent demo reports (new / assigned / in progress) with real photos, and a photo for older open demo reports that had none. `--demo` now stores photos too. Photos: 11 picked by eye from civic-v1 test/valid (no watermarks or overlays), `app/data/demo_photos/SOURCES.md` lists source + licence (CC BY 4.0 / CC BY-SA 4.0 / MIT). No street-light, power, water-supply or stray-animal photos exist in civic-v1, so those reports stay without one.
- Citizen app: EAS channel + branch `gadhinglaj` (live Gadhinglaj server). `app.config.js` + eas.json profile `gadhinglaj` (`APP_CITY=gadhinglaj`) build a separate APK "MyCityAI Gadhinglaj" (`in.mycityai.citizen.gadhinglaj`) that installs next to the Kagal app. Kagal stays on channel `preview`.
- Publish: Kagal `eas update --branch preview --environment preview`; Gadhinglaj the same with `--branch gadhinglaj` and `APP_CITY=gadhinglaj EXPO_PUBLIC_API_URL=https://gadhinglaj.<host>/api/v1 EXPO_PUBLIC_CITY_NAME=Gadhinglaj` set in the shell (the local `.env` is Kagal's).

### 2026-12-03 — Audit fixes (API.md v0.1.22)
- Full audit of officer / head / admin / ward rep / mayor / auditor dashboards and the citizen app, then fixed what it found.
- OTP by SMS: `services/sms.py` (MSG91 or 2Factor, `SMS_PROVIDER` / `SMS_API_KEY` / `SMS_TEMPLATE`). With a provider the code is random; with `APP_ENV=production` and no provider OTP requests are refused (503). Live servers still run in development mode until an SMS account with DLT registration exists.
- `/docs` and `/openapi.json` can be switched off (`API_DOCS`); off on the public server (compose default).
- Finished / rejected / appealed / merged complaints can no longer be assigned (409). Queue filters `open` and `assigned=me|unassigned`; officer and head queues open on "Open only".
- Scheduler: the citizen gets a push after auto-assignment and auto-close; a failed auto-assignment run is retried the same day.
- Dashboard: slide-in menu on phones; no bell for the auditor; heatmap "official wards" label only for real ward maps; "On approved leave" on the Officers card; invalid complaint ids show "not found".
- Citizen app: appeal a rejection (first and second appeal, `components/Appeal.tsx`), `appealed` status, unknown statuses never crash a card, ward name instead of raw coordinates, phone numbers typed with 0 / +91 / spaces accepted, unread badge on Profile and a bell on Home, assignment shown once in the timeline.
- Demo seed works for councils with fewer wards than Kolhapur (Kagal).

### 2026-12-03 — Officer leave requests (API.md §6.18, v0.1.21)
- Officer asks for leave (dates + reason) from the "My leave" card on `/officer`; the head of department gets a bell notification (type `leave`) and approves / rejects (reason required) in "Leave requests" on `/head` (admin: on the Commissioner page, every department; departments without a head go to the admin).
- On approved days the 9 am auto-assignment skips the officer (`services/leave.py` `on_leave`, IST dates); heads can still assign by hand. Staff list shows `on_leave_until`; the assign dropdown and Officers card show "On leave until …". The officer can withdraw a pending request or cancel leave that has not ended (heads are told).
- Limits: start today or later, ≤ 180 days ahead, ≤ 60 days per request, no overlap. Table `leave_requests` (migration 0019).
- Fixed: the bell's response schema did not allow `assignment` / `rework`, so the officer bell would have failed after an auto-assignment.
### 2026-11-22 — Demo fixes after phone testing (live server)
- **Photos outside Kagal:** the server refused every report from Kolhapur (`OUTSIDE_CITY_LIMITS`, shown in the app as "AI analysis unavailable"). New setting `DEMO_ANY_LOCATION` (default false): files an outside report under the nearest ward, flagged `near_border`. On for the examiner demo on the VM — set it back to `false` for real use in Kagal.
- **"Cannot reach the server" on photo uploads:** the citizen app gave up after 30 s and sent full-size photos; the officer dashboard gave up after 15 s. Now: app camera quality 0.4 + 2-minute timeout for uploads; dashboard shrinks proof photos in the browser (≤ 1600 px, `lib/shrinkImage.ts`) + 2-minute timeout. New APK built (EAS build 92027ddb).
- **Police live view was 1 frame/s** (only analysed frames were shown). Now the video is shown at `DISPLAY_FPS` (8) while someone watches, shrunk to ≤ 960 px; the AI still runs at `ANALYTICS_FPS`, and only analysed frames go into the evidence buffer. Full-screen button (or double-click) on every camera tile.
- Checked complaint KGL-2026-00005 (a certificate photo filed as road damage): the **citizen** chose the category; YOLO found nothing, and nothing said "this is not a civic photo".
- **Offline civic-photo check (CLIP, `app/agents/photo_check.py`):** runs only when YOLO finds nothing. Zero-shot `clip-ViT-B-32` (sentence-transformers, ~600 MB, downloads once) compares the photo with civic descriptions (pothole, garbage on a street, ...) and non-civic ones (document/certificate, screenshot, selfie, room indoors, blank photo). Not civic → `is_civic_issue=false` (the app's existing "AI could not see a municipal problem" warning appears), severity capped at 20, officer card shows **Photo not confirmed by AI**. The citizen can still submit; the officer decides. If CLIP is civic and confident and nobody chose a category, it suggests one (`model: "clip"`, before Gemini is paid for). Settings `SCENE_CHECK_ENABLED`, `SCENE_MODEL`, `SCENE_CIVIC_THRESHOLD`. Tried on the 5 real complaint photos on the VM: certificate → document (100 %), laptop on a desk → not civic, the 3 street photos → civic; ~1–2.5 s per photo while the police cameras run.
- `AiInfo` gained `is_civic_issue`, `scene` and model `clip` — not yet written into API.md §3.4 (needs the team's OK).
- Not in API.md yet (needs the team's OK): `POST/DELETE /cameras/demo` (police).

### 2026-11-21 — Police: "Test with your own video"
- Supervisor/admin can upload a clip (≤ 80 MB) on Live cameras; it runs as camera `DEMO` through the same models (accident model on). `POST/DELETE /cameras/demo`, audited; DEMO alerts are excluded from monthly municipal stats. Remove stops it and deletes the file.

### 2026-11-20 — Phase 9 police system built (branch `police/phase9-system`)
- police/backend (FastAPI :9000, own venv, DB `mycity_police`, Alembic 0001 with an append-only audit trigger): cameras from `CAMERAS` in .env (3 Kagal sites playing Pexels clips in `sample_cameras/`, git-ignored), pretrained COCO YOLO in RAM (`models/yolov8n-coco.pt`), rules → text alerts (congestion, crowd; accident rule off by default; supervisor drills). Evidence: RAM hold 15 min → operator request → supervisor (not the requester) approves → AES-256-GCM file, SHA-256, auto delete after 30 days. Bridge client builds payloads from an allow-list, HMAC-signed, every message logged. Hash-chained audit log. 9 tests.
- police/dashboard (Vite :5174, dark theme): login, live grid, alerts (acknowledge / dispatch / dismiss / request clip / close road), evidence approvals + encrypted clip viewer, road closures, municipal bridge (monthly stats preview + send), audit log. React and react-dom pinned to 19.3.0 (they must match).
- Verified end to end: drill accident at Kagal S.T. Stand → Close road → municipal emergency announcement (source police_bridge) → Reopen → announcement ended. Logins: operator, operator2, supervisor, padmin; password = SEED_PASSWORD in police/backend/.env.

### 2026-11-19 — Privacy in the app, close account (branch `app/privacy-account`)
- Citizen app (edited on Paras's request): privacy line + expandable notice on the sign-in screen; Profile → "Close my account" (ConfirmDialog) → `DELETE /auth/me`; DPDP-style privacy text in EN/MR/HI.
- Backend `DELETE /auth/me`: anonymises the citizen (name, phone, ward), disables, deletes push tokens; complaints kept; audit action `account.close`.

### 2026-11-19 — RTS second appeal + register (branch `municipal/rts-appeals`)
- Second appeal: after the head upholds, the citizen appeals once more (same endpoint); only admin decides (`review.level` 2). `fairness.appeal_stage()` gives the next level + window. No app change needed (Appeal button follows `appeal_until`).
- `GET /staff/reports/rts-register[.csv]?month=` (`services/rts.py`): rows vs the notified limit + department summary. Dashboard "RTS Register" page for head, admin, auditor.

### 2026-11-19 — Kagal Nagar Parishad + same-road merge (branch `municipal/kagal-roads`)
- `CITY` setting (`app/core/city.py`): `kmc` (default, tests) | `kagal`. Kagal: approximate 10 prabhags x 2 seats drawn from OpenStreetMap built-up area (`app/data/kagal_wards.geojson`, marked APPROXIMATE — replace with the council's official map), 532 roads (`kagal_roads.geojson`, ODbL), `KGL-` numbers, Chief Officer / Nagaradhyaksha / Nagarsevak names. `GET /city` (public); dashboard map centre + names from it.
- Local: separate DB `mycity_kagal` (migrated + seeded); launch config `municipal-backend-kagal`. Has 3 test potholes on Bazar Line Road (merged into KGL-2026-00001 during testing).
- Same-road: `services/roads.py` snaps complaints to a road (35 m), `GET /staff/road-suggestions`, `POST /staff/complaints/{id}/merge` (officer decides, nothing automatic). Dashboard "Same road" panel in officer/head/admin queues. `python -m app.assign_roads` backfills. Migration 0017.

### 2026-11-19 — Audit & legal compliance (branch `municipal/audit-compliance`)
- docs/Compliance.md: RTS Act 2015, Local Fund Audit Act 1930, DPDP Act/Rules 2025, CERT-In 2022, IT Act, RTI — what MyCityAI does, what the ULB must do (resolutions, officers, VAPT, DPA), what is left to build.
- Audit trail (API.md §6.15): `audit_log` table, append-only (PostgreSQL trigger refuses UPDATE/DELETE/TRUNCATE), SHA-256 hash chain, `/audit/log`, `/audit/log.csv`, `/audit/verify`. Written by `core/audit_middleware.py` (all mutating requests, complaint views, refused staff requests) and `services/auth.py` (sign-ins). No bodies/passwords/OTPs stored; citizens appear with masked phone.
- Role `auditor` (read-only everything, seed user `auditor`); staff lockout after 5 wrong passwords for 15 min (`423 ACCOUNT_LOCKED`); ward reps / mayor can no longer dismiss AI suggestions. Migration 0016.
- Dashboard: Audit Trail page (admin + auditor, verify button, CSV), `/audit` section, public `/privacy` notice (EN/MR). Deploy: NPL time sync, daily `deploy/backup.sh`.
- Note: the dev DB audit log has a test row `system.test` (setup-check) — it cannot be deleted by design.

### 2026-11-19 — Hierarchy follows the administration (branch `municipal/admin-hierarchy`)
- Why: the KMC Commissioner said corporators must not interfere in the administrative chain; next meeting is with the Kagal Nagar Parishad Chief Officer. Law: executive power is the commissioner's (MMC Act 1949 s.67(3)) / chief officer's (Municipal Councils Act 1965 s.77, President's control removed in 2018).
- New role `dept_head` (head of department, department-scoped). Escalation: officer (0) → dept_head (1) → admin = commissioner / chief officer (2). Appeals, reviews, blocking, reminders: dept_head / admin. Work orders from insights: admin.
- `ward_rep` (corporator / nagarsevak) and `mayor` (mayor / nagaradhyaksha): see their scope, add follow-up comments, post announcements; `403` on PATCH, escalate, remind, review, block, move ward, work orders. Not notified about escalations.
- Migration 0015 (role check). Seed adds `head.water|roads|waste|electricity|drainage|health`. Dashboard: `/head` section; ward/mayor review pages removed, admin gets Appeals & reviews. API.md 0.1.14 + `shared/constants.json` (roles, escalation_levels) — changed on Paras's request; friend's approval pending (citizen app unaffected).

### 2026-11-19 — Phase 3 citizen app finished (branch `app/phase3-polish`)
- Push: token registered after login / from Notifications tab; tapping a notification opens the complaint or announcements — now also when the app was closed (`getLastNotificationResponse`).
- Pull-to-refresh spinner now shows on Announcements and Stats too; every screen has loading / empty / error states.
- Edited with the user's OK (citizen-app is the friend's folder).

### 2026-11-13 — Phase 9 started: municipal side of the police bridge
- Branch `backend/phase9-bridge`. `police/` is owned by Paras (Rules.md).
- `POST /bridge/events` and `/bridge/stats` (API.md §11) in `routes/bridge.py` + `services/bridge.py`; tables `bridge_events`, `bridge_stats` (migration 0013, **not applied to the dev DB yet**: `alembic upgrade head`). Secret: `BRIDGE_API_KEY` (dev default `dev-bridge-key`).
- Caller check: `X-Bridge-Key`, `X-Bridge-Signature: sha256=<HMAC-SHA256 of the raw body>`, `X-Bridge-Timestamp` = **Unix seconds**, within 5 min; any failure → `401 INVALID_BRIDGE_SIGNATURE`. Signature is checked before the body is parsed; unknown fields → 400.
- `road_closure` → emergency announcement (EN / Marathi / Hindi templates, no Gemini) for `affected_ward_ids`, else the ward of the location, else city-wide; `road_reopened` ends it (`details.related_event_id`, else nearest active closure within 300 m); `infra_issue` → complaint `source: "police_bridge"` (`broken_signal` → `streetlight`, electricity). Same `event_id` again → 200, nothing changes.
- Not in API.md yet (needs an explicit OK): timestamp format, the 401 code, `details.related_event_id` (already in the JSON schema).
- Next: `/insights/*` endpoints + dashboard page from `bridge_stats`, then `police/backend` skeleton (:9000, own DB) with the bridge client.

### 2026-10-17 — Dataset v1 prep (more classes from Roboflow)
- `build_dataset.py` now skips duplicate photos across sources (difference hash; md5 without Pillow) — found 14 in civic-v0's sources. Per-folder `aliases.json` overrides for ambiguous class names.
- `class_aliases.json`: names used by Roboflow garbage / overflow / fallen-tree / flood sets (bins without overflow and flooded cars/people are dropped).
- Next: team downloads YOLOv8 exports from Roboflow Universe into `ml/vision/data/raw/roboflow/`, then `build_dataset.py --name civic-v1 --zip`, train on Kaggle with `freeze=10`, `mixup`, `copy_paste`.

### 2026-10-17 — KMC meeting prep: Marathi dashboard, exports, commissioner view, demo reset
- Branch `dashboard/kmc-demo`. No API changes (only existing endpoints).
- Dashboard in **English / मराठी**: `i18n/mr.json` (same keys as en.json), language switch in the header and on the login page, remembered in localStorage. Dates use `mr-IN` with 0-9 digits; "Prabhag N" shows as "प्रभाग N" (`wardName()`); locality names stay English.
- **Excel / PDF**: "Download Excel" on every complaint list (current filters, all pages via `/staff/complaints`, max 5,000 rows) → UTF-8 CSV with BOM, headers and values in the chosen language; cells starting with = + - @ are prefixed with `'` (no formula injection). "Print / PDF" on overviews and lists; sidebar, header and buttons hidden when printing.
- **Commissioner view** = `admin` role (`/admin`): KPIs, prabhags and departments with most overdue, received vs resolved (last 6 months), oldest overdue complaints, ward map, department ranking; plus wards / departments / final escalations / all complaints pages. Admin account renamed "Municipal Commissioner".
- **Demo reset**: `python -m app.seed --reset-demo` deletes complaints, timeline, staff notifications, AI suggestions and announcements, unblocks citizens, then adds `--demo` + `--history` again. Refuses when `APP_ENV=production`. Keeps wards, staff, citizens, sensors.

### 2026-10-16 — Official KMC wards + 4 ward reps per ward (API 0.1.13)
- Source: State Election Commission "अंतिम प्रभाग रचना" 2025 map (PDF image, no coordinates): 20 prabhags, 81 seats (4 each, ward 20 has 5).
- Digitised: red boundary lines extracted by colour, regions by seeded watershed from the ward number labels (gaps in the lines no longer merge wards), thin leaks along the double city line removed; map registered to Esri satellite tiles with SIFT + RANSAC homography (median error ~1 px ≈ 5 m; ward 1 follows the Panchganga loop, lines follow Rankala and the railway). Result ±20–40 m → `municipal/backend/app/data/kolhapur_wards.geojson`. Scripts were one-off (not in repo); to redo with better maps, replace the GeoJSON and run `python -m app.seed && python -m app.reassign_wards`.
- Fix 2026-10-16: the 9/20 line along Radhanagari Main Road is printed over the orange road and cut by the road name, so it was missed and ward 9 took Apradh Colony / Manohar Kotwal Nagar (ward 20). That stretch is now traced by hand (a `CORRECTIONS` polyline in the digitising script); regression test with locality points read off the official map (`test_localities_are_in_their_official_ward`). Add more points there if other spots look wrong.
- `python -m app.reassign_wards` also moves simulated sensors that are no longer inside their own ward (they sat at the old sample centres, so leak work orders landed in the wrong ward).
- Ward names = "Prabhag N" + approximate localities (OpenStreetMap places + Nominatim) — the official map only has numbers.
- `services/geo.py`: own point-in-polygon (no shapely), 60 m tolerance outside the city line; outside → `400 OUTSIDE_CITY_LIMITS`. `ward_check` flags points < 30 m (or GPS accuracy) from a line; staff can move the ward (`ward_changed` event).
- Option A (shared inbox): all reps of a ward see / get notified; `rep_handled_by` shows who acted last, `handled=false` filter, `/staff/summary/reps` (actions, escalations answered first, avg response time). 81 seeded rep accounts `wardrep.<n>[.<seat>]`.
- GPS: `MAX_GPS_ACCURACY_M` 50 → 30; dashboard proof location keeps listening until ≤ 20 m. Test coordinates moved into the real ward 12. 192 tests.
- Dashboard: polygon heatmap, ward outline on the complaint map, ward card (border warning, handled by, move ward), "Not handled yet" filter + "Handled by" in the queue, ward rep table (ward overview, mayor wards page).

### 2026-10-16 — Fairness & abuse protection (API 0.1.12)
- Problem: an officer could reject valid complaints to look good; a citizen could spam. Both now have checks.
- **Rejection reviews** (`app/services/fairness.py`): citizen appeals within 7 days (new status `appealed`, once), 10 % of rejections audited at random, a new report of the same category within 50 m / 30 days flags the rejected one. The ward rep (else mayor) upholds or overturns (→ `reopened`, full new SLA) — never the rejecting officer. Migration 0011 (`rejected_by_id`, `rejected_at`, `review` JSON, `review_pending`, user `blocked_at/reason`).
- **Officer accountability:** `GET /staff/summary/officers` — rejected, rejection rate, appealed, overturned. Shown on ward rep + mayor overviews.
- **Citizen side:** daily limit (10 / 24 h, `429`), trust score (70 start, +3 resolved, −20 only for *confirmed* false complaints, so an unfair officer cannot lower it), low trust (<40) → −10 priority, ward rep / mayor can block (`403 ACCOUNT_BLOCKED`).
- Dashboard: "Appeals & reviews" page (ward rep, mayor), review card with uphold / overturn on the complaint page, trust chip + block button, officer accountability table, bell icons for appeal / review.
- `shared/constants.json` changed (status `appealed`, transitions, event types) — **friend must add the Appeal button** (see `citizen-app-fixes.md`). 185 tests.

### 2026-10-05 — Municipal Phase 8 (Utilities agent)
- Branches `backend/phase8-utilities` and `dashboard/phase8-utilities`.
- Simulated meters (`app/services/sensor_sim.py`, deterministic): 1 water-flow + 1 power-load sensor per ward. `python -m app.simulate_sensors setup|send|leak|export`. Capacity = 1.35 × normal daily peak (1.15 made ordinary Sundays look risky).
- Anomalies: expected = same hour in previous 3 weeks; Isolation Forest on (deviation / sensor mean, hour sin/cos), trained per sensor on 21 days; ≥3 of the last 6 hours unusual and ≥20 % average deviation in one direction → `anomaly` suggestion (one per sensor+direction, updated while it continues). No false positives on 40 normal sensors.
- Suggestion → "Create work order" → `source: "sensor"` complaint (`ai.model: "utilities"`, forecast risk 1 → +10 priority).
- Forecast risk for new water/electricity complaints: 1 with an open anomaly in that ward, else capacity risk of the 24 h forecast peak.
- **LSTM finding:** plain LSTM on simulated data MAPE 5.79 % vs 3-week seasonal 5.30 % (simulated data is periodic + random noise, so averaging is near-optimal). Changed to a hybrid (seasonal base + LSTM correction) and the backend only uses the LSTM if models.json shows it beats seasonal. Real meter data (weather, festivals) is where the LSTM should help.
- Dependencies: `scikit-learn` added; `httpx` moved from dev to runtime (push already needed it). Sensor CSV and `.pt` not committed.
- Verified live: normal send → 0 suggestions; `leak --ward 12` → suggestion on water officer queue; `leak --ward 7` while the page was open → live toast + sensor turned "Anomaly"; work order created and opened.

### 2026-10-05 — Municipal Phase 7 (escalation, ward & mayor views)
- Branches `backend/phase7-escalation` and `dashboard/phase7-overviews`.
- Escalation Agent = scheduler job (every 5 min, before auto-close): open + `sla_due_at` passed + level < 2 → level +1, new deadline +24 h (`escalation_extra_hours`), `escalated` timeline event, WS `complaint.escalated`. First miss stored in `sla_breached_at` (migration 0008) = SLA breach count.
- Manual: officer escalates 0→1, ward rep →2 (reason required); ward rep / mayor "Remind department" (max 1/hour, staff-only `reminder` event, WS `complaint.reminder` toast for officers).
- Summaries computed in Python from a few columns (same on SQLite / Postgres; fine for prototype size). Resolution rate excludes merged + rejected.
- Public stats: no login, totals only. Dashboard page `/stats`, linked from login. Friend's "City Stats" tab uses the same endpoint.
- `python -m app.seed --history`: 400 past complaints over 8 months; slow wards keep a stuck backlog at mayor level, so the heatmap shows 65–100 %.
- Verified live: startup escalated 25 overdue demo complaints; a ward-12 complaint made overdue reached the ward rep inbox ~200 s later with KPIs updating live; ward rep reminded (2nd reminder blocked) and escalated to mayor; mayor overview shows 20 ward circles, ranking, final escalations; `/stats` fits 375 px.
- Known: staff dashboard sidebar is fixed-width (desktop-first); phones only for `/stats`. Officer reminder toast covered by code, not live-tested with two sessions.

### 2026-10-05 — Municipal Phase 6 (announcements)
- Branches `backend/phase6-announcements` and `dashboard/phase6-announcements`.
- Table `announcements` (migration 0007). Scope rules: officer → own department, ward rep → own ward, city-wide → mayor/admin.
- Gemini drafts from a rough note + translates EN→MR/HI (without key: note used as-is, translations null).
- Important/emergency → Expo push per citizen language to covered wards (batches of 100). Auto-reply timeline event for complaints in `linked_categories`.
- One dashboard page for officer / ward rep / mayor (`/…/announcements`), write or AI-draft mode, publish drafts.
- Tests now use bcrypt cost 4 → suite 35 s (was 5.5 min). 129 tests.
- Verified live: officer posted to ward 12 with auto-reply link; AI draft → publish; ward-12 citizen feed shows only ward 12; "no water" complaint got the auto-reply. Note: photo category (YOLO) beats text, so the analyze hint depends on a matching photo.

### 2026-10-05 — Live photo rules (Phase 5b)
- Branches `backend/phase5b-live-photos` and `dashboard/phase5b-live-photos`.
- `app/services/live_photo.py`: reads EXIF GPS + capture time (Pillow), else app-reported GPS/accuracy/time; rules in API.md §5.6. Result stored as `photo_check`; EXIF stripped before saving.
- `REQUIRE_LIVE_PHOTOS=false` in dev (record only) / `true` in production (`400 PHOTO_NOT_LIVE`).
- Geotag at the complaint location now counts as "same place" for repair verification (scene matching only as fallback).
- Dashboard proof upload: `capture="environment"` (phone camera), browser GPS + file time sent; badges show the check. Geolocation needs HTTPS in deployment.
- Verified live in production mode: gallery/old photo → 400, photo GPS 2 km off → 400, live photo → 201; officer proof 2 km away → 400, at the spot (15 m) → accepted.
- **Citizen app must**: camera only (`launchCameraAsync({exif:true})`), send `captured_at`, `location_accuracy_m`, `capture_source="camera"`.

### 2026-10-02 — Municipal Phase 5 (proof & feedback)
- Branches `backend/phase5-proof` and `dashboard/phase5-proof`.
- Verification order: identical photo → YOLO (problem seen before gone after) → Gemini before/after → "not checked" (resolve; citizen's confirmation is the check). `proof.ai_verified` = true / false / null.
- **Gap found in live testing:** YOLO "verified" a repair using an unrelated bus photo. Added `app/agents/scene.py` (ORB + RANSAC): same place ≈ 390 matches, different ≈ 0–7; threshold 25. Different place → downgraded to "not checked".
- **Placeholder limitation:** pothole model marks mountains as pothole (49 %) → blocked a simulated genuine repair. Fix = train with sky/hill negatives (ML.md). Not worked around in code.
- `shared/constants.json`: `reopened → in_progress` allowed (officer still assigned). Needs friend's approval.
- Scheduler (`app/services/scheduler.py`) runs auto-close every 5 min in the API process; Phase 7 escalation will join it.

### 2026-10-02 — Phase 4b (local YOLO vision)
- Branch `backend/phase4b-vision` (contains backend + dashboard + docs; built on `dashboard/phase4-ai`).
- New LangGraph node `detect` before `analyze`. Models from `ml/vision/models.json` (labels → categories, SHA-256 checked, auto-download to `municipal/backend/models/`, preloaded at startup). Ultralytics/torch are optional (`requirements-ml.txt`, CPU wheels).
- Placeholder: peterhdd/pothole-detection-yolov8 (Apache-2.0, class "0" = pothole) + YOLOv8n COCO for dog/cow/horse/sheep → stray_animals.
- Verified live: real pothole photo with description "please fix this" → pothole, 3 boxes drawn on dashboard, ~0.15–0.3 s per photo on CPU after warm-up. **False positive seen** (mountains marked as pothole 74 %) — motivates training our own model.
- docs/ML.md = training guide (classes, datasets, labelling, Colab, deploy, metrics); `ml/vision/train.py`.

### 2026-10-02 — Municipal Phase 4 (AI triage)
- Branches `backend/phase4-ai` and `dashboard/phase4-ai`.
- Gemini (`gemini-2.5-flash`, `gemini-embedding-001`, both set in `.env`) returns category, severity, summary, objects, sensitive-location flag as JSON. **Not yet tested with a real key** — only with a faked Gemini in tests and the keyword fallback live.
- Priority = severity + boosts (duplicates, sensitive place, SLA waiting, forecast) — Architecture §5.2 updated (replaces the weighted-sum draft).
- Duplicates: same category, open, ≤ 50 m, last 30 days, cosine ≥ 0.6 when both have embeddings. Duplicate becomes `merged`, original gains +5 priority per report; merged reporters can view the original and get its pushes (message uses the original reporter's language).
- Merged reports are hidden from the default staff queue (`status=merged` shows them).
- Verified live (keyword fallback): "khadda near school" → pothole, priority 75; second report 15 m away → merged, original 80 with 2 reports; dashboard shows AI card, duplicates, merged banner.

### 2026-10-02 — Municipal Phase 3 (real-time)
- Branches `backend/phase3-realtime` and `dashboard/phase3-live`.
- **Push uses the Expo push service** (Expo push tokens), not raw FCM — works in Expo Go, no Firebase project needed. API.md 0.1.3. `PUSH_ENABLED=false` logs instead of sending.
- WebSocket hub is in-process (single backend worker). Multiple workers would need Redis pub/sub.
- Bug found in browser testing: events published from `async` routes (complaint submit) were silently dropped — asyncio tasks were garbage-collected. Fixed by holding task references.
- Bug found: app log lines (dev OTP, push) never printed — added `logging.basicConfig` in `app/main.py`.
- Verified: dashboard shows Live, new complaint appears with toast without refresh, Reconnecting when backend stops and Live again after restart, push message built in the citizen's language.

### 2026-10-02 — Municipal Phase 2 (complaints)
- Branches `backend/phase2-complaints` and `dashboard/phase2-queue` (built on top of the backend branch).
- Backend reads enums/SLA/transitions from `shared/constants.json`; dashboard imports the same file (Vite `server.fs.allow`).
- Ward of a complaint = nearest ward centre point (sample coordinates in `app/seed.py`) — stand-in for real ward polygons.
- Priority is a fixed 50 until Phase 4 AI; demo seed sets varied scores to show sorting.
- Staff `comment` events are internal — hidden from the citizen timeline (API.md 0.1.2).
- `resolved` only via proof upload (Phase 5); staff cannot set closed/reopened/merged.
- Verified in browser with a real photo upload: queue → detail → assign → start work → comment; ward rep sees only Ward 12 and can only comment.
- Detail page is lazy-loaded (keeps Leaflet out of the main bundle).

### 2026-10-02 — Municipal Phase 1 (auth)
- Branches `backend/phase1-auth` (backend) and `dashboard/phase1-login` (dashboard, built on top of the backend branch).
- PyJWT + bcrypt instead of python-jose + passlib (passlib breaks with current bcrypt). Rules/Architecture updated.
- API.md 0.1.1: added `GET /wards`, OTP/login error codes, `type` claim in JWT. **Needs friend's approval.**
- Local Postgres moved to host port **5433** (5432 was taken by another project's container on Paras's PC).
- Dev logins: staff usernames in `municipal/backend/README.md`, password = `SEED_STAFF_PASSWORD`; citizen OTP = `DEV_OTP`.
- Verified in browser: wrong password error, officer → `/officer`, officer blocked from `/mayor`, reload keeps session, sign out, ward rep sees "Ward 12 · Rajarampuri", expired access token refreshed silently.
- Tokens are kept in localStorage (fine for the prototype; production would use httpOnly cookies).

### 2026-10-02 — Municipal Phase 0
- Backend skeleton on branch `backend/phase0-setup`; dashboard skeleton on `dashboard/phase0-setup`.
- `docker-compose.yml` at repo root runs PostgreSQL 16 (`docker compose up -d db`). Backend also runs without DB; `/health` reports `database: unavailable`.
- Verified: dashboard on :5173 reaches backend on :8000 (CORS ok), tests + lint pass.
- Dashboard lint uses **oxlint** (Vite template default) instead of ESLint.

### 2026-10-02 — Repo initialised
- Created folder structure, planning docs (PRD, Architecture, API, Rules, Phases, Design, Memory), `shared/constants.json`, bridge JSON schema, CODEOWNERS template, `.gitignore`.
- Copied mockups and project PDF into `docs/assets/`.
