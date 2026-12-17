FROM coredns/coredns:1.12.1 AS upstream
FROM alpine:3.22
COPY --from=upstream /coredns /usr/local/bin/coredns
CMD ["coredns", "-conf", "/etc/coredns/Corefile"]
