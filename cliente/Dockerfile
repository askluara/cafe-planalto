FROM grafana/k6:0.57.0 AS upstream
FROM alpine:3.22
RUN apk add --no-cache bind-tools curl iproute2
COPY --from=upstream /usr/bin/k6 /usr/local/bin/k6
CMD ["sh", "-c", "until ip route get 172.20.10.10 | grep -q 'dev eth1'; do sleep 1; done; exec k6 run /lab/carga.js"]
