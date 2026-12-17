#!/bin/sh
set -eu

case "${1:-}" in
    db) octet=22 ;;
    dns) octet=10 ;;
    *) echo "Uso: $0 db|dns" >&2; exit 2 ;;
esac

node="clab-cafeplanalto-$1"
docker compose stop "agent-$1"
docker start "$node"
if ! docker exec -u 0 "$node" ip link show dev eth1 >/dev/null 2>&1; then
    containerlab tools veth create -a "$node:eth1" -b "bridge:sw-servicos:eth-$1"
fi
docker exec -u 0 "$node" ip link set dev eth1 up
docker exec -u 0 "$node" ip addr replace "172.20.10.$octet/24" dev eth1
docker exec -u 0 "$node" ip route replace 172.20.0.0/16 via 172.20.10.1
docker exec -u 0 "$node" ip route replace 10.0.0.0/30 via 172.20.10.1
docker exec -u 0 "$node" arping -q -U -c 2 -w 3 -I eth1 "172.20.10.$octet"
docker compose up -d --force-recreate "agent-$1"
