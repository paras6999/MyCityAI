# Compliance — MyCityAI for a Municipal Corporation / Nagar Parishad

What the law asks of a civic complaint system run by a Maharashtra urban local body (ULB), what
MyCityAI already does about it, and what the **municipal body itself** has to do. Software alone
cannot make a deployment legal: several items below are decisions, notifications or contracts that
only the Corporation / Council can make.

> Not legal advice. Prepared by the project team from the Acts and official sources listed at the
> end; the ULB's legal section should confirm before go-live. Status as of 19 Nov 2026.

Legend: ✅ built · 🟡 partly / configurable · 🏛️ ULB must do it · ⏳ planned

---

## 1. Who decides what — administrative hierarchy

| Requirement | Source | MyCityAI |
|---|---|---|
| Executive power over staff lies with the Commissioner (corporation) / Chief Officer (council); elected members act through resolutions, not by directing staff | MMC Act 1949 s.67(3); Municipal Councils Act 1965 s.77 (President's "control, direction and supervision" removed in 2018) | ✅ Only `officer` → `dept_head` → `admin` act on complaints. Corporators (`ward_rep`) and the mayor / nagaradhyaksha see and add follow-up notes; every action is refused with `403` (API.md §2.1) |
| Escalation follows the administration | DMA grievance notification 27 Jun 2024 (escalation matrix by ULB and complaint type) | ✅ Officer → Head of Department → Commissioner / Chief Officer, automatic on missed deadline |
| | | 🏛️ Approve the escalation matrix and the deadlines per complaint type (General Body / Standing Committee resolution or CO order) |

## 2. Right to Public Services Act 2015 (RTS) and grievance timelines

| Requirement | Source | MyCityAI |
|---|---|---|
| Each service has a notified time limit, a **Designated Officer**, a **First** and **Second Appellate Authority** | RTS Act s.3, s.9 | ✅ Deadline (SLA) per complaint type, configurable (`shared/constants.json`) · Designated Officer = assigned `officer` · First appeal decided by `dept_head` · ⏳ Second appeal to `admin` (today the head decides; if no head, the admin) |
| Acknowledge every application with a number and date | RTS Act; DMA 2024 | ✅ Every complaint gets a unique number (`KMC-2026-01302`) and time stamp, shown to the citizen with its status timeline |
| First appeal within 30 days of rejection or missed deadline; second appeal within 30 days of the first order | RTS Act s.9 | 🟡 Citizen appeal window is configurable (`APPEAL_DAYS`, default 7) → 🏛️ **set to 30 for RTS-notified services** · ⏳ second-appeal button in the app |
| Penalty on the Designated Officer for delay without reason (₹500–5,000) | RTS Act s.10 | ✅ Evidence for it: deadline, breach time, every action with who/when (timeline + audit trail), officer-wise rejection and overturn statistics. The penalty itself is the appellate authority's decision |
| Reasoned orders | RTS / natural justice | ✅ Rejecting needs a written reason; appeal decisions need a note; closing needs a proof photo checked by AI and the citizen's rating |

🏛️ **ULB to do:** notify which complaint types are RTS services and their time limits; name the Designated Officer and the two Appellate Authorities per department (a CO order is enough); register on Aaple Sarkar if required.

## 3. Audit — Local Fund Audit Act 1930, CAG, internal audit

| Requirement | Source | MyCityAI |
|---|---|---|
| The auditor may call for **any record** and anyone's explanation | Maharashtra Local Fund Audit Act 1930 | ✅ Read-only **`auditor`** login: all complaints, timelines, proofs, department/ward statistics, the full audit trail. Cannot change anything (`403`) |
| A reliable record of who did what, when | Audit practice; RTS accountability | ✅ **Audit trail** (API.md §6.15): every sign-in, staff action, complaint view and refused attempt with user, role, time, IP. **Append-only:** the database refuses `UPDATE` / `DELETE`; every row carries the SHA-256 of the previous row, so the **Verify integrity** button detects any change. CSV export with hashes for offline checking |
| Complaint history cannot be rewritten | — | ✅ Complaint timeline events are only ever added; status changes go through allowed transitions only |
| Records exported for the audit para replies | — | ✅ Excel / PDF exports of queues, department and ward reports; audit-trail CSV |

🏛️ **ULB to do:** issue the `auditor` login to the Local Fund Audit team when they visit; keep the backups (§6) as municipal records.

## 4. Personal data — Digital Personal Data Protection Act 2023 and Rules 2025

The Rules were notified on 13 Nov 2025; most duties (notice, rights, breach reporting) apply from
**13 May 2027**. Building them in now avoids a rush later.

| Requirement | MyCityAI |
|---|---|
| Collect only what is needed | ✅ Mobile number (OTP login), optional name, the complaint, its location. No Aadhaar, bank details or contacts |
| Clear notice in English and the local language | ✅ Public **Privacy notice** at `/privacy` (English + Marathi) · ⏳ show it in the citizen app before the first login |
| Access by need only | ✅ Role-based scopes (officer: own department, corporator: own ward). Phone numbers are **masked** for all staff. Every view of a complaint is logged |
| Security safeguards | ✅ HTTPS, hashed passwords (bcrypt), account lockout after 5 wrong passwords (15 min), short-lived tokens, database not reachable from the internet, data in India (§5) |
| Breach: tell affected people and the Data Protection Board (detailed report within 72 h) | 🏛️ Incident procedure (§5) — the audit trail shows what was accessed |
| Rights: access, correction, erasure, grievance | 🟡 Citizens see and correct their data in the app (name, language, ward) · ⏳ "Close my account" (removes name and number, keeps the complaint as a municipal record) · 🏛️ name a Grievance Officer on the privacy notice |
| Retention | 🟡 Complaints are municipal records: kept as per the record-keeping rules (🏛️ confirm the period); personal fields can be removed on request |
| Photos of people | 🟡 Photos are of civic problems; staff are told not to publish them. ⏳ automatic blur of faces and number plates before photos are shown publicly. (Police system: never stores video/images, no face recognition — Rules.md) |

## 5. Cyber security — CERT-In Directions 2022, IT Act 2000

| Requirement | MyCityAI |
|---|---|
| Keep logs of all ICT systems for a rolling **180 days, within India** | ✅ Audit trail kept indefinitely in the database (never deleted) · ✅ hosted in Google Cloud **asia-south1 (Mumbai)** (Deploy.md) |
| Clocks synced to NIC / NPL time servers | ✅ Deploy.md §7 sets the VM clock to `time.nplindia.org` |
| Report cyber incidents to CERT-In within **6 hours** | 🏛️ Name a point of contact; incidents to `incident@cert-in.org.in`. Audit trail + backups give the evidence |
| Electronic records are legally valid | ✅ IT Act 2000 s.4 / s.7: records kept in original form, accessible, with origin, date and time — the audit trail and timeline do this |
| Security audit before go-live | 🏛️ Government websites are usually audited by a **CERT-In empanelled auditor** before hosting; get the certificate (VAPT) |
| Cloud for government data | 🏛️ Use a MeitY-empanelled cloud service (Google Cloud India regions are empanelled — confirm the current list) |

## 6. Records, backups and continuity

| Requirement | MyCityAI |
|---|---|
| Records preserved and recoverable | ✅ Daily database + photo backup with SHA-256 checksums, 30 days on the VM, optional copy to a Cloud Storage bucket in Mumbai (`deploy/backup.sh`) |
| Retention as per public-records rules | 🏛️ Confirm the retention class for complaint records (Maharashtra Public Records Act 2005 / municipal record rules); set the bucket's retention accordingly |

## 7. Transparency and language

| Requirement | MyCityAI |
|---|---|
| RTI Act 2005 s.4 — publish information proactively | ✅ Public statistics page (`/stats`): complaints, resolution rate, deadlines per ward and department; no personal data |
| Marathi is the official language of local bodies | ✅ Dashboard, app and notices in Marathi and English; citizens can also use Hindi |
| Accessible government websites (GIGW 3.0) | 🟡 Keyboard navigation, text contrast, labels · ⏳ formal accessibility check |

---

## Checklist for the Nagar Parishad / Corporation before go-live

1. 🏛️ General Body / Standing Committee resolution (or CO order) adopting MyCityAI for grievances, with the escalation matrix and time limits.
2. 🏛️ Order naming Designated Officers, First and Second Appellate Authorities per department (RTS).
3. 🏛️ Data-processing agreement with whoever runs the servers (the vendor / the college during a pilot): data stays in India, used only for this service, returned or deleted at the end.
4. 🏛️ Grievance Officer (personal data) named on the privacy notice.
5. 🏛️ CERT-In point of contact and an incident procedure (6-hour reporting).
6. 🏛️ Security audit (VAPT) by a CERT-In empanelled auditor; fix findings.
7. 🏛️ Confirm record-retention period; enable off-site backups.
8. 🏛️ Set `APP_ENV=production` (random OTPs by SMS — needs an SMS gateway with DLT registration), `REQUIRE_LIVE_PHOTOS=true`, `APPEAL_DAYS=30`.
9. 🏛️ Give the `auditor` login to the Local Fund Audit team; change all seeded passwords.

## Still to build (team)

| # | Item | Why |
|---|---|---|
| 1 | Second appeal (citizen → Commissioner / Chief Officer) | RTS s.9 |
| 2 | Privacy notice in the citizen app before first login; "Close my account" | DPDP Act (from May 2027) |
| 3 | Monthly RTS register export (received / disposed / pending / beyond time limit, per Designated Officer) | RTS reporting, audit paras |
| 4 | Automatic face and number-plate blur on public photos | Privacy |
| 5 | SMS OTP gateway (DLT) for production | Real citizen login |

## Sources
- Maharashtra Right to Public Services Act 2015 — [India Code](https://www.indiacode.nic.in/bitstream/123456789/19708/1/201531.pdf), [s.9](https://indiankanoon.org/doc/143361673/)
- Maharashtra Local Fund Audit Act 1930 — [India Code](https://www.indiacode.nic.in/bitstream/123456789/20058/1/the_maharashtra_local_fund_audit_act,1930.pdf), [Directorate](https://mahalfa.maharashtra.gov.in/)
- Maharashtra Municipal Corporations Act 1949 s.67(3) — [Indian Kanoon](https://indiankanoon.org/doc/34785794/)
- Maharashtra Municipal Councils Act 1965 — [India Code](https://www.indiacode.nic.in/bitstream/123456789/16073/3/maharashtra_municipa.pdf)
- DMA grievance redressal notification, 27 Jun 2024 — [ulbdataportal.in](https://ulbdataportal.in/uploads/F18.pdf)
- DPDP Rules 2025 — [overview](https://en.wikipedia.org/wiki/Digital_Personal_Data_Protection_Rules,_2025)
- CERT-In Directions, 28 Apr 2022 — [summary (Khaitan & Co)](https://khaitanco.com/sites/default/files/2022-04/Ergo_30042022.pdf)
