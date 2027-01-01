# syntax=docker/dockerfile:1.7
FROM cgr.dev/chainguard/node:latest-dev@sha256:f8dbf15b171ea2c0f61644c96c88495a2156d8a99f3934c6e74354ede6822733 AS deps
USER root
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci || npm install

FROM cgr.dev/chainguard/node:latest-dev@sha256:f8dbf15b171ea2c0f61644c96c88495a2156d8a99f3934c6e74354ede6822733 AS builder
USER root
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM cgr.dev/chainguard/node:latest@sha256:4eef2a4d269ab7542d602502fc2ddbbf654f0a4420ece4f09795378bd83ef76f AS runner
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=builder /app/public ./public
COPY --from=builder /app/content ./content
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
USER 10001
EXPOSE 3000
ENTRYPOINT []
HEALTHCHECK --interval=10s --timeout=5s --retries=8 CMD ["node", "-e", "fetch('http://127.0.0.1:3000/login').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"]
CMD ["node", "server.js"]
