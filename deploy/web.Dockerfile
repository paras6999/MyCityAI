# Caddy web server: HTTPS (free Let's Encrypt certificate), the municipal dashboard, the citizen
# app for the browser, and the backend behind /api, /ws and /media. Build context = repo root.
FROM node:22-alpine AS dashboard
# slow / flaky connections: retry downloads instead of failing the build
ENV npm_config_fetch_retries=5 npm_config_fetch_retry_maxtimeout=120000 npm_config_fetch_timeout=600000
ARG PUBLIC_HOST
WORKDIR /repo/municipal/dashboard
COPY municipal/dashboard/package.json municipal/dashboard/package-lock.json ./
RUN npm ci
COPY shared /repo/shared
COPY municipal/dashboard ./
RUN VITE_API_URL=https://${PUBLIC_HOST}/api/v1 npm run build && mv dist dist-main  && VITE_API_URL=https://gadhinglaj.${PUBLIC_HOST}/api/v1 npm run build && mv dist dist-gdj  && mv dist-main dist

FROM node:22-alpine AS citizen
ENV npm_config_fetch_retries=5 npm_config_fetch_retry_maxtimeout=120000 npm_config_fetch_timeout=600000
ARG PUBLIC_HOST
# Name shown at the top of the citizen app (the APK gets it from citizen-app/eas.json)
ARG CITY_NAME=Kagal
WORKDIR /repo/citizen-app
COPY citizen-app/package.json citizen-app/package-lock.json ./
RUN npm ci
COPY citizen-app ./
RUN EXPO_PUBLIC_API_URL=https://${PUBLIC_HOST}/api/v1 EXPO_PUBLIC_CITY_NAME=${CITY_NAME} npx expo export --platform web --output-dir dist  && EXPO_PUBLIC_API_URL=https://gadhinglaj.${PUBLIC_HOST}/api/v1 EXPO_PUBLIC_CITY_NAME=Gadhinglaj npx expo export --platform web --output-dir dist-gdj

FROM node:22-alpine AS police
ENV npm_config_fetch_retries=5 npm_config_fetch_retry_maxtimeout=120000 npm_config_fetch_timeout=600000
ARG PUBLIC_HOST
WORKDIR /repo/police/dashboard
COPY police/dashboard/package.json police/dashboard/package-lock.json ./
RUN npm ci
COPY police/dashboard ./
RUN VITE_API_URL=https://police.${PUBLIC_HOST}/api/v1 npm run build

FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=dashboard /repo/municipal/dashboard/dist /srv/dashboard
COPY --from=citizen /repo/citizen-app/dist /srv/citizen
COPY --from=dashboard /repo/municipal/dashboard/dist-gdj /srv/dashboard-gdj
COPY --from=citizen /repo/citizen-app/dist-gdj /srv/citizen-gdj
COPY --from=police /repo/police/dashboard/dist /srv/police
