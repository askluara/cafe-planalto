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
    ('Café da Serra 250 g', 44.90);
