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

export default function () {
  if (Math.random() < 0.8) {
    const resposta = http.get(loja + '/produtos', { timeout: '5s' });
    check(resposta, { 'catálogo respondeu 200': (r) => r.status === 200 });
    return;
  }

  const resposta = http.post(loja + '/pedidos', JSON.stringify({
    produto_id: Math.floor(Math.random() * 3) + 1,
    quantidade: 1,
  }), { headers: { 'Content-Type': 'application/json' }, timeout: '5s' });
  check(resposta, { 'pedido respondeu 201': (r) => r.status === 201 });
}
