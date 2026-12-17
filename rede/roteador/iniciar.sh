#!/bin/sh
set -eu

case "${1:-}" in
    matriz)
        until ip link show eth1 >/dev/null 2>&1 &&
              ip link show eth2 >/dev/null 2>&1 &&
              ip link show eth3 >/dev/null 2>&1; do sleep 1; done
        ip addr replace 10.0.0.1/30 dev eth1
        ip addr replace 172.20.10.1/24 dev eth2
        ip addr replace 172.20.99.1/24 dev eth3
        ip route replace 172.20.20.0/24 via 10.0.0.2
        config=/etc/snmp/snmpd-matriz.conf
        ;;
    filial)
        until ip link show eth1 >/dev/null 2>&1 &&
              ip link show eth2 >/dev/null 2>&1; do sleep 1; done
        ip addr replace 10.0.0.2/30 dev eth1
        ip addr replace 172.20.20.1/24 dev eth2
        ip route replace 172.20.10.0/24 via 10.0.0.1
        ip route replace 172.20.99.0/24 via 10.0.0.1
        config=/etc/snmp/snmpd.conf
        ;;
    *) echo "Uso: $0 matriz|filial" >&2; exit 2 ;;
esac

sysctl -w net.ipv4.ip_forward=1
exec snmpd -f -C -c "$config"
