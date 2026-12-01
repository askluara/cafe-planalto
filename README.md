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
| Gerência | `172.20.99.0/24` | gateway `.1`, zabbix-server `.10`, zabbix-web `.11`, zabbix-db `.12` |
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

## Etapas do trabalho

- **I1–I3 e A1–A3** — código da topologia, DNS, loja, instrumentação e carga adicionados. Os comandos acima verificam a integração no laboratório.
- **Z1–Z8** — servidor, interface web e banco declarados na LAN de Gerência. Falta validar a implantação e versionar a coleta ICMP, Agent 2, SNMP, cenário web, dependências, mapa e dashboard.
- **P1–P4** — implantar Prometheus, exporters, sonda na filial, Alertmanager e dashboards USE, RED e negócio.
- **O1–O3** — coletar os logs no Loki, ligar os painéis RED aos logs e calcular os SLOs com orçamento de erro.
- **I4 e relatório** — usar o diagrama e as tabelas acima como base do PDF. Após os ensaios, registrar os sinais observados, o diagnóstico e a recuperação de cada falha.
