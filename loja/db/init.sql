CREATE TABLE produtos (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome text NOT NULL,
    preco numeric(10, 2) NOT NULL CHECK (preco > 0)
);

CREATE TABLE pedidos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    produto_id integer NOT NULL REFERENCES produtos(id),
    quantidade integer NOT NULL CHECK (quantidade > 0),
    valor numeric(12, 2) NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now()
);

INSERT INTO produtos (nome, preco) VALUES
    ('Café da Chapada 250 g', 34.90),
    ('Café do Planalto 250 g', 39.90),
    ('Café da Serra 250 g', 44.90),
    ('Café do Cerrado em grãos 500 g', 64.90),
    ('Café da Mantiqueira moído 250 g', 46.90),
    ('Café Descafeinado 250 g', 49.90),
    ('Café Drip Bag Original — 5 unidades', 28.90),
    ('Kit Degustação — 3 cafés de 100 g', 59.90);

CREATE ROLE zbx_monitor WITH LOGIN PASSWORD 'zbx-lab';
GRANT pg_monitor TO zbx_monitor;
