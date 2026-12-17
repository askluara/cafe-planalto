import json
import os
from pathlib import Path


def main():
    gmail = os.getenv("CAFE_GMAIL_ADDRESS")
    password = "".join(os.getenv("CAFE_GMAIL_APP_PASSWORD", "").split())
    if bool(gmail) != bool(password):
        raise SystemExit("Defina CAFE_GMAIL_ADDRESS e CAFE_GMAIL_APP_PASSWORD juntos.")

    receiver = {"name": "laboratorio"}
    if gmail:
        receiver["email_configs"] = [{
            "to": os.getenv("CAFE_GMAIL_TO") or gmail,
            "from": gmail,
            "smarthost": "smtp.gmail.com:587",
            "auth_username": gmail,
            "auth_password": password,
            "require_tls": True,
            "send_resolved": True,
        }]

    # JSON também é aceito pelo carregador YAML do Alertmanager.
    config = {
        "route": {"receiver": "laboratorio", "group_by": ["alertname", "job"],
                  "group_wait": "5s", "group_interval": "10s", "repeat_interval": "1h"},
        "receivers": [receiver],
    }
    directory = Path(".cafeplanalto")
    directory.mkdir(mode=0o700, exist_ok=True)
    temporary = directory / "alertmanager.tmp"
    destination = directory / "alertmanager.yml"
    with os.fdopen(os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), "w") as output:
        json.dump(config, output)
    temporary.replace(destination)


if __name__ == "__main__":
    main()
