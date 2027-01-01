FROM cgr.dev/chainguard/redis:latest@sha256:3e9d04c56abac8129df9706e8541615c13ca5d3869c44e0199aee4855a729a17
USER root
COPY entrypoint.sh /usr/local/bin/redis-entrypoint.sh
RUN chmod 0755 /usr/local/bin/redis-entrypoint.sh
USER redis
ENTRYPOINT ["/usr/local/bin/redis-entrypoint.sh"]
