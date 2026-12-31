FROM golang:1.27-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS gosu
RUN GOBIN=/out CGO_ENABLED=0 go install github.com/tianon/gosu@1.19

FROM postgres:16.12-alpine@sha256:97ff59a4e30e08d1c11bdcd9455e7832368c0572b576c9092cde2df4ae5552a3
USER root
RUN apk update && apk upgrade --no-cache
COPY --from=gosu /out/gosu /usr/local/bin/gosu
RUN chmod 0755 /usr/local/bin/gosu && gosu nobody true
USER postgres
