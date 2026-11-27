# ☕ Café Tiendita — Tienda 24/7 con Big Data

**Proyecto 4 · Programación IV.** Continuación del Proyecto 3 (*Café & Código*): la misma tienda de café con inventario, compras y dashboard, ahora con **1,500,000 ventas históricas** en Parquet, consultas con **Polars** y un **corte de caja automático** con **APScheduler**.

Identidad visual inspirada en Hogwarts: tipografías Cinzel y EB Garamond (Google Fonts) y la paleta de las cuatro casas (escarlata y oro, verde, azul y amarillo) sobre fondo pergamino.

**Autora:** Ana Elena Macías Amezcua

## Qué hace

- Muestra el inventario de la cafetería (`productos.csv`) y permite agregar, comprar y eliminar productos.
- Cada compra descuenta el stock y agrega **una sola fila** a `ventas.csv` (el turno actual).
- El dashboard (tarjetas KPI y 3 gráficas en Chart.js) suma al instante el histórico `ventas.parquet` y el turno `ventas.csv` con `pl.concat()`, sin duplicar ventas.
- Cada 2 minutos (o todos los días a las 23:59) el **corte de caja** pasa las ventas del CSV al Parquet y deja el CSV vacío.

## Lo implementado en cada unidad

| Unidad | Tema | En el proyecto |
| --- | --- | --- |
| 1 | API y cliente web | FastAPI (`main.py`) con GET, POST y DELETE; cliente HTML/CSS/JS en `static/` que usa `fetch()` |
| 2 | Buenas prácticas y fallas | Modelos Pydantic (`ProductoNuevo`, `Compra`), `HTTPException` 400/404/500, `asyncio.Lock()` contra condiciones de carrera |
| 3 | Persistencia y visualización | `productos.csv` y `ventas.csv`; análisis de inventario con **Pandas** (`/api/pandas/inventario`); gráficas con **Chart.js** |
| 4 | Big Data y 24/7 | `generar_parquet.py` (NumPy + Polars), `ventas.parquet`, endpoints con `pl.scan_parquet()` + `pl.scan_csv()` + `pl.concat()`, corte con `AsyncIOScheduler` en el `lifespan` |

## Estructura

```
proyectointegrador3/
├── main.py                 # API FastAPI: inventario, compras, analítica, corte de caja
├── generar_parquet.py      # crea ventas.parquet (1.5 M ventas) con NumPy + Polars
├── ejercicios_pandas.py    # 13 ejercicios que demuestran los usos de Pandas
├── productos.csv           # inventario (catálogo del Proyecto 3)
├── ventas.csv              # plantilla del turno actual (solo encabezados)
├── ventas_proyecto3.csv    # las 7 ventas reales del Proyecto 3
├── requirements.txt
└── static/
    ├── index.html          # dashboard
    ├── styles.css
    └── app.js              # fetch() + Chart.js
```

`ventas.parquet` **no se sube a GitHub**: se genera con `generar_parquet.py` (paso 4).

## Librerías

FastAPI, Uvicorn, Pandas, Polars, NumPy, APScheduler y PyArrow (para que Pandas lea Parquet). En el navegador: Chart.js 4.4.1 desde CDN.

## Cómo levantar la aplicación

```bash
# 1. Clonar y entrar a la carpeta
git clone https://github.com/anamacias9850-arch/proyectointegrador3.git
cd proyectointegrador3

# 2. Crear y activar un entorno virtual
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

# 3. Instalar librerías
pip install -r requirements.txt

# 4. Generar el histórico (una sola vez)
python generar_parquet.py

# 5. Levantar el servidor
python -m uvicorn main:app --reload
```

Abrir **http://127.0.0.1:8000** en el navegador. Se usa `python -m uvicorn` para que corra con el Python del entorno virtual (evita el error `No module named 'polars'` si también tienes Anaconda). La documentación interactiva de la API está en http://127.0.0.1:8000/docs.

Para el corte diario a las 23:59 en lugar de cada 2 minutos:

```bash
# macOS/Linux
MODO_CORTE=cron python -m uvicorn main:app
# Windows PowerShell
$env:MODO_CORTE="cron"; python -m uvicorn main:app
```

Para correr los ejercicios de Pandas: `python ejercicios_pandas.py`

## Endpoints

| Método | Ruta | Qué hace |
| --- | --- | --- |
| GET | `/productos` | Lista el inventario |
| POST | `/productos` | Crea un producto (`{nombre, categoria, precio, stock}`) |
| POST | `/productos/{id}` | Compra (`{cantidad}`): descuenta stock y anota en `ventas.csv` |
| DELETE | `/productos/{id}` | Elimina un producto |
| GET | `/api/analisis/kpis` | Ingresos, transacciones, ticket promedio, producto estrella y tiempo de Polars |
| GET | `/api/analisis/mas-vendidos` | Unidades e ingresos por producto |
| GET | `/api/analisis/ingresos-por-mes` | Serie mensual de ingresos |
| GET | `/api/analisis/por-categoria` | Ingresos por categoría (JOIN con `productos.csv`) |
| GET | `/api/pandas/inventario` | Valor del inventario por categoría y stock bajo (Pandas) |
| POST | `/api/corte` | Corte de caja manual |
| GET | `/api/corte/estado` | Ventas en CSV y Parquet, último y próximo corte |

## Demostración de 1 minuto

1. `python generar_parquet.py` → 1,500,000 ventas en ~1 segundo (5.7 MB).
2. `python -m uvicorn main:app --reload` y abrir http://127.0.0.1:8000. Debajo de los KPIs aparece cuánto tardó Polars (~25 ms).
3. Comprar un producto: **Transacciones** sube exactamente 1 y **Turno actual (ventas.csv)** también sube 1.
4. Presionar **Hacer corte ahora** (o esperar 2 minutos): el CSV queda en 0, el Parquet aumenta y el total de transacciones no cambia.

## Pruebas realizadas

- 20 compras simultáneas de un producto con stock 7 → **7 ventas y 13 rechazos (400)**; el stock nunca quedó negativo.
- Comprar un producto agotado → `400 "… está agotado"`; id inexistente → `404`; `cantidad: 0` → `422` (Pydantic).
- Corte automático: 7 ventas pasaron del CSV al Parquet en 118 ms; total 1,500,008 sin `id_venta` repetidos.
