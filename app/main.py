import asyncio
import json
import os
import random
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import psycopg
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool, PoolTimeout
from pydantic import BaseModel, Field

requests = Counter("http_requests_total", "Requisições da API", ["rota", "metodo", "status"])
latency = Histogram(
    "http_request_duration_seconds", "Duração da requisição", ["rota"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 1, 2, 5),
)
orders = Counter("pedidos_criados_total", "Pedidos gravados no banco")
revenue = Counter("pedidos_valor_reais_total", "Valor dos pedidos em reais")
connections = Gauge("db_pool_conexoes_em_uso", "Conexões emprestadas pelo pool")
pool = AsyncConnectionPool(
    os.environ.get("DATABASE_URL", ""),
    min_size=0,
    max_size=10,
    open=False,
    timeout=2,
    kwargs={"row_factory": dict_row, "connect_timeout": 2},
)
shop_routes = {"/produtos", "/pedidos", "/health"}


class Chaos(BaseModel):
    latencia_ms: int = Field(default=0, ge=0, le=3000)
    taxa_erro: float = Field(default=0, ge=0, le=1)


class Order(BaseModel):
    produto_id: int = Field(gt=0, le=2147483647)
    quantidade: int = Field(default=1, ge=1, le=100)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.chaos = Chaos()
    await pool.open()
    try:
        yield
    finally:
        await pool.close()


@asynccontextmanager
async def database():
    async with pool.connection() as connection:
        connections.inc()
        try:
            yield connection
        finally:
            connections.dec()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def observe(request: Request, call_next):
    path = request.url.path
    if path == "/metrics":
        return await call_next(request)

    start = time.perf_counter()
    event = {}
    chaos = request.app.state.chaos
    try:
        if path in shop_routes:
            await asyncio.sleep(chaos.latencia_ms / 1000)
        if path in {"/produtos", "/pedidos"} and random.random() < chaos.taxa_erro:
            event["erro"] = "Falha de API simulada"
            response = JSONResponse({"detail": event["erro"]}, status_code=500)
        else:
            response = await call_next(request)
    except (psycopg.Error, PoolTimeout) as error:
        event["erro"] = "Falha na operação com PostgreSQL"
        event["tipo_erro"] = type(error).__name__
        response = JSONResponse({"detail": "Banco indisponível"}, status_code=503)

    route = path if path in shop_routes | {"/admin/caos"} else "outras"
    method = request.method if request.method in {"GET", "POST", "HEAD", "OPTIONS"} else "outros"
    duration = time.perf_counter() - start
    requests.labels(route, method, response.status_code).inc()
    latency.labels(route).observe(duration)
    print(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "nivel": "ERROR" if response.status_code >= 500 else "INFO",
        "rota": route,
        "status": response.status_code,
        "duracao_ms": round(duration * 1000, 2),
        **event,
    }, ensure_ascii=False), flush=True)
    return response


@app.get("/produtos")
async def catalog():
    async with database() as connection:
        result = await connection.execute("SELECT id, nome, preco FROM produtos ORDER BY id")
        return await result.fetchall()


@app.post("/pedidos", status_code=201)
async def create_order(order: Order):
    async with database() as connection:
        result = await connection.execute(
            """
            INSERT INTO pedidos (produto_id, quantidade, valor)
            SELECT id, %(quantidade)s, preco * %(quantidade)s
            FROM produtos WHERE id = %(produto_id)s
            RETURNING id, produto_id, quantidade, valor
            """,
            order.model_dump(),
        )
        created = await result.fetchone()
        if created is None:
            raise HTTPException(status_code=404, detail="Produto não encontrado")
    orders.inc()
    revenue.inc(float(created["valor"]))
    return created


@app.get("/health")
async def health():
    async with database() as connection:
        await connection.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.post("/admin/caos")
async def set_chaos(settings: Chaos):
    app.state.chaos = settings
    return settings
