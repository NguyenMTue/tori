FROM node:24-slim AS build
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN npm install --global pnpm@12.30.1 && pnpm install --frozen-lockfile
COPY index.html tsconfig.json vite.config.ts ./
COPY public public
COPY src src
RUN pnpm build

FROM caddy:2.11.9-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
