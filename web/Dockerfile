# Build context is the repository root (the web app imports the shared API client).
FROM node:22-alpine AS build
WORKDIR /repo
COPY packages/api-client/package.json packages/api-client/package-lock.json packages/api-client/
RUN cd packages/api-client && npm ci
COPY web/package.json web/package-lock.json web/
RUN cd web && npm ci
COPY packages/api-client packages/api-client
COPY web web
RUN cd web && npm run build

FROM caddy:2-alpine
COPY --from=build /repo/web/dist /srv
COPY deploy/caddy/Caddyfile /etc/caddy/Caddyfile
