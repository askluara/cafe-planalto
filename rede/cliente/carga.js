import http from 'k6/http';
import { check } from 'k6';

export const options = {
  dns: { ttl: '0' },
  scenarios: {
    loja: {
      executor: 'constant-arrival-rate',
      rate: 10,
      timeUnit: '1s',
      duration: '8760h',
      preAllocatedVUs: 20,
      maxVUs: 60,
    },
  },
};

const loja = 'http://loja.cafeplanalto.lab';
let produtos = [1];

export default function () {
  if (Math.random() < 0.8) {
    const resposta = http.get(loja + '/produtos', { timeout: '5s' });
    if (check(resposta, { 'catálogo respondeu 200': (r) => r.status === 200 })) {
      const catalogo = resposta.json();
      if (catalogo.length > 0) {
        produtos = catalogo.map((produto) => produto.id);
      }
    }
    return;
  }

  const resposta = http.post(loja + '/pedidos', JSON.stringify({
    produto_id: produtos[Math.floor(Math.random() * produtos.length)],
    quantidade: 1,
  }), { headers: { 'Content-Type': 'application/json' }, timeout: '5s' });
  check(resposta, { 'pedido respondeu 201': (r) => r.status === 201 });
}
