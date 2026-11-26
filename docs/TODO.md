# MyCityAI — To-Do (Nagar Parishad focus)

> Police system **paused** (kept on the server as a showcase, no new work). Full department-by-department
> automation table: `Plan/MyCityAI_Nagar_Parishad_Plan.pdf` (outside the repo). Every new endpoint goes
> into [API.md](API.md) for team approval before coding. Tick items as they are done.

## Phase 0 — Clean-up and decisions (this week)
- [ ] Set the simple demo password on the server (`deploy/set-password.sh`, after the police update finishes)
- [ ] Fix citizen app bug: complaint detail shows "Reported / Location / Department" twice
- [ ] Check RF-DETR results on Kaggle (`mycityai-rf-detr-small-v1`) and decide YOLO vs RF-DETR
- [ ] Open the pull request for `police/phase9-system` and merge into `main`
- [ ] Monthly Docker clean-up on the server (disk filled up once)
- [ ] Decide whether to stop the police service on the server to free CPU
- [ ] Update README / Memory.md: police paused, Nagar Parishad focus

## Phase 1 — Collect from Kagal and Shirala
- [ ] District PWD Schedule of Rates (Kolhapur, Sangli)
- [ ] Official RTS notified list with time limits and designated officers
- [ ] Financial sanction limits and quotation / e-tender thresholds for works
- [ ] One sample estimate and one sample work order (names removed)
- [ ] Department list with officer names and roles; field staff list
- [ ] Prabhag boundaries and road list for Shirala
- [ ] Which MahaULB modules they use; Swachhata nodal officer
- [ ] Exact name and type of the Shirala council
- [ ] 3–5 years of past records for prediction (complaint registers, nala-cleaning and repair records, water supply and tanker logs, flood / tree-fall reports, MahaULB / Swachhata grievances)

## Phase 2 — Field Worker app (inside the existing Android app)
- [ ] API.md changes (worker role, my jobs, start/done with photos, officer verify) — approval
- [ ] Field worker role (later: contractor) — only assigned jobs
- [ ] Job list + map + directions; job detail with complaint photo and work-order info
- [ ] "Start work" before photo, "Work done" after photos — camera only, GPS + time
- [ ] Checks: within ~100 m, same-place photo match, too-fast completion flag
- [ ] Offline queue for photos
- [ ] Officer verify / reject on dashboard; citizen sees after photo when resolved
- [ ] Tests, new APK, short Marathi guide for field staff

## Phase 3 — Repair estimate and work-order draft (Public Works first)
- [ ] Schedule of Rates table (council editable; sample rates marked "sample")
- [ ] Repair-method rules for road damage
- [ ] Engineer measurement entry (L × W × D) and cost range
- [ ] Patch-vs-resurface check (same-road grouping)
- [ ] Work-order draft (number, scope, quantities × rates, contractor, time limit, conditions)
- [ ] Approval chain JE → Head → Chief Officer, tender-threshold warning
- [ ] Printable PDF in Marathi and English (council format)
- [ ] Budget dashboard: committed vs. spent by ward and department
- [ ] Later: drains, water leaks, streetlights

## Phase 4 — Legal accuracy and state-system links
- [ ] Official RTS time limits and designated officers per service
- [ ] Links to MahaULB, Aaple Sarkar, BPMS/Mahavastu, CRS
- [ ] Request MahaULB data access from DMA
- [ ] Explore Swachhata-MoHUA alignment
- [ ] Auto-prepared monthly report for the Chief Officer / DMA

## Phase 5 — Department modules (by priority)
- [ ] Sanitation: ghanta gadi GPS tracking, missed-pickup alerts, sweeper geo-attendance
- [ ] Drainage: pre-monsoon nala-cleaning checklist with photo proof
- [ ] Water: supply / water-cut alerts by ward, tanker request and tracking
- [ ] Electrical: streetlight asset register and repair proof
- [ ] Encroachment and illegal hoarding reports with map
- [ ] Tree census, plantation tracking, dangerous-tree reports
- [ ] Estate: hall and ground booking
- [ ] Council secretariat: resolution tracker linked to work orders
- [ ] Public health: stagnant water reports, fogging proof

## Phase 6 — Citizen reach and AI
- [ ] WhatsApp complaints in Marathi
- [ ] Better Marathi voice complaints
- [ ] Collect and label Kagal photos; retrain the photo model
- [ ] Monsoon hotspot prediction for roads and drains
- [ ] Bundle the CLIP model into the server image

## Phase 8 — Early Warning & Preparedness (future planning; start with monsoon)
Predict problems before they happen, per place, from that place's own past data and what is coming.
- [ ] Import and clean 3–5 years of council records; digitise paper registers
- [ ] Match past complaints with past weather and past festivals / events
- [ ] Future inputs: 7–14 day weather forecast, festival / event calendar, planned works, water storage and supply schedule
- [ ] Per-place model (prabhag / street / 250 m square × problem × week): likelihood + expected complaints
- [ ] Reasons shown with every prediction; "low confidence" where history is thin
- [ ] Suggested preventive actions learned from what worked before; editable playbook
- [ ] Suggestion → field-worker tasks with photo proof (one click)
- [ ] Weekly risk board for Chief Officer / heads; ward alerts to citizens
- [ ] Season-end check (predicted vs. actual); retrain each season
- [ ] Order: monsoon → summer water shortage → festivals

## Phase 7 — Pilot readiness (before real citizens' data)
- [ ] Strong passwords; real SMS OTP (`APP_ENV=production`)
- [ ] `DEMO_ANY_LOCATION=false`; `REQUIRE_LIVE_PHOTOS=true`
- [ ] Proper domain; Play Store release
- [ ] Licence fix: RF-DETR (Apache 2.0) or a YOLO licence
- [ ] Security audit (CERT-In empanelled auditor)
- [ ] Data-processing agreement with the council (DPDP Act)
- [ ] Staff training; nodal officer; monthly pilot review
- [ ] Work-completion certificate at the end of the pilot
