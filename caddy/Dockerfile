# syntax=docker/dockerfile:1.7
FROM caddy:2.11.9-builder@sha256:409a9e515de42fb07fda78ac23b0c37f75d6a039858c399cad3de5c1c97eeeeb AS builder
ENV XCADDY_SKIP_CLEANUP=1
RUN xcaddy build v2.11.9 --with github.com/mholt/caddy-ratelimit@v0.1.0 \
    && BUILD_DIR="$(ls -d /tmp/buildenv_* | head -n1)" \
    && cd "$BUILD_DIR" \
    && go get github.com/klauspost/compress@v1.20.2 golang.org/x/net@v0.64.0 \
    && go mod tidy \
    && CGO_ENABLED=0 go build -o /usr/bin/caddy

FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
RUN apk update && apk upgrade --no-cache && apk add --no-cache wget \
    && adduser -D -H -u 10001 caddyuser \
    && setcap cap_net_bind_service=+ep /usr/bin/caddy || true
COPY Caddyfile /etc/caddy/Caddyfile
USER 10001
