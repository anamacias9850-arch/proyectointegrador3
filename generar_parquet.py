"""
generar_parquet.py — Café Tiendita (Proyecto 4, Unidad 4)

Crea el histórico masivo de ventas en ventas.parquet:
  1. Toma los productos y precios reales de productos.csv (catálogo del Proyecto 3).
  2. Simula ventas con NumPy (sin ciclos for) del 2025-01-01 al 2026-11-15.
  3. Agrega al final las 7 ventas reales del Proyecto 3 (ventas_proyecto3.csv),
     hasta sumar exactamente 1,500,000 ventas.
  4. Une los vectores en una tabla de Polars y la guarda con .write_parquet().

El esquema es idéntico al de ventas.csv:
  id_venta (Int64), fecha (String), producto (String),
  precio (Float64), cantidad (Int64), monto_total (Float64)

Ejecución (una sola vez, antes de levantar el servidor):
    python generar_parquet.py
"""

import os
import time

import numpy as np
import polars as pl

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRODUCTOS_CSV = os.path.join(BASE_DIR, "productos.csv")
VENTAS_P3_CSV = os.path.join(BASE_DIR, "ventas_proyecto3.csv")
VENTAS_PARQUET = os.path.join(BASE_DIR, "ventas.parquet")

TOTAL_VENTAS = 1_500_000  # entre 1 y 2 millones, como pide la especificación

# Esquema único que comparten ventas.csv y ventas.parquet
ESQUEMA_VENTAS = {
    "id_venta": pl.Int64,
    "fecha": pl.String,
    "producto": pl.String,
    "precio": pl.Float64,
    "cantidad": pl.Int64,
    "monto_total": pl.Float64,
}


def main():
    inicio = time.perf_counter()

    # 1) Catálogo real de la tienda (Proyecto 3)
    catalogo = pl.read_csv(PRODUCTOS_CSV)
    nombres = np.array(catalogo["nombre"].to_list())
    precios = catalogo["precio"].to_numpy()

    # 2) Ventas reales del Proyecto 3, convertidas al esquema nuevo
    reales = pl.read_csv(VENTAS_P3_CSV).rename({"total": "monto_total"})
    n_reales = reales.height
    n_simuladas = TOTAL_VENTAS - n_reales
    reales = (
        reales.with_row_index("id_venta", offset=n_simuladas + 1)  # ids al final
        .select(list(ESQUEMA_VENTAS))
        .cast(ESQUEMA_VENTAS)
    )

    # 3) Ventas simuladas con vectores NumPy
    rng = np.random.default_rng(seed=2026)  # semilla: siempre los mismos datos

    # Cada producto tiene una probabilidad distinta (el espresso se vende más)
    pesos = np.array([0.30, 0.25, 0.20, 0.17, 0.08])[: len(nombres)]
    pesos = pesos / pesos.sum()
    indices = rng.choice(len(nombres), size=n_simuladas, p=pesos)

    prod_elegidos = nombres[indices]          # nombre de cada venta
    precios_arr = precios[indices]            # precio exacto de cada venta
    cantidades = rng.integers(1, 6, size=n_simuladas)  # de 1 a 5 piezas
    monto_total = np.round(precios_arr * cantidades, 2)  # multiplicación vectorizada

    # Fechas entre el 1 de enero de 2025 y el 15 de noviembre de 2026 (antes de las ventas reales)
    dia_inicio = np.datetime64("2025-01-01")
    dias_rango = int((np.datetime64("2026-11-15") - dia_inicio).astype(int))
    fechas = np.sort(dia_inicio + rng.integers(0, dias_rango + 1, size=n_simuladas))
    fechas_txt = np.datetime_as_string(fechas, unit="D")

    # Ids consecutivos 1, 2, 3 ... sin ciclos de Python
    ids = np.arange(1, n_simuladas + 1)

    simuladas = pl.DataFrame(
        {
            "id_venta": ids,
            "fecha": fechas_txt,
            "producto": prod_elegidos,
            "precio": precios_arr,
            "cantidad": cantidades,
            "monto_total": monto_total,
        }
    ).cast(ESQUEMA_VENTAS)

    # 4) Tabla final: simuladas + reales (en orden de fecha), exportada a Parquet comprimido
    ventas = pl.concat([simuladas, reales])
    ventas.write_parquet(VENTAS_PARQUET)

    segundos = time.perf_counter() - inicio
    peso_mb = os.path.getsize(VENTAS_PARQUET) / 1_048_576
    print(f"Listo: {ventas.height:,} ventas en ventas.parquet")
    print(f"  - {n_simuladas:,} simuladas + {n_reales} ventas reales del Proyecto 3")
    print(f"  - Tiempo: {segundos:.2f} s | Peso: {peso_mb:.1f} MB")
    print(ventas.schema)


if __name__ == "__main__":
    main()
