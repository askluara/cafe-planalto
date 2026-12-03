# Café Planalto

Laboratório de redes e observabilidade que simula uma loja de café na matriz e compradores na filial. Os dois roteadores usam rotas estáticas e o tráfego da filial passa pelo enlace WAN.

## Topologia

```mermaid
flowchart LR
  Cliente[cliente-carga] --- Filial[sw-filial] --- RF[r-filial]
  RF ---|WAN 10.0.0.0/30| RM[r-matriz]
  RM --- Gerencia[sw-gerencia]
  Gerencia --- ZServer[zabbix-server]
  Gerencia --- ZWeb[zabbix-web]
  Gerencia --- ZDB[zabbix-db]
  Gerencia --- ZAgent[zabbix-agent2]
  RM --- Servicos[sw-servicos]
  Servicos --- DNS[dns]
  Servicos --- Web[web]
  Servicos --- API[api]
  Servicos --- DB[db]
```

| Segmento | Rede | Endereços |
| --- | --- | --- |
| WAN | `10.0.0.0/30` | r-matriz `.1`, r-filial `.2` |
| Serviços | `172.20.10.0/24` | gateway `.1`, dns `.10`, web `.20`, api `.21`, db `.22` |
| Gerência | `172.20.99.0/24` | gateway `.1`, zabbix-server `.10`, zabbix-web `.11`, zabbix-db `.12`, zabbix-agent2 `.13` |
| Filial | `172.20.20.0/24` | gateway `.1`, cliente-carga `.20` |
| Administração fora de banda | `172.30.0.0/24` | eth0 dos contêineres |

| Nó | Destino | Próximo salto |
| --- | --- | --- |
| r-matriz | `172.20.20.0/24` | `10.0.0.2` |
| r-filial | `172.20.10.0/24` e `172.20.99.0/24` | `10.0.0.1` |
| Hosts em Serviços | `172.20.0.0/16` e `10.0.0.0/30` | `172.20.10.1` |
| Hosts em Gerência | `172.20.0.0/16` e `10.0.0.0/30` | `172.20.99.1` |
| Hosts na filial | `172.20.0.0/16` e `10.0.0.0/30` | `172.20.20.1` |

As rotas conectadas de cada LAN são mais específicas que a rota agregada `172.20.0.0/16`. O CoreDNS resolve `loja.cafeplanalto.lab` para o Nginx. O Nginx encaminha as requisições da API para `172.20.10.21`, e a API usa `172.20.10.22` para chegar ao PostgreSQL.

## Executar

Em Linux com Docker, Containerlab, Make e acesso a `sudo`:

```bash
make up
make status
```

Se houver uma instância prévia desta topologia, use `make down` antes de subir a nova versão. A primeira execução baixa as imagens e dependências. As senhas do banco são fixas e destinadas ao laboratório local.

Valide a partir da filial:

```bash
sudo docker exec clab-cafeplanalto-cliente-carga dig +short loja.cafeplanalto.lab
sudo docker exec clab-cafeplanalto-cliente-carga traceroute -n 172.20.10.20
sudo docker exec clab-cafeplanalto-cliente-carga curl -fsS http://loja.cafeplanalto.lab/health
sudo docker exec clab-cafeplanalto-cliente-carga curl -fsS http://loja.cafeplanalto.lab/produtos
sudo docker exec clab-cafeplanalto-cliente-carga curl -fsS -H 'Content-Type: application/json' \
  -d '{"produto_id":1,"quantidade":2}' http://loja.cafeplanalto.lab/pedidos
sudo docker exec clab-cafeplanalto-cliente-carga curl -fsS http://loja.cafeplanalto.lab/metrics
sudo docker logs --tail 10 clab-cafeplanalto-api
```

A resolução deve retornar `172.20.10.20`. No traceroute, espere dois saltos intermediários, um por roteador. O k6 inicia automaticamente e tenta gerar 10 requisições por segundo, com aproximadamente 80% de consultas e 20% de pedidos.

Para experimentar a latência artificial e depois restaurar os valores padrão:

```bash
sudo docker exec clab-cafeplanalto-cliente-carga curl -fsS -H 'Content-Type: application/json' \
  -d '{"latencia_ms":800,"taxa_erro":0}' http://loja.cafeplanalto.lab/admin/caos
sudo docker exec clab-cafeplanalto-cliente-carga curl -fsS -H 'Content-Type: application/json' \
  -d '{}' http://loja.cafeplanalto.lab/admin/caos
```

`taxa_erro` é uma fração entre 0 e 1 aplicada a catálogo e pedidos. `/health` consulta o PostgreSQL e responde 503 se a consulta falhar. Os logs da API vão para stdout em JSON. As métricas distinguem rota, método e status com conjuntos limitados de valores.

Encerre com `make down`. O diretório `clab-cafeplanalto/` é gerado pelo Containerlab.

## Primeiro teste com o Zabbix

