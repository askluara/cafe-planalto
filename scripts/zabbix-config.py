import argparse
import getpass
import json
import os
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


API_URL = os.getenv("CAFE_ZABBIX_API_URL", "http://127.0.0.1:8080/api_jsonrpc.php")
ROOT = Path(__file__).resolve().parents[1]


class Zabbix:
    token = None

    def call(self, method, params):
        headers = {"Content-Type": "application/json-rpc"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1})
        with urlopen(Request(API_URL, body.encode(), headers), timeout=10) as reply:
            data = json.load(reply)
        if "error" in data:
            error = data["error"]
            raise RuntimeError(f"Zabbix {method}: {error['message']} {error.get('data', '')}")
        return data["result"]

    def save(self, entity, id_field, lookup, fields):
        rows = self.call(f"{entity}.get", {**lookup, "output": [id_field]})
        if rows:
            if entity == "host":
                # Os hosts criados por este script usam endereços fixos. Preserve o ID da interface.
                fields = {key: value for key, value in fields.items() if key != "interfaces"}
            if entity == "item":
                fields = {key: value for key, value in fields.items() if key != "hostid"}
            if entity == "action":
                fields = {key: value for key, value in fields.items() if key != "eventsource"}
            identifier = rows[0][id_field]
            self.call(f"{entity}.update", {**fields, id_field: identifier})
            return identifier
        return self.call(f"{entity}.create", fields)[f"{id_field}s"][0]

    def login(self):
        credentials = {
            "username": os.getenv("CAFE_ZABBIX_USER", "Admin"),
            "password": os.getenv("CAFE_ZABBIX_PASSWORD", "zabbix"),
        }
        deadline = time.monotonic() + 180
        while True:
            try:
                self.token = self.call("user.login", credentials)
                return
            except (URLError, RuntimeError, ValueError) as error:
                if isinstance(error, RuntimeError) and "password" in str(error).lower():
                    raise
                if time.monotonic() >= deadline:
                    raise RuntimeError("A API do Zabbix não ficou pronta em 180 segundos") from error
                time.sleep(3)


def create_host(zbx, name, ip, group, templates=(), macros=()):
    return zbx.save("host", "hostid", {"filter": {"host": name}}, {
        "host": name,
        "groups": [{"groupid": group}],
        "templates": [{"templateid": template} for template in templates],
        "macros": [{"macro": key, "value": value} for key, value in macros],
        "interfaces": [{"type": 1, "main": 1, "useip": 1, "ip": ip, "dns": "", "port": "10050"}],
    })


def simple_check(zbx, host_id, name, key, value_type=3, units=""):
    return zbx.save("item", "itemid", {"hostids": host_id, "filter": {"key_": key}}, {
        "name": name, "key_": key, "hostid": host_id, "type": 3,
        "value_type": value_type, "delay": "5s", "units": units,
    })


def new_trigger(zbx, host_id, name, formula, severity, parent=None):
    return zbx.save("trigger", "triggerid", {"hostids": host_id, "filter": {"description": name}}, {
        "description": name, "expression": formula, "priority": severity,
        "dependencies": [{"triggerid": parent}] if parent else [],
    })


