# syntax=docker/dockerfile:1.7
FROM caddy:2.11.9-builder@sha256:409a9e515de42fb07fda78ac23b0c37f75d6a039858c399cad3de5c1c97eeeeb AS builder
ENV XCADDY_SKIP_CLEANUP=1
RUN xcaddy build v2.11.9 --with github.com/mholt/caddy-ratelimit@v0.1.0 \
    && BUILD_DIR="$(ls -d /tmp/buildenv_* | head -n1)" \
    && cd "$BUILD_DIR" \
    && go get github.com/klauspost/compress@v1.20.2 golang.org/x/net@v0.64.0 \
        github.com/go-jose/go-jose/v3@v3.0.6-0.20261030183946-0e502b87c7aa \
        go.opentelemetry.io/otel@v1.48.0 \
        go.opentelemetry.io/otel/sdk@v1.48.0 \
        go.opentelemetry.io/otel/trace@v1.48.0 \
        go.opentelemetry.io/otel/sdk/log@v1.48.0 \
        go.opentelemetry.io/otel/exporters/otlp/otlplog/otlploggrpc@v0.24.0 \
        go.opentelemetry.io/otel/exporters/otlp/otlplog/otlploghttp@v0.24.0 \
        go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetricgrpc@v1.48.0 \
        go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetrichttp@v1.48.0 \
        go.opentelemetry.io/otel/exporters/otlp/otlptrace@v1.48.0 \
        go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracegrpc@v1.48.0 \
        go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp@v1.48.0 \
    && go mod tidy \
    && CGO_ENABLED=0 go build -o /usr/bin/caddy
RUN printf '%s\n' \
    'package main' \
    'import ("crypto/tls"; "fmt"; "net/http"; "os")' \
    'func main() {' \
    '  host := os.Getenv("PUBLIC_HOST")' \
    '  if host == "" { host = "localhost" }' \
    '  client := &http.Client{Transport: &http.Transport{TLSClientConfig: &tls.Config{InsecureSkipVerify: true, ServerName: host}}}' \
    '  req, err := http.NewRequest(http.MethodGet, "https://127.0.0.1/login", nil)' \
    '  if err != nil { os.Exit(1) }' \
    '  req.Host = host' \
    '  resp, err := client.Do(req)' \
    '  if err != nil { fmt.Fprintln(os.Stderr, err); os.Exit(1) }' \
    '  defer resp.Body.Close()' \
    '  if resp.StatusCode >= 400 { os.Exit(1) }' \
    '}' > /tmp/health.go \
    && CGO_ENABLED=0 go build -o /usr/bin/caddy-health /tmp/health.go \
    && mkdir -p /out/data/caddy /out/config/caddy \
    && chown -R 10001:10001 /out/data /out/config

FROM cgr.dev/chainguard/static:latest@sha256:9616212efb30553fb3426d2ce6dc82ff0c0199b209052683a76401331b654b80
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
COPY --from=builder /usr/bin/caddy-health /usr/bin/caddy-health
COPY --from=builder /out/data /data
COPY --from=builder /out/config /config
COPY Caddyfile /etc/caddy/Caddyfile
ENV HOME=/tmp \
    XDG_DATA_HOME=/data \
    XDG_CONFIG_HOME=/config
USER 10001
CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
