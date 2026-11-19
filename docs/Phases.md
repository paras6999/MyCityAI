# Phases.md — Build Plan

Build in small phases. Each phase ends with something **working and demoable**. AI assistants: work only on the current phase (see [Memory.md](Memory.md) for where we are).

Owners: **P** = Paras (municipal backend + dashboard) · **F** = Friend (citizen app) · **Both**

---

## Phase 0 — Setup (Week 1)
- [ ] Both: read PRD, Architecture, API, Rules, Design
- [ ] Both: review & approve API.md v0.1 (change anything now, it's cheapest)
- [ ] P: add both GitHub usernames to `.github/CODEOWNERS`, enable branch protection on `main`
- [x] P: `municipal/backend` skeleton — FastAPI app, `/api/v1/health`, config from `.env`, error handler
- [x] P: PostgreSQL running (local or Docker), Alembic initialised
- [x] P: `municipal/dashboard` skeleton — Vite + React + TS + Tailwind, theme from Design.md
- [ ] F: `citizen-app` skeleton — Expo + expo-router + TS, tab layout (Report · My Complaints · Updates · Stats), theme, i18n setup
- [ ] F: `src/api/` client with mock mode and types copied from API.md

**Done when:** all three run locally; app shows empty tabs; dashboard shows a login page; `/health` returns OK.

## Phase 1 — Auth (Week 2)
- [x] P: users & wards tables, seed data (officers per department, ward reps, mayor, admin)
- [x] P: `/auth/otp/request`, `/auth/otp/verify` (dev OTP `123456`), `/auth/login`, `/auth/refresh`, `/auth/me`
- [x] P: `require_role()` dependency
- [x] P: dashboard login page + role-based routing (officer / ward / mayor layouts)
- [ ] F: phone + OTP screens, store token securely (expo-secure-store), ward selection, logout

**Done when:** citizen logs in on phone; officer/ward rep/mayor each land on their own dashboard layout.

## Phase 2 — Complaints core (Weeks 3–4)
- [x] P: complaint, timeline tables; media upload storage
- [x] P: `POST /citizen/complaints` (category from user or `other` for now), `GET /citizen/complaints`, detail, timeline
- [x] P: `GET /staff/complaints` with filters + role visibility, detail, `PATCH` status/assign with transition rules
- [x] P: dashboard officer queue table + complaint detail page (photo, map, timeline) + assign/status actions
- [ ] F: Report screen — camera/gallery, GPS, description, submit
- [ ] F: My Complaints list + Complaint Detail with timeline
- [ ] Both: switch app from mocks to real backend on same Wi-Fi

**Done when:** complaint submitted from phone appears on officer dashboard (after refresh); status changes show in app.

## Phase 3 — Real-time & notifications (Week 5)
- [x] P: WebSocket `/ws/dashboard` with role-scoped events
- [x] P: push sender (Expo push service) + `/auth/device-token`
- [x] P: dashboard live updates (new complaint appears without refresh, toast)
- [x] F: register Expo push token (`getExpoPushTokenAsync` → `POST /auth/device-token`), handle notification tap → open screen
- [x] F: pull-to-refresh, loading/empty/error states everywhere

**Done when:** officer sees new complaint instantly; citizen gets push on status change.

## Phase 4 — AI classification & priority (Weeks 6–7)
- [x] P: local YOLO detection step + model registry (`ml/vision/models.json`), free HF pothole placeholder
- [ ] ML: train `mycityai-yolov8s-v1` (pothole, road_crack, garbage_pile, overflowing_bin, construction_debris, fallen_tree, broken_streetlight, waterlogging, drain_overflow, open_manhole, water_leak) — see docs/ML.md
- [x] P: photo + text classification (Gemini; keyword fallback) — replaces Sentence-BERT for now
- [x] P: duplicate detection (embedding similarity + distance < 50 m) → `merged`
- [x] P: priority score + SLA calculation
- [x] P: `POST /citizen/complaints/analyze`
- [x] P: LangGraph orchestrator wiring these steps; safe fallbacks if AI fails
- [ ] F: show AI category, confidence and duplicate warning before submit
- [x] P: dashboard shows priority badge, AI summary, duplicate count; queue sorted by priority

**Done when:** pothole photo is auto-classified to Roads with priority; second nearby report is merged.

## Phase 5 — Resolution proof & feedback (Week 8)
- [x] P: `POST /staff/complaints/{id}/proof` + before/after AI verification
- [x] P: `POST /citizen/complaints/{id}/feedback`, auto-close after 72 h
- [x] P: dashboard proof upload UI with before/after view
- [ ] F: after-photo shown in app, Rate / Confirm / Reopen

**Done when:** officer can't resolve without verified photo; citizen can reopen.

## Phase 6 — Announcements (Week 9)
- [x] P: announcements CRUD with permission limits, ward targeting, recurrence
- [x] P: AI draft + translation (LLM), publish flow, push for `important`/`emergency`
- [x] P: auto-reply for complaints linked to active announcements
- [x] P: dashboard "Post announcement" (AI suggestions panel → later)
- [ ] F: Updates tab (ward feed, priority colours), language switch EN/मराठी/हिंदी, auto-reply message on Report screen

**Done when:** officer posts water delay → citizens in that ward get push in their language; "no water" complaint gets auto-reply.

## Phase 7 — Escalation, ward & mayor views (Weeks 10–11)
- [x] P: escalation agent (scheduler) + manual escalate/remind
- [x] P: summary endpoints (`/staff/summary*`)
- [x] P: ward rep dashboard (KPIs, escalation inbox, department table, category chart)
- [x] P: mayor dashboard (city KPIs, ward heatmap, department ranking)
- [x] P: public stats endpoint + public stats page
- [ ] F: City Stats tab

**Done when:** overdue complaint automatically appears in ward rep inbox, then mayor's.

## Phase 8 — Utilities agent (Week 12)
- [x] P / ML: simulated water & power sensor data generator
- [x] P / ML: LSTM demand forecast + Isolation Forest anomaly detection
- [x] P: anomalies → AI suggestions; forecast risk → priority score

**Done when:** simulated leak creates an anomaly suggestion on the water officer dashboard.

## Phase 9 — Police system (Weeks 13–14)
- [x] police/backend (:9000), separate DB `mycity_police`, roles operator / supervisor / admin
- [x] Live grid in police dashboard (MJPEG relayed from RAM, recording off) — MediaMTX/WebRTC left for real CCTV
- [x] YOLO video analytics with RAM buffer → text alerts → WebSocket (congestion, crowd; accident rule experimental/off; drills)
- [x] Evidence request → supervisor approval (four-eyes) → AES-GCM clip, 30-day expiry, audit log
- [x] Anonymizer + bridge client (HMAC) → municipal `/bridge/events`, `/bridge/stats`
- [x] P: municipal `/bridge/*` endpoints, road_closure → emergency announcement, infra_issue → complaint
- [x] P: Infrastructure insights page (hotspots, recommendations, work order)

**Done when:** accident on recorded video → police alert → road closure announcement reaches citizen app.

## Phase 9b — Photo model v1 (ML team, in parallel with Phase 9)
- [x] v0 trained on Kaggle (pothole + road_crack), deployed: test mAP@0.5 0.42 — **overfits** (train 0.96), see ml/README.md
- [ ] Collect & label data for all 11 classes (Roboflow Universe + Kolhapur photos), 300–500+ per class, 1,000+ potholes
- [ ] `build_dataset.py --name civic-v1 --zip` → train on Kaggle with small-data settings (freeze, augmentation)
- [ ] Narrow the train/test gap; report per-class mAP, confusion matrix, placeholder vs v0 vs v1
- [ ] Deploy v1 via ml/vision/models.json; share the `.pt` on the team Drive

**Done when:** v1 detects all 11 classes and its test mAP@0.5 is clearly above v0 with a smaller train/test gap.

## Phase 10 — Testing, evaluation, polish (Weeks 15–16)
- [ ] Model metrics: YOLO mAP/precision/recall, classifier F1, LSTM MAE/RMSE
- [ ] Simulation: manual routing vs agent routing time; duplicates prevented
- [ ] Usability test with 5–10 users
- [ ] Bug fixes, UI polish, README setup guide
- [ ] Android APK build (EAS), docker-compose demo, final report & presentation

## Future — Photo fraud protection (after the pilot starts)
Live-photo rules (API.md §5.6) already block gallery uploads, old photos, wrong GPS and office-made repair proofs when `REQUIRE_LIVE_PHOTOS=true`. Still open: a **live photo of a screen** (laptop/phone showing a fake or AI-made image) taken at the spot, and a **modified app** sending stored images with fake GPS. Officer repair proofs matter most.
- [ ] Screen-recapture score: moiré / pixel-grid peaks (FFT), visible bezel or glare, very short EXIF focus distance; small classifier trained on our own real vs screen photos (team photographs screens). **Flag, don't reject:** "⚠️ Possible screen photo" badge for staff review
- [ ] AI-image checks: read C2PA Content Credentials (signed camera photos, "made with AI" marks); AI-image detector as a warning only (not reliable enough to reject)
- [ ] Device integrity: Google Play Integrity (Android) / App Attest (iOS) so only the real, unmodified app can submit
- [ ] Stricter repair proof: 2 photos from different angles or a 3-second video, plus the existing same-place match, citizen confirmation and random ward-rep spot checks
- [ ] Count flagged proofs per officer in the officer accountability table

**Done when:** in a test with the team's own screen photos and AI images, most are flagged while real on-the-spot photos are not, and flagged photos show up on the dashboard.

---

## Parallel work map
| Week | Paras (backend + dashboard) | Friend (citizen app) |
|---|---|---|
| 1 | Backend + dashboard skeletons | App skeleton, mock API client |
| 2 | Auth APIs, dashboard login | OTP login screens |
| 3–4 | Complaint APIs, officer queue | Report + My Complaints (mocks → real) |
| 5 | WebSocket, FCM | Push notifications, states |
| 6–7 | AI classification, priority | AI preview + duplicate warning UI |
| 8 | Proof + feedback APIs | Rate / Reopen |
| 9 | Announcements + AI drafts | Updates tab + languages |
| 10–11 | Escalation, ward/mayor views | City Stats tab, polish |
| 12 | Utilities agent | App polish, offline handling |
| 13–14 | Bridge + insights (+ police) | Help with police dashboard |
| 15–16 | Evaluation, fixes | APK build, usability test |
