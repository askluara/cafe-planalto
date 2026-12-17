# Café Planalto

Neste laboratório, a loja de café fica na matriz e os pedidos chegam da filial. Entre as duas redes, o tráfego passa por dois roteadores com rotas estáticas. A ideia é acompanhar o caminho de um pedido e ver como as ferramentas de monitoramento ajudam a descobrir onde está a falha quando algo para de funcionar.

## Como as redes se conectam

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

Quando alguém na filial acessa `loja.cafeplanalto.lab`, o CoreDNS devolve o endereço do Nginx. O Nginx encaminha as chamadas da loja para a API em `172.20.10.21`, e a API conversa com o PostgreSQL em `172.20.10.22`. Cada LAN tem sua própria rota, que tem prioridade sobre a rota agregada `172.20.0.0/16`.

## Onde estão os arquivos

| Pasta ou arquivo | Conteúdo |
| --- | --- |
| `loja/` | API, página da loja, Nginx e inicialização do PostgreSQL |
| `rede/` | Imagens e configuração dos roteadores, CoreDNS e cliente de carga da filial |
| `observabilidade/` | Configuração do Prometheus, Blackbox, Alertmanager, Grafana, Loki, Alloy e Zabbix |
| `scripts/` | Provisionamento dos alertas e recuperação de serviços durante os ensaios |
| `docs/` | Relatório do projeto |
| `Makefile`, `cafeplanalto.clab.yml` e `compose.yml` | Comandos, topologia e definição dos serviços |

As pastas `clab-cafeplanalto/` e `.cafeplanalto/` são geradas localmente. Se você ainda tem uma instância com a estrutura antiga de pastas, use `make down && make up` para recriá-la com os caminhos atuais.

## Como rodar o laboratório

Você vai precisar de Linux, Docker com Compose, Containerlab com suporte a `stop` e `start`, Make, Python 3, `ip`, `nsenter` e acesso a `sudo`. Para que os logs cheguem ao Loki, deixe o Docker usar o driver `json-file` na API, no Nginx e no PostgreSQL.

```bash
make up
make status
```

O `make up` monta as imagens locais, conecta as redes, sobe os serviços de observabilidade e configura o Zabbix pela API. Na primeira vez, o download das imagens e a preparação do banco do Zabbix podem demorar. O `make status` mostra os nós da topologia.

Antes de gravar, faça uma subida de teste para deixar as imagens em cache. Se ainda houver serviços da versão anterior ocupando as portas, guarde os dados que precisar e pare esses serviços. Use uma instância dedicada para o ensaio.

| Interface no host | Uso |
| --- | --- |
| `http://127.0.0.1:8080` | Zabbix, dashboard e mapa **Café Planalto** |
| `http://127.0.0.1:9090` | Prometheus, **Targets**, **Alerts** e consultas |
| `http://127.0.0.1:9093` | Alertmanager |
| `http://127.0.0.1:3002` | Grafana, dashboards RED, USE, Negócio e SLOs |

O login padrão do Zabbix é `Admin` / `zabbix`. Se tiver sido alterado, use `CAFE_ZABBIX_USER` e `CAFE_ZABBIX_PASSWORD` para provisionar a instância. O Grafana usa `admin` / `admin` na primeira entrada.

### Como receber alertas pelo Gmail

