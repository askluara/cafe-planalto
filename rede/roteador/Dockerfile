FROM alpine:3.22
RUN apk add --no-cache iproute2 iproute2-tc net-snmp
COPY snmpd.conf /etc/snmp/snmpd.conf
COPY snmpd-matriz.conf /etc/snmp/snmpd-matriz.conf
COPY --chmod=755 iniciar.sh /usr/local/bin/iniciar-roteador
