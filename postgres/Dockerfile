FROM golang:1.27-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS gosu
RUN GOBIN=/out CGO_ENABLED=0 go install github.com/tianon/gosu@1.19

FROM postgres:19.0-alpine@sha256:6b82e2d3451fb17269ec8993e3aaad8e02f8d729c8c207a0a3cb83a3e938b6b8
USER root
RUN apk update && apk upgrade --no-cache
COPY --from=gosu /out/gosu /usr/local/bin/gosu
RUN chmod 0755 /usr/local/bin/gosu && gosu nobody true
USER postgres
