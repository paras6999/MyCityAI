# police/dashboard — Police control room (Phase 9)

React + Vite on port 5174, dark theme (Design.md §2.7). Talks only to the police backend (`VITE_API_URL`, default `http://localhost:9000/api/v1`).

```powershell
cd police\dashboard
npm install
npm run dev      # http://localhost:5174
```
Pages: live cameras, alerts, evidence, road closures, municipal bridge (supervisor/admin), audit log (supervisor/admin).
