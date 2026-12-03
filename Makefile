TOPOLOGIA := cafeplanalto.clab.yml
PRIVILEGIO ?= sudo

.PHONY: up build down status zabbix-network

up: build
	@set -e; for bridge in sw-servicos sw-gerencia sw-filial; do \
		ip link show dev "$$bridge" >/dev/null 2>&1 || $(PRIVILEGIO) ip link add name "$$bridge" type bridge; \
		$(PRIVILEGIO) ip link set dev "$$bridge" up; \
	done
	$(PRIVILEGIO) containerlab deploy -t $(TOPOLOGIA)
	$(MAKE) zabbix-network

# Configura a interface de dados com o ip do host, preservando os usuários das imagens oficiais.
zabbix-network:
	@set -e; for node in zabbix-db:12 zabbix-server:10 zabbix-web:11 zabbix-agent2:13; do \
		name=$${node%:*}; octet=$${node#*:}; \
		pid=$$($(PRIVILEGIO) docker inspect -f '{{.State.Pid}}' "clab-cafeplanalto-$$name"); \
		test "$$pid" -gt 0; \
		$(PRIVILEGIO) nsenter --target "$$pid" --net ip addr replace "172.20.99.$$octet/24" dev eth1; \
		$(PRIVILEGIO) nsenter --target "$$pid" --net ip route replace 172.20.0.0/16 via 172.20.99.1; \
		$(PRIVILEGIO) nsenter --target "$$pid" --net ip route replace 10.0.0.0/30 via 172.20.99.1; \
	done

build:
	$(PRIVILEGIO) docker build -t cafeplanalto/roteador:lab roteador
	$(PRIVILEGIO) docker build -t cafeplanalto/dns:lab dns
	$(PRIVILEGIO) docker build -t cafeplanalto/api:lab app
	$(PRIVILEGIO) docker build -t cafeplanalto/cliente:lab cliente

down:
	$(PRIVILEGIO) containerlab destroy -t $(TOPOLOGIA)

status:
	$(PRIVILEGIO) containerlab inspect -t $(TOPOLOGIA)
