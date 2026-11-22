# Deploying MyCityAI (Google Cloud, one VM)

Puts the municipal dashboard, the citizen web app and the backend (with the AI models) on one
Google Cloud VM with HTTPS, and builds the Android app (APK) that talks to it.

```
 phone (APK) ─┐                       ┌── web (Caddy) ── HTTPS, dashboard, citizen web app
 browser ─────┼── https://<host> ──► VM ── backend (FastAPI + YOLO + LSTM + embeddings)
              │                       └── db (PostgreSQL 16, not reachable from outside)
```

| Address | What |
|---|---|
| `https://<IP-with-dashes>.sslip.io` | Municipal dashboard (staff) |
| `https://app.<IP-with-dashes>.sslip.io` | Citizen app in the browser |
| `https://<host>/api/v1/health` | Backend health check |

[sslip.io](https://sslip.io) maps a name like `34-93-12-7.sslip.io` to the IP `34.93.12.7`, so no
domain has to be bought; Caddy gets a free Let's Encrypt certificate for it automatically.

**Cost:** an `e2-medium` VM (2 vCPU, 4 GB) is about US $25–30 a month — covered by Google Cloud's
$300 free trial for new accounts (90 days). Stop the VM when not demoing to save credit.

Files: [`deploy/`](../deploy) — `backend.Dockerfile`, `web.Dockerfile`, `Caddyfile`,
`docker-compose.prod.yml`, `.env.example`, `make-env.sh`, `pack.ps1`.

---

## 1. Create the VM (you, in the Google Cloud console)

1. Sign in at <https://console.cloud.google.com>, start the free trial, create a project
   (e.g. `mycityai`).
2. **Compute Engine → VM instances → Create instance**
   - Name `mycityai`, region `asia-south1 (Mumbai)`
   - Machine type **e2-medium**
   - Boot disk: **Ubuntu 24.04 LTS**, **30 GB** balanced disk
   - Firewall: tick **Allow HTTP traffic** and **Allow HTTPS traffic**
3. **VPC network → IP addresses**: on the VM's external address choose **Promote to static**
   (otherwise the IP — and so the web address — changes after a stop/start).
4. Open the VM with the **SSH** button and install Docker:

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
# 2 GB swap: building the images and loading the AI models needs more than 4 GB RAM at peaks
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile \
  && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## 2. Commit everything on your PC

`pack.ps1` packs the **last commit**, so commit first (`git status` must be clean).

## 3. Pack and upload (on your PC)

```powershell
powershell -ExecutionPolicy Bypass -File deploy\pack.ps1 -WithData
```

`-WithData` also packs your local database and complaint photos (leave it out for an empty
system). Upload the files in `deploy\out` with the SSH window's **⚙ → Upload file** button
(one file at a time), or with `gcloud compute scp deploy\out\* mycityai:~ --zone asia-south1-a`.

## 4. Start it (in the VM's SSH window)

```bash
mkdir -p ~/mycityai && tar -xf ~/mycityai.tar -C ~/mycityai && tar -xf ~/models.tar -C ~/mycityai
cd ~/mycityai
sh deploy/make-env.sh        # writes deploy/.env with random secrets, prints the addresses + staff password
alias dc='docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env'
dc up -d --build             # first build takes ~10 minutes
dc exec backend python -m app.seed    # wards + staff logins
```

**Write down the staff password** that `make-env.sh` printed (it is also in `deploy/.env`).

### 4b. Only if you packed with `-WithData`

```bash
dc cp ~/db.dump db:/tmp/db.dump
dc exec db pg_restore -U mycity -d mycity_municipal --clean --if-exists /tmp/db.dump
dc exec -T backend tar -xf - -C /data/media < ~/media.tar
dc exec backend python -m app.seed --reset-staff-passwords   # local passwords → server password
dc restart backend
```

## 5. Check

- Open `https://<host>/api/v1/health` → `"status": "ok"`. (The first visit may take a minute
  while Caddy gets the certificate.)
- Open `https://<host>` and log in as `mayor` / the staff password.
- Open `https://app.<host>` on a phone, log in with any 10-digit number and OTP **123456**.

Logs: `dc logs -f backend` · Status: `dc ps` · Stop: `dc down` (data is kept in volumes).

## 6. Android app (APK)

On your PC, in `citizen-app/`:

1. In `eas.json` replace `REPLACE-WITH-PUBLIC-HOST` (both places) with your host,
   e.g. `https://34-93-12-7.sslip.io/api/v1`.
2. Create a free account at <https://expo.dev>, then:

```powershell
npm install -g eas-cli
```
```powershell
eas login
```
```powershell
eas init
```
```powershell
eas build -p android --profile preview
```

`eas init` links the app to your Expo account (adds `extra.eas.projectId` to `app.json` — commit
it). The build runs on Expo's servers (free tier, ~15 min); at the end it shows a link + QR code
to download the `.apk`. On the phone allow **Install unknown apps** for the browser.

**Push notifications in the APK** need Firebase (FCM) credentials uploaded to Expo
(`eas credentials` → Android → *Google Service Account / FCM V1*). Without them the app works
fully — only push messages are skipped; status changes still show in the Notifications tab.

## 7. Records, time and backups (do once — needed for audit)

These cover the CERT-In 2022 directions and the audit points in [Compliance.md](Compliance.md).

```bash
# Server clock synced to India's official time (NPL) — log times must be exact (CERT-In)
sudo apt-get install -y chrony
echo "server time.nplindia.org iburst" | sudo tee /etc/chrony/sources.d/npl.sources
sudo systemctl restart chrony && chronyc sources

# Daily backup at 02:15 UTC of the database + complaint photos, 30 days kept on the VM
mkdir -p ~/backups
(crontab -l 2>/dev/null; echo "15 2 * * * sh $HOME/mycityai/deploy/backup.sh >> $HOME/backups/backup.log 2>&1") | crontab -
sh deploy/backup.sh        # run once now to test
```

- **Region:** keep the VM, disk and any backup bucket in `asia-south1` (Mumbai) so all data stays in India.
- **Off-VM copy:** create a Cloud Storage bucket in `asia-south1` and put `BACKUP_BUCKET=gs://<name>` in `deploy/.env`; the script then uploads every backup.
- **Logs ≥ 180 days:** the audit trail lives in the database and is never deleted. Docker's own logs rotate; the audit trail is the record.
- **Auditor login:** `auditor` (read-only) — give its password only to the Local Fund Audit team.

## Updating after code changes

Commit → `deploy\pack.ps1` (without `-WithData`) → upload `mycityai.tar` →

```bash
cd ~/mycityai && tar -xf ~/mycityai.tar && dc up -d --build
```

## Security notes for the demo

- `APP_ENV=development` keeps the fixed OTP `123456` so the examiner can log in as a citizen
  without SMS. **Anyone who knows it can log in as a citizen.** A real launch needs an SMS
  provider and `APP_ENV=production` (random OTPs).
- Secrets live only in `deploy/.env` on the VM (git-ignored). The database has no public port.
- `REQUIRE_LIVE_PHOTOS=false` lets gallery photos through; set `true` for real use.
- `DEMO_ANY_LOCATION=true` (in `deploy/.env`) accepts complaints from outside the city limits and
  files them under the nearest ward — only so the app can be shown away from Kagal (e.g. at the
  college). **Set it to `false` for real use**, then `dc up -d backend`.

## Civic photo check (CLIP)

When the photo models find nothing, the backend asks CLIP (offline, on the VM) whether the photo
shows a civic problem at all — a certificate, selfie or screenshot is flagged for the officer.
The model (~600 MB) downloads once into the `model-cache` volume; the backend then needs ~0.6 GB
more RAM and ~30 s longer to start. Turn it off with `SCENE_CHECK_ENABLED=false` in `deploy/.env`.

## Demo settings (police)

In `deploy/police.env`, then `dc up -d police`:

| Setting | Demo value | What it does |
|---|---|---|
| `ANALYTICS_FPS` | `1` | How often the AI looks at each camera (CPU cost) |
| `DISPLAY_FPS` | `8` (default) | Live view frame rate, only while someone watches; lower it if the VM is slow |
| `ACCIDENT_CAMERAS` | `CAM-04` | Cameras where the accident model runs |

**Test with your own video:** log in as `supervisor` → Live cameras → *Choose video* (≤ 80 MB).
It runs as camera `DEMO` through the same models; its alerts never go into the municipal
statistics. *Remove demo video* stops it and deletes the file.

**Updating over a weak connection:** if the SSH window drops during `dc up -d --build`, the build
may stop. Run it in the background instead and check the log:
`nohup sudo docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build > ~/build.log 2>&1 &`
- What the municipal body itself must do (resolutions, officers, privacy, CERT-In contact): [Compliance.md](Compliance.md).
