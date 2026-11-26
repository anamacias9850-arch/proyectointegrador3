"""
main.py — Café Tiendita (Proyecto 4: Tiendita 24/7 con Big Data)

Unidad 1: API REST con FastAPI + cliente web (carpeta static/) que usa fetch().
Unidad 2: Pydantic, HTTPException (400, 404, 500) y asyncio.Lock() contra condiciones de carrera.
Unidad 3: productos.csv (inventario), ventas.csv (turno actual), Pandas y Chart.js.
Unidad 4: ventas.parquet (histórico), Polars (scan + concat) y corte de caja con APScheduler.

Levantar:  uvicorn main:app --reload   y abrir  http://127.0.0.1:8000
"""

import asyncio
import csv
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime

import pandas as pd
import polars as pl
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# ----------------------------------------------------------------------------
# Rutas de los archivos
# ----------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRODUCTOS_CSV = os.path.join(BASE_DIR, "productos.csv")
VENTAS_CSV = os.path.join(BASE_DIR, "ventas.csv")
VENTAS_PARQUET = os.path.join(BASE_DIR, "ventas.parquet")
STATIC_DIR = os.path.join(BASE_DIR, "static")

CAMPOS_PRODUCTOS = ["id", "nombre", "categoria", "precio", "stock"]
ENCABEZADO_VENTAS = ["id_venta", "fecha", "producto", "precio", "cantidad", "monto_total"]

# Mismo esquema (columnas y tipos) para ventas.csv y ventas.parquet
ESQUEMA_VENTAS = {
    "id_venta": pl.Int64,
    "fecha": pl.String,
    "producto": pl.String,
    "precio": pl.Float64,
    "cantidad": pl.Int64,
    "monto_total": pl.Float64,
}

# Corte de caja: "intervalo" (demostración en clase) o "cron" (todos los días a las 23:59)
MODO_CORTE = os.getenv("MODO_CORTE", "intervalo")
MINUTOS_CORTE = int(os.getenv("MINUTOS_CORTE", "2"))

# Un solo candado para todo lo que toca los archivos de ventas e inventario
lock = asyncio.Lock()
scheduler = AsyncIOScheduler()

# Estado que el dashboard muestra en "Corte de caja"
estado_corte = {"ultimo_corte": None, "ventas_movidas": 0, "duracion_ms": 0, "cortes_realizados": 0}
siguiente_id = {"valor": 1}


# ----------------------------------------------------------------------------
# Modelos de Pydantic (Unidad 2): validan lo que manda el cliente
# ----------------------------------------------------------------------------
class ProductoNuevo(BaseModel):
    nombre: str = Field(min_length=1, max_length=60)
    categoria: str = Field(min_length=1, max_length=40)
    precio: float = Field(gt=0)
    stock: int = Field(ge=0)


class Compra(BaseModel):
    cantidad: int = Field(gt=0, le=100)


