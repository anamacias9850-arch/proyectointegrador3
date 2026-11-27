// app.js — Café Tiendita
// El cliente habla con la API usando fetch() y redibuja todo sin recargar la página.

const API_URL = "";  // misma dirección que el servidor (http://127.0.0.1:8000)
const COLORES = ["#740001", "#1a472a", "#0e1a40", "#ecb939", "#5d5d5d", "#946b2d"]; // colores de las 4 casas

// Una variable por gráfica para poder destruirla antes de volver a dibujarla
let chartMasVendidos = null;
let chartCategorias = null;
let chartMeses = null;

const dinero = n => n.toLocaleString("es-MX", { style: "currency", currency: "MXN" });
const entero = n => n.toLocaleString("es-MX");

document.addEventListener("DOMContentLoaded", () => {
    actualizarTodo();
    setInterval(cargarEstadoCorte, 10000); // el corte automático se ve sin recargar
});

async function actualizarTodo() {
    await Promise.all([
        cargarProductos(),
        cargarKPIs(),
        cargarGraficas(),
        cargarEstadoCorte(),
        cargarInventarioPandas(),
    ]);
}

function avisar(texto, error = false) {
    const caja = document.getElementById("aviso");
    caja.textContent = texto;
    caja.className = "aviso visible" + (error ? " error" : "");
    setTimeout(() => (caja.className = "aviso"), 3000);
}

// ---------------- Inventario ----------------
async function cargarProductos() {
    const res = await fetch(`${API_URL}/productos`);
    const productos = await res.json();
    const tbody = document.getElementById("tabla-productos");
    tbody.innerHTML = "";

    productos.forEach(p => {
        const agotado = p.stock === 0;
        tbody.innerHTML += `
            <tr>
                <td>${p.id}</td>
                <td>${p.nombre}</td>
                <td>${p.categoria}</td>
                <td>${dinero(p.precio)}</td>
                <td>${agotado ? '<span class="agotado">Agotado</span>' : p.stock}</td>
                <td><input type="number" id="cant-${p.id}" value="1" min="1" max="${Math.max(p.stock, 1)}" class="cantidad" ${agotado ? "disabled" : ""}></td>
                <td>
                    <button class="btn-comprar" onclick="comprarProducto(${p.id})" ${agotado ? "disabled" : ""}>Comprar</button>
                    <button class="btn-eliminar" onclick="eliminarProducto(${p.id})">Eliminar</button>
                </td>
            </tr>`;
    });
}

document.getElementById("form-producto").addEventListener("submit", async (e) => {
    e.preventDefault();
    const nuevo = {
        nombre: document.getElementById("nombre").value,
        categoria: document.getElementById("categoria").value,
        precio: parseFloat(document.getElementById("precio").value),
        stock: parseInt(document.getElementById("stock").value),
    };
    const res = await fetch(`${API_URL}/productos`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(nuevo),
    });
    if (res.ok) {
        e.target.reset();
        avisar("Producto agregado");
        await Promise.all([cargarProductos(), cargarInventarioPandas()]);
    } else {
        avisar("Revisa los datos del producto", true);
    }
});

