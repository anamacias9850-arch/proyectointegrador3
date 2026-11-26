"""
ejercicios_pandas.py — Café Tiendita
Demostración de los usos de Pandas con los datos de la tienda (Proyecto 3 + Proyecto 4).

Ejecutar:  python ejercicios_pandas.py
Requiere:  productos.csv, ventas_proyecto3.csv y ventas.parquet (python generar_parquet.py)

Cada ejercicio imprime un título y su resultado. Al final se compara Pandas contra Polars
con el mismo cálculo sobre 1.5 millones de ventas.
"""

import os
import time

import numpy as np
import pandas as pd
import polars as pl

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRODUCTOS_CSV = os.path.join(BASE_DIR, "productos.csv")
VENTAS_P3_CSV = os.path.join(BASE_DIR, "ventas_proyecto3.csv")
VENTAS_PARQUET = os.path.join(BASE_DIR, "ventas.parquet")
SALIDAS = os.path.join(BASE_DIR, "salidas_pandas")

pd.set_option("display.width", 120)


def titulo(numero, texto):
    print(f"\n{'=' * 70}\nEjercicio {numero}. {texto}\n{'=' * 70}")


# ----------------------------------------------------------------------------
# 1. Leer archivos CSV y explorar la tabla
# ----------------------------------------------------------------------------
titulo(1, "Leer productos.csv y explorar (head, shape, dtypes, describe)")
productos = pd.read_csv(PRODUCTOS_CSV)
print(productos.head())
print("\nFilas y columnas:", productos.shape)
print("\nTipos de dato:\n", productos.dtypes)
print("\nEstadística de precio y stock:\n", productos[["precio", "stock"]].describe().round(2))

# ----------------------------------------------------------------------------
# 2. Seleccionar columnas y filtrar filas
# ----------------------------------------------------------------------------
titulo(2, "Filtrar: bebidas con precio mayor a $50 y productos con stock bajo")
bebidas_caras = productos[(productos["categoria"].str.startswith("Bebidas")) & (productos["precio"] > 50)]
print(bebidas_caras[["nombre", "categoria", "precio"]])
print("\nStock bajo (< 10):")
print(productos.loc[productos["stock"] < 10, ["nombre", "stock"]])

# ----------------------------------------------------------------------------
# 3. Columnas calculadas (operaciones vectorizadas)
# ----------------------------------------------------------------------------
titulo(3, "Columna calculada: valor del inventario = precio x stock")
productos["valor_inventario"] = productos["precio"] * productos["stock"]
productos["precio_con_iva"] = (productos["precio"] * 1.16).round(2)
print(productos[["nombre", "precio", "stock", "valor_inventario", "precio_con_iva"]])
print(f"\nValor total del inventario: ${productos['valor_inventario'].sum():,.2f}")

# ----------------------------------------------------------------------------
# 4. Ordenar
# ----------------------------------------------------------------------------
titulo(4, "Ordenar por valor del inventario (mayor a menor)")
print(productos.sort_values("valor_inventario", ascending=False)[["nombre", "valor_inventario"]])

# ----------------------------------------------------------------------------
# 5. Agrupar con groupby y agg
# ----------------------------------------------------------------------------
titulo(5, "groupby: resumen del inventario por categoría")
resumen_categoria = productos.groupby("categoria").agg(
    productos=("id", "count"),
    piezas=("stock", "sum"),
    precio_promedio=("precio", "mean"),
    valor=("valor_inventario", "sum"),
).round(2)
print(resumen_categoria)

# ----------------------------------------------------------------------------
# 6. Ventas reales del Proyecto 3: KPIs como en la Unidad 3
# ----------------------------------------------------------------------------
titulo(6, "KPIs con Pandas sobre las ventas reales del Proyecto 3")
ventas_p3 = pd.read_csv(VENTAS_P3_CSV)
print(ventas_p3)
print(f"\nIngresos totales: ${ventas_p3['total'].sum():,.2f}")
print(f"Transacciones:    {len(ventas_p3)}")
print(f"Ticket promedio:  ${ventas_p3['total'].mean():,.2f}")
print(f"Producto estrella (unidades): {ventas_p3.groupby('producto')['cantidad'].sum().idxmax()}")
print("\nComo lo devolvía la API (to_dict orient='records'):")
print(ventas_p3.groupby("producto", as_index=False)["total"].sum().to_dict(orient="records"))

# ----------------------------------------------------------------------------
# 7. Fechas: convertir texto a fecha y agrupar por día
# ----------------------------------------------------------------------------
titulo(7, "Fechas: to_datetime, día de la semana y ventas por fecha")
ventas_p3["fecha"] = pd.to_datetime(ventas_p3["fecha"])
ventas_p3["dia_semana"] = ventas_p3["fecha"].dt.day_name()
print(ventas_p3[["fecha", "dia_semana", "producto", "total"]])
print("\nIngresos por fecha:")
print(ventas_p3.groupby(ventas_p3["fecha"].dt.date)["total"].sum())