# ----------------------------------------------------------------------------
# Funciones de archivos CSV (Unidad 3)
# ----------------------------------------------------------------------------
def leer_productos() -> list[dict]:
    productos = []
    with open(PRODUCTOS_CSV, mode="r", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            productos.append({
                "id": int(fila["id"]),
                "nombre": fila["nombre"],
                "categoria": fila["categoria"],
                "precio": float(fila["precio"]),
                "stock": int(fila["stock"]),
            })
    return productos


def guardar_productos(productos: list[dict]) -> None:
    with open(PRODUCTOS_CSV, mode="w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=CAMPOS_PRODUCTOS)
        escritor.writeheader()
        escritor.writerows(productos)


def registrar_venta(venta: dict) -> None:
    """Agrega SOLO la nueva fila al final de ventas.csv (modo "a" = append)."""
    with open(VENTAS_CSV, mode="a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=ENCABEZADO_VENTAS).writerow(venta)


def vaciar_ventas_csv() -> None:
    """Deja ventas.csv solo con la fila de encabezados."""
    with open(VENTAS_CSV, mode="w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(ENCABEZADO_VENTAS)


def contar_filas_csv() -> int:
    if not os.path.isfile(VENTAS_CSV):
        return 0
    with open(VENTAS_CSV, encoding="utf-8") as f:
        return max(sum(1 for _ in f) - 1, 0)


# ----------------------------------------------------------------------------
# Polars (Unidad 4): unión virtual del histórico + el turno actual
# ----------------------------------------------------------------------------
def obtener_lazy_ventas() -> pl.LazyFrame | None:
    """Une ventas.parquet + ventas.csv en un solo LazyFrame, sin escribir en disco."""
    fuentes = []
    if os.path.isfile(VENTAS_PARQUET):
        fuentes.append(pl.scan_parquet(VENTAS_PARQUET))
    if contar_filas_csv() > 0:
        fuentes.append(pl.scan_csv(VENTAS_CSV, schema=ESQUEMA_VENTAS))
    return pl.concat(fuentes) if fuentes else None


def calcular_siguiente_id() -> int:
    lazy = obtener_lazy_ventas()
    if lazy is None:
        return 1
    maximo = lazy.select(pl.col("id_venta").max()).collect().item()
    return (maximo or 0) + 1


# ----------------------------------------------------------------------------
# Corte de caja (Unidad 4): mueve el turno del CSV al Parquet
# ----------------------------------------------------------------------------
async def ejecutar_corte_de_caja() -> dict:
    async with lock:
        inicio = time.perf_counter()

        # 1. Leer las ventas del turno. Si no hay, no se hace nada.
        if contar_filas_csv() == 0:
            return {"mensaje": "Sin ventas nuevas en el turno", "ventas_movidas": 0}
        df_hoy = pl.read_csv(VENTAS_CSV, schema=ESQUEMA_VENTAS)

        # 2. Fusionarlas físicamente con el histórico y guardar el Parquet.
        if os.path.isfile(VENTAS_PARQUET):
            df_hist = pl.read_parquet(VENTAS_PARQUET)
            df_total = pl.concat([df_hist, df_hoy])
        else:
            df_total = df_hoy
        temporal = VENTAS_PARQUET + ".tmp"
        df_total.write_parquet(temporal)
        os.replace(temporal, VENTAS_PARQUET)  # cambio atómico: nunca queda un Parquet a medias

        # 3. Vaciar ventas.csv para el siguiente turno.
        vaciar_ventas_csv()

        duracion = round((time.perf_counter() - inicio) * 1000)
        estado_corte.update({
            "ultimo_corte": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "ventas_movidas": df_hoy.height,
            "duracion_ms": duracion,
            "cortes_realizados": estado_corte["cortes_realizados"] + 1,
        })
        print(f"[Corte de caja] {df_hoy.height} ventas pasaron al Parquet en {duracion} ms")
        return {"mensaje": "Corte realizado", "ventas_movidas": df_hoy.height, "duracion_ms": duracion}


# ----------------------------------------------------------------------------
# Ciclo de vida: arranca y detiene APScheduler junto con el servidor
# ----------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.path.isfile(VENTAS_CSV):
        vaciar_ventas_csv()
    siguiente_id["valor"] = calcular_siguiente_id()

    if MODO_CORTE == "cron":
        scheduler.add_job(ejecutar_corte_de_caja, "cron", hour=23, minute=59, id="corte")
    else:
        scheduler.add_job(ejecutar_corte_de_caja, "interval", minutes=MINUTOS_CORTE, id="corte")
    scheduler.start()
    print(f"Café Tiendita lista. Corte de caja en modo '{MODO_CORTE}'.")
    yield
    scheduler.shutdown()


app = FastAPI(title="Café Tiendita 24/7 API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------------------------------------------------
# Inventario (Unidades 1, 2 y 3)
# ----------------------------------------------------------------------------
@app.get("/productos")
async def obtener_productos():
    return leer_productos()


@app.post("/productos", status_code=201)
async def crear_producto(item: ProductoNuevo):
    async with lock:
        productos = leer_productos()
        nuevo = {
            "id": max((p["id"] for p in productos), default=0) + 1,
            "nombre": item.nombre.strip(),
            "categoria": item.categoria.strip(),
            "precio": round(item.precio, 2),
            "stock": item.stock,
        }
        productos.append(nuevo)
        try:
            guardar_productos(productos)
        except OSError:
            raise HTTPException(status_code=500, detail="No se pudo guardar productos.csv")
    return {"mensaje": "Producto agregado", "producto": nuevo}


@app.post("/productos/{producto_id}")
async def comprar_producto(producto_id: int, compra: Compra):
    async with lock:  # una compra a la vez: leer, validar, descontar y guardar
        productos = leer_productos()
        producto = next((p for p in productos if p["id"] == producto_id), None)

        if producto is None:
            raise HTTPException(status_code=404, detail="Producto no encontrado")
        if producto["stock"] == 0:
            raise HTTPException(status_code=400, detail=f"{producto['nombre']} está agotado")
        if producto["stock"] < compra.cantidad:
            raise HTTPException(
                status_code=400,
                detail=f"Stock insuficiente: solo quedan {producto['stock']} de {producto['nombre']}",
            )

        producto["stock"] -= compra.cantidad
        venta = {
            "id_venta": siguiente_id["valor"],
            "fecha": datetime.now().strftime("%Y-%m-%d"),
            "producto": producto["nombre"],
            "precio": producto["precio"],
            "cantidad": compra.cantidad,
            "monto_total": round(producto["precio"] * compra.cantidad, 2),
        }
        try:
            guardar_productos(productos)  # descuenta stock en productos.csv
            registrar_venta(venta)        # agrega UNA fila a ventas.csv (el Parquet no se toca)
        except OSError:
            raise HTTPException(status_code=500, detail="No se pudo guardar la compra")
        siguiente_id["valor"] += 1

    return {"mensaje": "Compra exitosa", "venta": venta, "stock_restante": producto["stock"]}


@app.delete("/productos/{producto_id}")
async def eliminar_producto(producto_id: int):
    async with lock:
        productos = leer_productos()
        filtrados = [p for p in productos if p["id"] != producto_id]
        if len(filtrados) == len(productos):
            raise HTTPException(status_code=404, detail="Producto no encontrado")
        try:
            guardar_productos(filtrados)
        except OSError:
            raise HTTPException(status_code=500, detail="No se pudo guardar productos.csv")
    return {"mensaje": "Producto eliminado"}


# ----------------------------------------------------------------------------
# Analítica con Polars (Unidad 4): Parquet + CSV unidos en consulta
# ----------------------------------------------------------------------------
@app.get("/api/analisis/kpis")
async def obtener_kpis():
    async with lock:
        inicio = time.perf_counter()
        lazy = obtener_lazy_ventas()
        if lazy is None:
            return {"ingresos_totales": 0, "transacciones": 0, "ticket_promedio": 0,
                    "producto_estrella": "N/A", "ventas_turno": 0, "tiempo_ms": 0}

        resumen = lazy.select(
            pl.col("monto_total").sum().alias("ingresos_totales"),
            pl.len().alias("transacciones"),
            pl.col("monto_total").mean().alias("ticket_promedio"),
        ).collect().row(0, named=True)

        estrella = (
            lazy.group_by("producto")
            .agg(pl.col("cantidad").sum())
            .sort("cantidad", descending=True)
            .limit(1)
            .collect()
        )
        tiempo_ms = round((time.perf_counter() - inicio) * 1000, 1)
        ventas_turno = contar_filas_csv()

    return {
        "ingresos_totales": round(resumen["ingresos_totales"], 2),
        "transacciones": resumen["transacciones"],
        "ticket_promedio": round(resumen["ticket_promedio"], 2),
        "producto_estrella": estrella["producto"][0],
        "ventas_turno": ventas_turno,
        "tiempo_ms": tiempo_ms,
    }


@app.get("/api/analisis/mas-vendidos")
async def obtener_mas_vendidos():
    async with lock:
        lazy = obtener_lazy_ventas()
        if lazy is None:
            return []
        df = (
            lazy.group_by("producto")
            .agg(
                pl.col("cantidad").sum().alias("unidades"),
                pl.col("monto_total").sum().round(2).alias("ingresos"),
            )
            .sort("unidades", descending=True)
            .collect()
        )
    return df.to_dicts()


@app.get("/api/analisis/ingresos-por-mes")
async def obtener_ingresos_por_mes():
    async with lock:
        lazy = obtener_lazy_ventas()
        if lazy is None:
            return []
        df = (
            lazy.with_columns(pl.col("fecha").str.slice(0, 7).alias("mes"))  # "2026-11-18" -> "2026-11"
            .group_by("mes")
            .agg(pl.col("monto_total").sum().round(2).alias("ingresos"))
            .sort("mes")
            .collect()
        )
    return df.to_dicts()


@app.get("/api/analisis/por-categoria")
async def obtener_por_categoria():
    async with lock:
        lazy = obtener_lazy_ventas()
        if lazy is None:
            return []
        # JOIN (desnormalizar): cada venta toma la categoría de su producto en productos.csv
        catalogo = pl.scan_csv(PRODUCTOS_CSV).select(
            pl.col("nombre").alias("producto"), "categoria"
        )
        df = (
            lazy.join(catalogo, on="producto", how="left")
            .with_columns(pl.col("categoria").fill_null("Descontinuado"))
            .group_by("categoria")
            .agg(pl.col("monto_total").sum().round(2).alias("ingresos"))
            .sort("ingresos", descending=True)
            .collect()
        )
    return df.to_dicts()


# ----------------------------------------------------------------------------
# Pandas (Unidad 3) sigue en el proyecto: análisis del inventario
# ----------------------------------------------------------------------------
@app.get("/api/pandas/inventario")
async def analisis_inventario_pandas():
    async with lock:
        df = pd.read_csv(PRODUCTOS_CSV)
    if df.empty:
        return {"por_categoria": [], "stock_bajo": [], "valor_total": 0}

    df["valor_inventario"] = df["precio"] * df["stock"]  # columna calculada
    por_categoria = (
        df.groupby("categoria", as_index=False)
        .agg(productos=("id", "count"), piezas=("stock", "sum"), valor=("valor_inventario", "sum"))
        .sort_values("valor", ascending=False)
    )
    stock_bajo = df.loc[df["stock"] < 10, ["nombre", "stock"]].sort_values("stock")

    return {
        "por_categoria": por_categoria.to_dict(orient="records"),
        "stock_bajo": stock_bajo.to_dict(orient="records"),
        "valor_total": round(float(df["valor_inventario"].sum()), 2),
    }


# ----------------------------------------------------------------------------
# Corte de caja manual y estado
# ----------------------------------------------------------------------------
@app.post("/api/corte")
async def corte_manual():
    return await ejecutar_corte_de_caja()


@app.get("/api/corte/estado")
async def obtener_estado_corte():
    trabajo = scheduler.get_job("corte")
    proximo = trabajo.next_run_time.strftime("%Y-%m-%d %H:%M:%S") if trabajo and trabajo.next_run_time else None
    parquet_filas = 0
    if os.path.isfile(VENTAS_PARQUET):
        parquet_filas = pl.scan_parquet(VENTAS_PARQUET).select(pl.len()).collect().item()
    return {
        **estado_corte,
        "modo": MODO_CORTE,
        "proximo_corte": proximo,
        "ventas_csv": contar_filas_csv(),
        "ventas_parquet": parquet_filas,
    }


# ----------------------------------------------------------------------------
# Cliente web: la misma API sirve el HTML, CSS y JS
# ----------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
async def inicio():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