O `make up` sobe o Zabbix 8.0 LTS com um PostgreSQL dedicado e configura as interfaces da LAN de Gerência. Depois da inicialização do banco, abra `http://127.0.0.1:8080` no navegador do host. O login inicial do laboratório é `Admin` e a senha é `zabbix`.

Confirme a rota a partir do servidor com o comando abaixo. A saída deve mostrar `via 172.20.99.1 dev eth1`.

```bash
pid=$(sudo docker inspect -f '{{.State.Pid}}' clab-cafeplanalto-zabbix-server)
sudo nsenter --target "$pid" --net ip route get 10.0.0.2
```

Em **Data collection → Hosts**, crie o host `r-filial`, selecione um grupo, adicione uma interface do tipo **Agent** com IP `10.0.0.2` e vincule o template **ICMP Ping**. A interface indica o endereço que o servidor vai sondar. Os itens ICMP são executados pelo servidor e dispensam agente no roteador. Em **Monitoring → Latest data**, filtre por `r-filial` e confira disponibilidade, perda e tempo de resposta.

## Zabbix Agent 2

O Agent 2 roda em um nó dedicado na LAN de Gerência. Ele aceita consultas passivas do Zabbix Server em `172.20.99.13:10050`. Se o laboratório já estiver ativo, exporte o host `r-filial` antes de recriar os contêineres para poder importar sua configuração depois. A exportação do host não inclui o histórico das medições.

Em **Data collection → Hosts → Create host**, use o nome `zabbix-agent2`, o grupo **Linux servers**, o template **Linux by Zabbix agent** e uma interface **Agent** com IP `172.20.99.13` e porta `10050`. Em **Monitoring → Latest data**, filtre por `zabbix-agent2` e confira CPU, memória e sistema de arquivos. Os itens refletem o ambiente que o agente enxerga de dentro do contêiner.

## SNMP na filial

O `r-filial` expõe SNMPv2c no endereço WAN `10.0.0.2:161/UDP`. A comunidade de laboratório `cafeplanalto-lab` permite leitura a partir do Zabbix Server (`172.20.99.10`).

Se o laboratório estiver rodando, exporte os hosts `r-filial` e `zabbix-agent2` antes de executar `make down && make up`. Reimporte os hosts se necessário. A exportação guarda a configuração dos hosts. Para conservar o histórico, preserve o banco do Zabbix antes de recriar os contêineres.

Em **Data collection → Hosts → Create host**, crie `r-filial-snmp` no grupo **Linux servers**. Vincule **Network Generic Device by SNMP**. Em **Interfaces → Add → SNMP**, informe IP `10.0.0.2`, porta `161`, versão **SNMPv2** e comunidade `cafeplanalto-lab`. O host separado permite manter o cadastro ICMP existente, pois o template de rede também inclui itens ICMP.

Em **Monitoring → Latest data**, filtre por `r-filial-snmp` e confirme que o nome do sistema retorna `r-filial`. Depois do ciclo de descoberta, verifique o estado e o tráfego de entrada e saída de `eth1` (WAN) e `eth2` (LAN da filial).

## Cenário web da loja

Em **Data collection → Hosts → Create host**, crie `loja-web` no grupo **Applications**. Mantenha **Monitored by** como **Server**. Salve o host e, na linha dele, clique em **Web → Create web scenario**.

Na aba **Scenario**, use o nome `Loja - Health` e o intervalo `1m`. Na aba **Steps**, adicione uma etapa com os seguintes campos.

| Campo | Valor |
| --- | --- |
| Name | `Health` |
| URL | `http://172.20.10.20/health` |
| Headers | Nome `Host`, valor `loja.cafeplanalto.lab` |
| Timeout | `10s` |
| Required string | `"status"\s*:\s*"ok"` |
| Required status codes | `200` |

Salve a etapa e depois o cenário. A requisição sai do Zabbix Server pela rede de gerência. Ela usa o IP do Nginx e o cabeçalho da loja, sem depender da resolução do domínio do laboratório nesse contêiner.

Em **Monitoring → Latest data**, filtre pelo host `loja-web`. Confirme o código HTTP `200`, o tempo de resposta e o item de etapa com falha em `0`.

## Gatilho e dependência da loja

Em **Data collection → Hosts**, crie o host `r-matriz` no grupo **Linux servers** com o template **ICMP Ping** e uma interface **Agent** com IP `172.20.99.1`. Em **Monitoring → Latest data**, confirme que o item **ICMP ping** de `r-matriz` mostra `Up (1)`.

Na linha do host `loja-web`, abra **Triggers → Create trigger**. Use o nome **Loja indisponível** e a severidade **High**. Ao lado de **Expression**, clique em **Add** e selecione o item **Failed step of scenario** do host `loja-web`. Escolha a função `last()` e compare o resultado com `<> 0`. O seletor preenche a chave com o nome exato do cenário cadastrado.