Ative a verificação em duas etapas na conta que vai enviar os alertas e gere uma senha de app. [Senhas de app do Google](https://myaccount.google.com/apppasswords)

No terminal do projeto, preencha o endereço e a senha de app antes de rodar `make up`. A senha fica invisível enquanto você digita.

```bash
read -r -p 'Endereço Gmail: ' CAFE_GMAIL_ADDRESS
read -rs -p 'Senha de app: ' CAFE_GMAIL_APP_PASSWORD
echo
export CAFE_GMAIL_ADDRESS CAFE_GMAIL_APP_PASSWORD
```

Por padrão, os avisos chegam à mesma conta que os envia. Se quiser recebê-los em outra caixa, exporte `CAFE_GMAIL_TO`. Com o laboratório no ar, rode `make zabbix-config` no mesmo terminal para aplicar os dados. O Zabbix envia um e-mail quando a WAN ou o PostgreSQL cai e outro quando o serviço volta.

Para aplicar o mesmo e-mail ao Alertmanager, exporte as variáveis acima no terminal e rode `make observability`. A configuração fica em `.cafeplanalto/`. Sem credenciais, os eventos continuam disponíveis na interface local do Alertmanager.

## Roteiro para o ensaio

Façam o roteiro inteiro uma vez antes de gravar. Deixem abertas as telas que vão usar durante a demonstração, incluindo o dashboard e os dados recentes do Zabbix, o RED e o Explore do Grafana, e as páginas **Alerts** e **Query** do Prometheus. O vídeo tem até 10 minutos. Os dois integrantes precisam aparecer, e a gravação deve mostrar os comandos e a recuperação dos serviços.

Copie este atalho para o terminal. Ele executa os comandos de teste dentro do contêiner da filial.

```bash
filial() { sudo docker exec clab-cafeplanalto-cliente-carga "$@"; }
```

### 1. Reconstruir e criar um pedido

Comece com `make down && make up` na instância de ensaio. Essa sequência remove os contêineres e o histórico local de observabilidade. Quando o ambiente voltar, faça um pedido a partir da filial. Mostre o HTTP `201` e, no `traceroute`, os saltos pelos roteadores `172.20.20.1` e `10.0.0.1`.

```bash
filial curl -fsS -w '\nHTTP %{http_code}\n' -H 'Content-Type: application/json' \
  -d '{"produto_id":1,"quantidade":2}' http://loja.cafeplanalto.lab/pedidos
filial traceroute -n -w 1 -q 1 172.20.10.20
```

### 2. Queda da filial

Abra a lista de problemas do Zabbix e pare o roteador da filial. Quando aparecer **WAN da filial indisponível**, mostre o enlace em vermelho no mapa e o e-mail que chegou no celular. Só então religue o roteador e mostre as rotas e o aviso de recuperação.

```bash
sudo containerlab stop -t cafeplanalto.clab.yml --node r-filial
sudo containerlab start -t cafeplanalto.clab.yml --node r-filial
sudo docker exec clab-cafeplanalto-r-filial ip route
```

### 3. Erros 500

Confira no RED se a loja está recebendo tráfego. Com o primeiro comando, configure a API para devolver erros em 20% das requisições. Mostre os erros 5xx e o alerta `LojaTaxaDeErrosElevada`, depois clique no gráfico para abrir os logs 500 no mesmo intervalo. Use o segundo comando para zerar o caos e aguarde cerca de 25 segundos para a janela de avaliação deixar de incluir os erros.

```bash
filial curl -fsS -H 'Content-Type: application/json' \
  -d '{"taxa_erro":0.2}' http://loja.cafeplanalto.lab/admin/caos
filial curl -fsS -H 'Content-Type: application/json' \
  -d '{}' http://loja.cafeplanalto.lab/admin/caos
```

### 4. Parada do PostgreSQL

Faça uma primeira chamada ao `/health` para mostrar o HTTP `200`. Depois de parar o banco, a API deve responder `503` e o Zabbix deve mostrar **PostgreSQL da loja indisponível**. Use a consulta abaixo para encontrar o erro no Loki. O script religa o banco e recria sua interface de rede, se necessário. Por fim, chame o `/health` novamente para mostrar que o `200` voltou.

```bash
filial curl -sS -w '\nHTTP %{http_code}\n' http://loja.cafeplanalto.lab/health
sudo docker stop clab-cafeplanalto-db
filial curl -sS -w '\nHTTP %{http_code}\n' http://loja.cafeplanalto.lab/health
sudo scripts/religar-servico.sh db
filial curl -sS -w '\nHTTP %{http_code}\n' http://loja.cafeplanalto.lab/health
```

```logql
{job="loja",service="api"} | json | status=503 | erro="Falha na operação com PostgreSQL"
```

### 5. Degradação da WAN

Antes de aplicar o atraso e a perda de pacotes, confira a latência normal. No Zabbix, abra **Latest data** e acompanhe os itens de perda e latência da **WAN da filial**. No RED, acompanhe **Latência HTTP p95 observada na filial**, que usa as sondagens HTTP bem-sucedidas dos últimos 30 segundos. A latência interna da API tem um painel próprio. Como a perda é aleatória, espere algumas coletas para que ela apareça. Depois remova a regra e mostre o p95 voltando ao valor normal.

```bash
filial ping -c 5 10.0.0.1
sudo docker exec clab-cafeplanalto-r-filial tc qdisc add dev eth1 root netem delay 300ms loss 5%
filial ping -c 10 10.0.0.1
sudo docker exec clab-cafeplanalto-r-filial tc qdisc del dev eth1 root
```

### Bônus. Queda do DNS

Abra no Prometheus o resultado de `probe_success{job="loja-dns"}`. Pare o DNS e tente acessar a loja da filial pelo nome e pelo IP. A chamada pelo nome deve falhar, a chamada pelo IP deve continuar voltando com HTTP `200` e a sonda deve cair para `0`. Religue o DNS e mostre que tanto a consulta pelo nome quanto a sonda voltaram ao normal.

```bash
sudo docker stop clab-cafeplanalto-dns
filial curl -fsS --max-time 4 http://loja.cafeplanalto.lab/health
filial curl -fsS -H 'Host: loja.cafeplanalto.lab' http://172.20.10.20/health
sudo scripts/religar-servico.sh dns
filial curl -fsS --max-time 4 http://loja.cafeplanalto.lab/health
```