def configure_checks(zbx, hosts):
    group = zbx.call("hostgroup.get", {"filter": {"name": "Linux servers"}, "output": ["groupid"]})[0]["groupid"]
    templates = {row["host"]: row["templateid"] for row in
                 zbx.call("template.get", {"output": ["host", "templateid"]})}
    linux = templates["Linux by Zabbix agent"]
    hosts["cliente-carga"] = create_host(zbx, "cliente-carga", "172.20.20.20", group)
    hosts["dns"] = create_host(zbx, "dns", "172.20.10.10", group, (linux,))
    hosts["api"] = create_host(zbx, "api", "172.20.10.21", group, (linux,))
    hosts["web"] = create_host(zbx, "web", "172.20.10.20", group,
                               (linux, templates["Nginx by Zabbix agent"]))
    hosts["db"] = create_host(zbx, "db", "172.20.10.22", group,
                              (linux, templates["PostgreSQL by Zabbix agent 2"]),
                              (("{$PG.CONNSTRING.AGENT2}", "tcp://127.0.0.1:5432"),
                               ("{$PG.USER}", "zbx_monitor"), ("{$PG.PASSWORD}", "zbx-lab"),
                               ("{$PG.DATABASE}", "cafe")))

    # O template da filial continua coletando ICMP. Um gatilho local com intervalo curto
    # é a origem única dos eventos causados pela perda do roteador.
    for host in ("r-filial", "r-filial-snmp"):
        rows = zbx.call("trigger.get", {"hostids": hosts[host], "output": ["triggerid"], "inherited": True})
        for row in rows:
            zbx.call("trigger.update", {"triggerid": row["triggerid"], "status": 1})

    router = hosts["r-filial"]
    simple_check(zbx, router, "WAN da filial — disponibilidade", "icmpping[10.0.0.2,5]")
    simple_check(zbx, router, "WAN da filial — perda", "icmppingloss[10.0.0.2,30,20,56,700]", 0, "%")
    simple_check(zbx, router, "WAN da filial — latência", "icmppingsec[10.0.0.2,5,20,56,700,avg]", 0, "s")
    wan = new_trigger(zbx, router, "WAN da filial indisponível",
                      "max(/r-filial/icmpping[10.0.0.2,5],#2)=0", 4)

    client = hosts["cliente-carga"]
    simple_check(zbx, client, "Ping do cliente da filial", "icmpping[172.20.20.20,5,20,56,1000]")
    simple_check(zbx, client, "Perda até o cliente", "icmppingloss[172.20.20.20,10,20,56,700]", 0, "%")
    simple_check(zbx, client, "Latência até o cliente", "icmppingsec[172.20.20.20,5,20,56,700,avg]", 0, "s")
    new_trigger(zbx, client, "Cliente da filial indisponível",
                "max(/cliente-carga/icmpping[172.20.20.20,5,20,56,1000],#4)=0", 3, wan)
    snmp = hosts["r-filial-snmp"]
    simple_check(zbx, snmp, "Ping da interface do roteador monitorada por SNMP", "icmpping[10.0.0.2,5,20,56,1000]")
    new_trigger(zbx, snmp, "Interface WAN do roteador SNMP indisponível",
                "max(/r-filial-snmp/icmpping[10.0.0.2,5,20,56,1000],#4)=0", 3, wan)

    db = hosts["db"]
    simple_check(zbx, db, "PostgreSQL da loja — porta 5432", "net.tcp.service[tcp,172.20.10.22,5432]")
    postgres = new_trigger(zbx, db, "PostgreSQL da loja indisponível",
                           "max(/db/net.tcp.service[tcp,172.20.10.22,5432],#2)=0", 4)
    for name, ip in {"dns": "172.20.10.10", "web": "172.20.10.20", "api": "172.20.10.21"}.items():
        key = f"icmpping[{ip}]"
        simple_check(zbx, hosts[name], f"Ping — {name}", key)
        new_trigger(zbx, hosts[name], f"{name} indisponível", f"max(/{name}/{key},#3)=0", 3)

    return wan, postgres


def configure_link_traffic(zbx, host_id):
    interface = zbx.call("hostinterface.get", {
        "hostids": host_id, "filter": {"type": 2, "main": 1}, "output": ["interfaceid"],
    })[0]["interfaceid"]
    for port in ("eth1", "eth2"):
        for direction, counter in (("in", 6), ("out", 10)):
            key = f"cafe.traffic.{direction}[{port}]"
            oid = f'.1.3.6.1.2.1.31.1.1.1.{counter}["index",".1.3.6.1.2.1.31.1.1.1.1","{port}"]'
            zbx.save("item", "itemid", {"hostids": host_id, "filter": {"key_": key}}, {
                "name": f"Tráfego {direction} — {port}", "key_": key, "hostid": host_id,
                "interfaceid": interface, "type": 20, "snmp_oid": oid,
                "value_type": 3, "delay": "10s", "units": "bps",
                "preprocessing": [
                    {"type": 10, "params": "", "error_handler": 0, "error_handler_params": ""},
                    {"type": 1, "params": "8", "error_handler": 0, "error_handler_params": ""},
                ],
            })


def configure_map(zbx, hosts, wan):
    icons = zbx.call("image.get", {"filter": {"imagetype": 1}, "output": ["imageid", "name"]})
    icon = next((row for row in icons if row["name"] == "Server_(48)"), None) or icons[0]
    positions = {
        "cliente-carga": (40, 220), "r-filial": (210, 220), "r-matriz": (410, 220),
        "zabbix-agent2": (630, 40), "loja-web": (630, 140), "dns": (630, 220),
        "web": (630, 300), "api": (630, 380), "db": (630, 460),
    }
    indices = {host: str(index) for index, host in enumerate(positions, 1)}
    elements = [
        {"selementid": indices[name], "elementtype": 0, "elements": [{"hostid": hosts[name]}],
         "iconid_off": icon["imageid"], "label": name, "x": x, "y": y}
        for name, (x, y) in positions.items()
    ]
    links = [{"selementid1": indices["r-matriz"], "selementid2": indices[name], "color": "2E7D32"}
             for name in positions if name not in ("r-matriz", "cliente-carga")]
    links.append({"selementid1": indices["r-filial"], "selementid2": indices["cliente-carga"],
                  "label": "LAN Filial", "color": "2E7D32"})
    def traffic_label(port):
        return (f"↓ {{?last(/r-filial-snmp/cafe.traffic.in[{port}])}}"
                f" · ↑ {{?last(/r-filial-snmp/cafe.traffic.out[{port}])}}")

    links[-1]["label"] += "\n" + traffic_label("eth2")
    for link in links:
        if link["selementid2"] == indices["r-filial"]:
            link["label"] = "WAN · 10.0.0.0/30\n" + traffic_label("eth1")
            link["indicator_type"] = 1
            link["linktriggers"] = [{"triggerid": wan, "color": "D32F2F", "drawtype": 2}]

    name = "Café Planalto"
    map_id = zbx.save("map", "sysmapid", {"filter": {"name": name}}, {
        "name": name, "width": 800, "height": 560, "selements": elements, "links": links,
    })
    zbx.save("dashboard", "dashboardid", {"filter": {"name": name}}, {
        "name": name,
        "pages": [{"widgets": [
            {"type": "map", "name": "Rede Café Planalto", "x": 0, "y": 0, "width": 40, "height": 14,
             "fields": [{"type": 8, "name": "sysmapid.0", "value": map_id},
                        {"type": 0, "name": "rf_rate", "value": 10}]},
            {"type": "problems", "name": "Problemas", "x": 40, "y": 0, "width": 32, "height": 14,
             "fields": [{"type": 0, "name": "rf_rate", "value": 10}]},
        ]}],
    })