Na aba **Dependencies**, clique em **Add** e selecione o gatilho de indisponibilidade por ICMP do host `r-matriz` (**Unavailable by ICMP ping**). Salve e confira se a dependência aparece na lista de gatilhos de `loja-web`. Enquanto o gatilho do gateway estiver em estado **PROBLEM**, novas falhas do cenário não abrem um problema separado para a loja. O Zabbix Server chega à loja pelo roteador da matriz.

## Primeiro teste com o Prometheus

Com o laboratório em execução, suba o Prometheus na rede Docker `clab`. Ele coleta o `/metrics` da loja pelo Nginx e guarda as séries em um volume Docker.

```bash
sudo docker run -d --name cafeplanalto-prometheus \
  --network clab -p 127.0.0.1:9090:9090 \
  --mount "type=bind,source=$PWD/prometheus/prometheus.yml,target=/etc/prometheus/prometheus.yml,readonly" \
  --mount "type=bind,source=$PWD/prometheus/alerts.yml,target=/tmp/cafeplanalto-alerts.yml,readonly" \
  --mount type=volume,source=cafeplanalto-prometheus-data,target=/prometheus \
  prom/prometheus:v3.5.0
```

Abra `http://127.0.0.1:9090/targets` e confirme que o job `loja` está **UP**. Em **Query**, execute `up{job="loja"}` e confirme o valor `1`. Para iniciar um contêiner já criado e parado, use `sudo docker start cafeplanalto-prometheus`.

### Métricas do Nginx

O exporter lê o `/stub_status` do Nginx pela rede `clab`. Suba o exporter e reinicie o Prometheus para carregar a configuração atualizada. O histórico fica no volume Docker.

```bash
sudo docker run -d --name cafeplanalto-nginx-exporter --network clab \
  nginx/nginx-prometheus-exporter:1.4.2 \
  --nginx.scrape-uri=http://clab-cafeplanalto-web/stub_status
sudo docker restart cafeplanalto-prometheus
```

No Prometheus, confirme `up{job="nginx"} = 1` para a coleta do exporter e `nginx_up{job="nginx"} = 1` para a consulta ao Nginx.

### Sonda HTTP na filial

A sonda compartilha a rede do `cliente-carga` e consulta o `/health` da loja pela WAN. Com o laboratório em execução:

```bash
sudo docker exec clab-cafeplanalto-cliente-carga sh -ec '
  ip addr replace 172.20.20.20/24 dev eth1
  ip route replace 172.20.0.0/16 via 172.20.20.1
  ip route replace 10.0.0.0/30 via 172.20.20.1
'
sudo docker run -d --name cafeplanalto-blackbox \
  --network container:clab-cafeplanalto-cliente-carga \
  --mount "type=bind,source=$PWD/prometheus/blackbox.yml,target=/config/blackbox.yml,readonly" \
  prom/blackbox-exporter:v0.27.0 --config.file=/config/blackbox.yml
sudo docker restart cafeplanalto-prometheus
```

Em **Query**, confirme `probe_success{job="loja-filial"} = 1`.

### Alertmanager

Com a sonda da filial em execução, suba o Alertmanager. O receptor `laboratorio` permite acompanhar os eventos na interface local.

```bash
sudo docker run -d --name cafeplanalto-alertmanager \
  --network clab -p 127.0.0.1:9093:9093 \
  --mount "type=bind,source=$PWD/prometheus/alertmanager.yml,target=/etc/alertmanager/alertmanager.yml,readonly" \
  prom/alertmanager:v0.28.1
```

Se o Prometheus foi criado antes de o arquivo de regras ser adicionado ao comando de inicialização, copie o arquivo para o contêiner. Depois reinicie o Prometheus.

```bash
sudo docker cp prometheus/alerts.yml cafeplanalto-prometheus:/tmp/cafeplanalto-alerts.yml
sudo docker restart cafeplanalto-prometheus
```

Confira a regra `LojaInacessivelPelaFilial` em **Alerts** no Prometheus e abra `http://127.0.0.1:9093` para acompanhar os alertas recebidos.

## Etapas do trabalho

- **I1–I3 e A1–A3** — código da topologia, DNS, loja, instrumentação e carga adicionados. Os comandos acima verificam a integração no laboratório.
- **Z1–Z8** — servidor, interface web e banco declarados na LAN de Gerência. Falta validar a implantação e versionar a coleta ICMP, Agent 2, SNMP, cenário web, dependências, mapa e dashboard.
- **P1–P4** — implantar Prometheus, exporters, sonda na filial, Alertmanager e dashboards USE, RED e negócio.
- **O1–O3** — coletar os logs no Loki, ligar os painéis RED aos logs e calcular os SLOs com orçamento de erro.
- **I4 e relatório** — usar o diagrama e as tabelas acima como base do PDF. Após os ensaios, registrar os sinais observados, o diagnóstico e a recuperação de cada falha.