async function comprarProducto(id) {
    const cantidad = parseInt(document.getElementById(`cant-${id}`).value);
    const res = await fetch(`${API_URL}/productos/${id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cantidad }),
    });
    const datos = await res.json();

    if (res.ok) {
        avisar(`Compra registrada: ${datos.venta.producto} x${datos.venta.cantidad}`);
        await actualizarTodo(); // inventario, KPIs y gráficas al instante
    } else {
        // 400 (agotado / stock insuficiente), 404 (no existe) o 422 (dato inválido)
        const mensaje = typeof datos.detail === "string" ? datos.detail : "Cantidad no válida";
        avisar(mensaje, true);
    }
}

async function eliminarProducto(id) {
    if (!confirm("¿Eliminar este producto?")) return;
    const res = await fetch(`${API_URL}/productos/${id}`, { method: "DELETE" });
    if (res.ok) avisar("Producto eliminado");
    await Promise.all([cargarProductos(), cargarInventarioPandas(), cargarGraficas()]);
}

// ---------------- KPIs (Polars) ----------------
async function cargarKPIs() {
    const res = await fetch(`${API_URL}/api/analisis/kpis`);
    const d = await res.json();
    document.getElementById("kpi-ingresos").textContent = dinero(d.ingresos_totales);
    document.getElementById("kpi-transacciones").textContent = entero(d.transacciones);
    document.getElementById("kpi-ticket").textContent = dinero(d.ticket_promedio);
    document.getElementById("kpi-estrella").textContent = d.producto_estrella;
    document.getElementById("nota-polars").textContent =
        `Polars procesó ${entero(d.transacciones)} ventas (Parquet + CSV) en ${d.tiempo_ms} ms`;
}

// ---------------- Gráficas (Chart.js) ----------------
async function cargarGraficas() {
    const [masVendidos, categorias, meses] = await Promise.all([
        fetch(`${API_URL}/api/analisis/mas-vendidos`).then(r => r.json()),
        fetch(`${API_URL}/api/analisis/por-categoria`).then(r => r.json()),
        fetch(`${API_URL}/api/analisis/ingresos-por-mes`).then(r => r.json()),
    ]);

    // Barras: unidades por producto
    if (chartMasVendidos) chartMasVendidos.destroy();
    chartMasVendidos = new Chart(document.getElementById("graficaMasVendidos"), {
        type: "bar",
        data: {
            labels: masVendidos.map(d => d.producto),
            datasets: [{ label: "Unidades", data: masVendidos.map(d => d.unidades), backgroundColor: "#740001" }],
        },
        options: {
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: { callbacks: { afterLabel: ctx => `Ingresos: ${dinero(masVendidos[ctx.dataIndex].ingresos)}` } },
            },
        },
    });

    // Dona: ingresos por categoría
    if (chartCategorias) chartCategorias.destroy();
    chartCategorias = new Chart(document.getElementById("graficaCategorias"), {
        type: "doughnut",
        data: {
            labels: categorias.map(d => d.categoria),
            datasets: [{ data: categorias.map(d => d.ingresos), backgroundColor: COLORES }],
        },
        options: {
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "right" },
                tooltip: { callbacks: { label: ctx => `${ctx.label}: ${dinero(ctx.parsed)}` } },
            },
        },
    });

    // Línea: ingresos por mes
    if (chartMeses) chartMeses.destroy();
    chartMeses = new Chart(document.getElementById("graficaMeses"), {
        type: "line",
        data: {
            labels: meses.map(d => d.mes),
            datasets: [{
                label: "Ingresos ($)",
                data: meses.map(d => d.ingresos),
                borderColor: "#d3a625",
                backgroundColor: "rgba(211,166,37,0.15)",
                fill: true,
                tension: 0.25,
            }],
        },
        options: {
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: true } },  // eje desde 0 para no exagerar cambios
            plugins: { legend: { display: false } },
        },
    });
}

// ---------------- Corte de caja ----------------
async function cargarEstadoCorte() {
    const res = await fetch(`${API_URL}/api/corte/estado`);
    const e = await res.json();
    document.getElementById("corte-csv").textContent = entero(e.ventas_csv);
    document.getElementById("corte-parquet").textContent = entero(e.ventas_parquet);
    const ultimo = e.ultimo_corte
        ? `Último corte: ${e.ultimo_corte} (${e.ventas_movidas} ventas en ${e.duracion_ms} ms)`
        : "Aún no hay cortes en esta sesión";
    const modo = e.modo === "cron" ? "diario a las 23:59" : "automático por intervalo";
    document.getElementById("corte-info").textContent =
        `${ultimo} · Próximo corte ${modo}: ${e.proximo_corte ?? "—"}`;
}

document.getElementById("btn-corte").addEventListener("click", async () => {
    const res = await fetch(`${API_URL}/api/corte`, { method: "POST" });
    const d = await res.json();
    avisar(d.ventas_movidas ? `Corte: ${d.ventas_movidas} ventas pasaron al Parquet` : d.mensaje);
    await actualizarTodo();
});

// ---------------- Inventario con Pandas ----------------
async function cargarInventarioPandas() {
    const res = await fetch(`${API_URL}/api/pandas/inventario`);
    const d = await res.json();
    document.getElementById("pandas-total").textContent = `Valor del inventario: ${dinero(d.valor_total)}`;
    document.getElementById("tabla-pandas").innerHTML = d.por_categoria
        .map(c => `<tr><td>${c.categoria}</td><td>${c.productos}</td><td>${c.piezas}</td><td>${dinero(c.valor)}</td></tr>`)
        .join("");
    document.getElementById("lista-stock-bajo").innerHTML = d.stock_bajo.length
        ? d.stock_bajo.map(p => `<li>${p.nombre}: ${p.stock}</li>`).join("")
        : "<li>Todo el inventario está bien surtido</li>";
}
