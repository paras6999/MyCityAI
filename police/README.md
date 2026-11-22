# 🚓 Police System (System 2) — built in Phase 9

Separate system: own backend (`:9000`), own database, own users, police network only.

| Folder | What |
|---|---|
| [`backend/`](backend/) | FastAPI: cameras, YOLO video analytics in RAM (vehicles/people + trained accident model), text alerts, evidence approval, road closures, hash-chained audit log, bridge client |
| [`dashboard/`](dashboard/) | React control room: live camera grid (full screen, "test with your own video"), alerts, evidence approvals, road closures, municipal bridge, audit log |

Privacy rules: live view only · frames analysed in RAM · text-only alerts · clips saved only after a second person (supervisor) approves — encrypted, deleted after 30 days · every access audit-logged · no face recognition, no number plates · only anonymised text events go to the municipal bridge.

See [Architecture.md §5.4](../docs/Architecture.md), [API.md §11–12](../docs/API.md#11-bridge-api-police--municipal) and [Deploy.md](../docs/Deploy.md#demo-settings-police).
