# Caddy web server: HTTPS (free Let's Encrypt certificate), the municipal dashboard, the citizen
# app for the browser, and the backend behind /api, /ws and /media. Build context = repo root.
FROM node:22-alpine AS dashboard
ARG PUBLIC_HOST
WORKDIR /repo/municipal/dashboard
COPY municipal/dashboard/package.json municipal/dashboard/package-lock.json ./
RUN npm ci
COPY shared /repo/shared
COPY municipal/dashboard ./
RUN VITE_API_URL=https://${PUBLIC_HOST}/api/v1 npm run build

FROM node:22-alpine AS citizen
ARG PUBLIC_HOST
WORKDIR /repo/citizen-app
COPY citizen-app/package.json citizen-app/package-lock.json ./
RUN npm ci
COPY citizen-app ./
RUN EXPO_PUBLIC_API_URL=https://${PUBLIC_HOST}/api/v1 npx expo export --platform web --output-dir dist

FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=dashboard /repo/municipal/dashboard/dist /srv/dashboard
COPY --from=citizen /repo/citizen-app/dist /srv/citizen
