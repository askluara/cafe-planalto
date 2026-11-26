# Café Planalto

O Café Planalto é um laboratório de redes que simula a comunicação entre a matriz e a filial de uma empresa. A topologia foi definida em Containerlab para demonstrar como um cliente na filial chega a um servidor web na matriz usando roteamento IPv4 estático.

## O que montamos

A topologia está em `cafeplanalto.clab.yml`. Usamos contêineres Alpine Linux para os roteadores e para o cliente da filial, um contêiner Nginx para o servidor web e três bridges Linux no host para interligar as interfaces de cada LAN.

| Rede | Sub-rede | Equipamentos e endereços |
| --- | --- | --- |
| WAN matriz–filial | `10.0.0.0/30` | `r-matriz` em `10.0.0.1` e `r-filial` em `10.0.0.2` |
| LAN de serviços | `172.20.10.0/24` | `sw-servicos`, gateway `172.20.10.1` e servidor `web` em `172.20.10.20` |
| LAN de gerência | `172.20.99.0/24` | `sw-gerencia` e interface do roteador da matriz em `172.20.99.1` |
| LAN da filial | `172.20.20.0/24` | `sw-filial`, gateway `172.20.20.1` e `cliente-carga` em `172.20.20.20` |

O Containerlab executa os comandos da seção `exec` de cada nó para configurar endereços e rotas. Os dois roteadores têm encaminhamento IPv4 habilitado. O roteador da filial envia o tráfego das redes de serviços e de gerência pela WAN até a matriz. O roteador da matriz usa uma rota estática pela WAN para devolver as respostas à filial. A LAN de gerência tem apenas a interface do roteador da matriz na topologia atual.

O caminho do cliente até o servidor é `cliente-carga → sw-filial → r-filial → r-matriz → sw-servicos → web`.

## Como executar

Em um host Linux com Docker em execução, Containerlab e acesso a `sudo`, abra o terminal na pasta do projeto. Se as bridges abaixo ainda não existirem, crie-as no host. O Containerlab usa as bridges de tipo `bridge` pelo nome e espera que estejam ativas. [Documentação do Containerlab sobre bridges Linux](https://containerlab.dev/manual/kinds/bridge/)

```bash
for bridge in sw-servicos sw-gerencia sw-filial; do
  sudo ip link add name "$bridge" type bridge
  sudo ip link set dev "$bridge" up
done
```

Suba o laboratório e confira os contêineres.

```bash
sudo containerlab deploy -t cafeplanalto.clab.yml
sudo containerlab inspect -t cafeplanalto.clab.yml
```

A partir do cliente da filial, teste a conectividade IP e faça uma requisição HTTP ao Nginx.

```bash
sudo docker exec clab-cafeplanalto-cliente-carga ping -c 3 172.20.10.20
sudo docker exec clab-cafeplanalto-cliente-carga wget -qO- http://172.20.10.20/
```

O resultado esperado é receber respostas do `ping` e ver o HTML da página padrão do Nginx no terminal.

Para encerrar o laboratório, execute:

```bash
sudo containerlab destroy -t cafeplanalto.clab.yml
```

A pasta `clab-cafeplanalto/` é gerada pelo Containerlab e está no `.gitignore`. Ela pode conter inventários, estado local e chaves TLS.