# ----------------------------------------------------------------------------
# 8. merge: unir ventas con el catálogo (desnormalizar, como en la presentación)
# ----------------------------------------------------------------------------
titulo(8, "merge: desnormalizar ventas_raw + productos (JOIN por id)")
# Tabla normalizada: la venta solo guarda el id del producto
ventas_raw = pd.DataFrame({
    "id_venta": [101, 102, 103, 104],
    "id_prod": [1, 5, 2, 1],
    "cantidad": [3, 1, 2, 4],
})
catalogo = productos.rename(columns={"id": "id_prod"})[["id_prod", "nombre", "categoria", "precio"]]
tabla_plana = ventas_raw.merge(catalogo, on="id_prod", how="left")
tabla_plana["total"] = tabla_plana["precio"] * tabla_plana["cantidad"]
print("ventas_raw (normalizada):\n", ventas_raw)
print("\ntabla_plana (desnormalizada):\n", tabla_plana)

# ----------------------------------------------------------------------------
# 9. Tabla dinámica (pivot_table)
# ----------------------------------------------------------------------------
titulo(9, "pivot_table: unidades por producto y fecha (ventas del Proyecto 3)")
pivote = ventas_p3.pivot_table(
    index="producto", columns=ventas_p3["fecha"].dt.strftime("%m-%d"),
    values="cantidad", aggfunc="sum", fill_value=0,
)
print(pivote)

# ----------------------------------------------------------------------------
# 10. Datos faltantes y duplicados (limpieza)
# ----------------------------------------------------------------------------
titulo(10, "Limpieza: valores nulos (isna, fillna, dropna) y duplicados")
sucio = pd.DataFrame({
    "producto": ["Espresso Doble", "Latte Vainilla", None, "Espresso Doble", "Espresso Doble"],
    "cantidad": [2, np.nan, 1, 2, 2],
    "precio": [45.0, 60.0, 52.0, 45.0, 45.0],
})
print("Antes:\n", sucio)
print("\nNulos por columna:\n", sucio.isna().sum())
limpio = (
    sucio.dropna(subset=["producto"])          # sin producto no sirve la fila
    .fillna({"cantidad": 1})                   # cantidad faltante = 1 pieza
    .drop_duplicates()                         # filas repetidas
    .astype({"cantidad": "int64"})
)
print("\nDespués:\n", limpio)

# ----------------------------------------------------------------------------
# 11. value_counts y apply
# ----------------------------------------------------------------------------
titulo(11, "value_counts y apply: clasificar productos por precio")
productos["rango_precio"] = productos["precio"].apply(
    lambda p: "Económico" if p < 50 else ("Medio" if p < 100 else "Premium")
)
print(productos[["nombre", "precio", "rango_precio"]])
print("\nProductos por rango:\n", productos["rango_precio"].value_counts())

# ----------------------------------------------------------------------------
# 12. Exportar resultados
# ----------------------------------------------------------------------------
titulo(12, "Exportar: to_csv y to_parquet")
os.makedirs(SALIDAS, exist_ok=True)
resumen_categoria.to_csv(os.path.join(SALIDAS, "resumen_categoria.csv"))
tabla_plana.to_parquet(os.path.join(SALIDAS, "tabla_plana.parquet"), index=False)
print("Guardados en la carpeta salidas_pandas/: resumen_categoria.csv y tabla_plana.parquet")

# ----------------------------------------------------------------------------
# 13. Pandas vs Polars sobre 1.5 millones de ventas
# ----------------------------------------------------------------------------
titulo(13, "Pandas vs Polars: unidades por producto en el histórico ventas.parquet")
if not os.path.isfile(VENTAS_PARQUET):
    print("Primero ejecuta: python generar_parquet.py")
else:
    t0 = time.perf_counter()
    df_pd = pd.read_parquet(VENTAS_PARQUET)  # Pandas carga TODO el archivo en RAM
    res_pd = df_pd.groupby("producto")["cantidad"].sum().sort_values(ascending=False)
    t_pandas = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    res_pl = (  # Polars: plan perezoso, solo lee 2 columnas y usa todos los núcleos
        pl.scan_parquet(VENTAS_PARQUET)
        .group_by("producto")
        .agg(pl.col("cantidad").sum())
        .sort("cantidad", descending=True)
        .collect()
    )
    t_polars = (time.perf_counter() - t0) * 1000

    print(f"Filas analizadas: {len(df_pd):,}")
    print(f"Memoria del DataFrame de Pandas: {df_pd.memory_usage(deep=True).sum() / 1_048_576:,.0f} MB")
    print("\nResultado Pandas:\n", res_pd)
    print("\nResultado Polars:\n", res_pl)
    print(f"\nTiempo Pandas: {t_pandas:,.0f} ms | Tiempo Polars: {t_polars:,.0f} ms")
    print("Conclusión: el resultado es el mismo; Polars es más rápido porque lee solo las")
    print("columnas necesarias y trabaja en paralelo. Pandas sigue siendo ideal para tablas")
    print("pequeñas como productos.csv, donde su sintaxis es muy clara.")