def configure_notifications(zbx, triggers):
    gmail = os.getenv("CAFE_GMAIL_ADDRESS")
    password = "".join(os.getenv("CAFE_GMAIL_APP_PASSWORD", "").split())
    if not gmail and not password:
        print("Alertas no celular: configure o Gmail conforme o README.")
        return
    if not gmail or not password:
        raise RuntimeError("Defina CAFE_GMAIL_ADDRESS e CAFE_GMAIL_APP_PASSWORD juntos.")

    destination = os.getenv("CAFE_GMAIL_TO") or gmail
    name = "Gmail Café Planalto"
    media = {
        "name": name, "type": 0, "status": 0,
        "smtp_server": "smtp.gmail.com", "smtp_port": 587,
        "smtp_email": gmail, "smtp_security": 1,
        "smtp_verify_host": 1, "smtp_verify_peer": 1,
        "smtp_authentication": 1, "username": gmail,
        "passwd": password, "message_format": 0,
    }

    media_id = zbx.save("mediatype", "mediatypeid", {"filter": {"name": name}}, media)
    username = os.getenv("CAFE_ZABBIX_USER", "Admin")
    user = zbx.call("user.get", {"filter": {"username": username}, "selectMedias": "extend"})[0]
    media_fields = ("mediatypeid", "sendto", "active", "severity", "period")
    medias = [{key: media[key] for key in media_fields}
              for media in user["medias"] if media["mediatypeid"] != media_id]
    medias.append({"mediatypeid": media_id, "sendto": [destination], "active": 0, "severity": 63,
                   "period": "1-7,00:00-24:00"})
    zbx.call("user.update", {"userid": user["userid"], "medias": medias})
    recipient = {"operationtype": 0, "opmessage_usr": [{"userid": user["userid"]}]}
    name = "Café Planalto — falhas de infraestrutura"
    zbx.save("action", "actionid", {"filter": {"name": name}}, {
        "name": name, "eventsource": 0, "status": 0,
        "filter": {"evaltype": 2, "conditions": [
            {"conditiontype": 2, "operator": 0, "value": trigger} for trigger in triggers]},
        "operations": [{**recipient, "opmessage": {
            "default_msg": 0, "mediatypeid": media_id, "subject": "Problema",
            "message": "PROBLEMA: {EVENT.NAME} ({EVENT.TIME})"}}],
        "recovery_operations": [{**recipient, "opmessage": {
            "default_msg": 0, "mediatypeid": media_id, "subject": "Recuperação",
            "message": "RESOLVIDO: {EVENT.NAME} ({EVENT.RECOVERY.TIME})"}}],
    })


def main():
    zbx = Zabbix()
    zbx.login()
    try:
        zbx.call("configuration.import", {
            "format": "yaml",
            "source": (ROOT / "observabilidade/zabbix/hosts.yaml").read_text(),
            "rules": {name: {"createMissing": True, "updateExisting": True}
                      for name in ("host_groups", "hosts", "httptests", "triggers")}
                     | {"templateLinkage": {"createMissing": True}},
        })
        hosts = {row["host"]: row["hostid"] for row in
                 zbx.call("host.get", {"output": ["hostid", "host"]})}
        wan, postgres = configure_checks(zbx, hosts)
        configure_link_traffic(zbx, hosts["r-filial-snmp"])
        configure_map(zbx, hosts, wan)
        configure_notifications(zbx, (wan, postgres))
    finally:
        zbx.call("user.logout", [])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gmail", action="store_true", help="Pede as credenciais do Gmail no terminal")
    if parser.parse_args().gmail:
        address = input("E-mail remetente: ").strip()
        password = "".join(getpass.getpass("Senha de app do Google: ").split())
        if not address or not password:
            parser.exit(1, "Preencha o e-mail e a senha de app.\n")
        os.environ["CAFE_GMAIL_ADDRESS"] = address
        os.environ["CAFE_GMAIL_APP_PASSWORD"] = password
        main()
        print("Mídia Gmail e ação do Zabbix configuradas.")
    else:
        main()
