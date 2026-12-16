// Spotter: panel de soporte.
// Consulta la API cada 5 segundos y pinta el estado de la red, el mapa de zonas y las ultimas incidencias.
// Todo el texto que viene de la API se inserta con textContent (nunca como HTML).

const INTERVALO_MS = 5000;
const NOMBRES_SERVICIO = { fibra: "Fibra", movil: "Móvil", fijo: "Fijo", tv: "Televisión" };
const NOMBRES_CATEGORIA = {
  sin_servicio: "Sin servicio",
  lentitud: "Lentitud",
  cortes_intermitentes: "Cortes intermitentes",
  equipo_cliente: "Equipo del cliente",
  llamadas: "Llamadas",
  otros: "Otros",
};

const $ = (id) => document.getElementById(id);
let masivasAnteriores = new Set();

async function pedir(ruta, opciones) {
  const respuesta = await fetch(ruta, opciones);
  const datos = await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    const error = new Error(`La API respondió ${respuesta.status}`);
    error.datos = datos;
    throw error;
  }
  const total = respuesta.headers.get("X-Total-Count");
  if (total !== null) datos.total = Number(total);
  return datos;
}

function crear(etiqueta, clase, texto) {
  const el = document.createElement(etiqueta);
  if (clase) el.className = clase;
  if (texto !== undefined) el.textContent = texto;
  return el;
}

// "Hoy 19:29:04", "Ayer 17:47:27" o "07/12/2026 20:28" para fechas anteriores
function fechaHora(fechaIso) {
  const fecha = new Date(fechaIso);
  const hoy = new Date();
  const ayer = new Date(hoy);
  ayer.setDate(hoy.getDate() - 1);
  const mismoDia = (a, b) => a.toDateString() === b.toDateString();
  if (mismoDia(fecha, hoy)) return `Hoy ${hora(fechaIso)}`;
  if (mismoDia(fecha, ayer)) return `Ayer ${hora(fechaIso)}`;
  return fecha.toLocaleString("es-ES", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function hora(fechaIso) {
  return new Date(fechaIso).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

// --- Ventana de comentario (obligatorio al cerrar o reabrir) ---
function pedirComentario({ titulo, detalle, textoBoton }) {
  const dialogo = $("dialogo");
  const texto = $("dialogo-comentario");
  $("dialogo-titulo").textContent = titulo;
  $("dialogo-detalle").textContent = detalle;
  $("dialogo-confirmar").textContent = textoBoton;
  $("dialogo-error").textContent = "";
  texto.value = "";
  dialogo.showModal();
  texto.focus();

  return new Promise((resolver) => {
    const terminar = (valor) => {
      $("dialogo-form").onsubmit = null;
      $("dialogo-cancelar").onclick = null;
      dialogo.onclose = null;
      if (dialogo.open) dialogo.close();
      resolver(valor);
    };
    $("dialogo-form").onsubmit = (e) => {
      e.preventDefault();
      const comentario = texto.value.trim();
      if (comentario.length < 3) {
        $("dialogo-error").textContent = "Escribe un comentario de al menos 3 caracteres.";
        texto.focus();
        return;
      }
      terminar(comentario);
    };
    $("dialogo-cancelar").onclick = () => terminar(null);
    dialogo.onclose = () => terminar(null); // tecla Escape
  });
}

// --- Franja de estado ---
function pintarEstado({ masivas, umbral, ventana_minutos }) {
  const franja = $("estado");
  const claves = new Set(masivas.map((m) => `${m.codigo_postal}-${m.tipo}`));
  const hayNueva = [...claves].some((c) => !masivasAnteriores.has(c));
  masivasAnteriores = claves;

  if (masivas.length === 0) {
    franja.className = "estado estado--ok";
    $("estado-titulo").textContent = "Red estable: ninguna caída masiva";
    $("estado-detalle").textContent =
      `Se avisa cuando una zona recibe ${umbral} incidencias del mismo servicio en ${ventana_minutos} minutos.`;
    return;
  }

  const principal = masivas[0];
  franja.className = "estado estado--alerta" + (hayNueva ? " estado--nueva" : "");
  $("estado-titulo").textContent =
    `Posible caída masiva de ${NOMBRES_SERVICIO[principal.tipo].toLowerCase()} en el ${principal.codigo_postal}`;
  const resto = masivas.length > 1 ? ` Hay ${masivas.length} zonas afectadas en total.` : "";
  $("estado-detalle").textContent =
    `${principal.incidencias} incidencias en los últimos ${ventana_minutos} minutos (umbral: ${umbral}).${resto}`;
}

// --- Mapa de Espana (Leaflet + OpenStreetMap) ---
const COLORES = { normal: "#1f5fad", carga: "#d98200", masiva: "#c4122f" };
let capaCirculos = null;

function iniciarMapaEspana() {
  if (!window.L) {               // sin conexion a la CDN: el resto del panel sigue funcionando
    $("espana").hidden = true;
    $("espana-error").hidden = false;
    return;
  }
  const mapa = L.map("espana", { scrollWheelZoom: false });
  mapa.fitBounds([[35.8, -9.4], [43.9, 4.4]]); // peninsula y Baleares
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 12,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(mapa);
  capaCirculos = L.layerGroup().addTo(mapa);
}

function pintarMapaEspana(incidencias, { umbral, ventana_minutos, masivas }) {
  if (!capaCirculos) return;
  const limite = Date.now() - ventana_minutos * 60 * 1000;
  const provincias = new Map(); // "28" -> { total, codigos: {cp: n}, porZonaServicio: {"cp-tipo": n} }

  for (const i of incidencias) {
    if (new Date(i.creada_en).getTime() < limite) continue;
    const prefijo = i.codigo_postal.slice(0, 2);
    if (!PROVINCIAS[prefijo]) continue; // codigo postal que no corresponde a ninguna provincia
    const p = provincias.get(prefijo) || { total: 0, codigos: {}, porZonaServicio: {} };
    p.total += 1;
    p.codigos[i.codigo_postal] = (p.codigos[i.codigo_postal] || 0) + 1;
    const clave = `${i.codigo_postal}-${i.tipo}`;
    p.porZonaServicio[clave] = (p.porZonaServicio[clave] || 0) + 1;
    provincias.set(prefijo, p);
  }
  const provinciasConAveria = new Set(masivas.map((m) => m.codigo_postal.slice(0, 2)));

  capaCirculos.clearLayers();
  for (const [prefijo, p] of provincias) {
    const [nombre, lat, lon] = PROVINCIAS[prefijo];
    const maximo = Math.max(...Object.values(p.porZonaServicio));
    const nivel = provinciasConAveria.has(prefijo) ? "masiva"
      : maximo >= Math.ceil(umbral / 3) ? "carga" : "normal";

    const circulo = L.circleMarker([lat, lon], {
      radius: Math.min(8 + Math.sqrt(p.total) * 4, 40),
      color: COLORES[nivel],
      fillColor: COLORES[nivel],
      fillOpacity: nivel === "normal" ? 0.35 : 0.6,
      weight: nivel === "masiva" ? 3 : 2,
    });

    // Contenido del tooltip construido con nodos (nunca como HTML)
    const info = document.createElement("div");
    info.append(crear("strong", "", nombre));
    info.append(`${p.total} ${p.total === 1 ? "incidencia sin resolver" : "incidencias sin resolver"}`);
    if (nivel === "masiva") info.append(crear("div", "", "Posible avería masiva"));
    Object.entries(p.codigos).sort((a, b) => b[1] - a[1]).slice(0, 5)
      .forEach(([cp, n]) => info.append(crear("div", "", `${cp}: ${n}`)));
    circulo.bindTooltip(info, { direction: "top" });

    capaCirculos.addLayer(circulo);
  }
}

// --- Mapa de zonas (solo incidencias abiertas) ---
function pintarMapa(incidencias, { umbral, ventana_minutos, masivas }) {
  const limite = Date.now() - ventana_minutos * 60 * 1000;
  const zonas = new Map(); // codigo_postal -> { total, porServicio: {tipo: n} }

  for (const i of incidencias) {
    if (new Date(i.creada_en).getTime() < limite) continue;
    const zona = zonas.get(i.codigo_postal) || { total: 0, porServicio: {} };
    zona.total += 1;
    zona.porServicio[i.tipo] = (zona.porServicio[i.tipo] || 0) + 1;
    zonas.set(i.codigo_postal, zona);
  }

  const ordenadas = [...zonas.entries()].sort((a, b) => b[1].total - a[1].total).slice(0, 12);
  const mapa = $("mapa");
  mapa.replaceChildren();
  $("mapa-vacio").hidden = ordenadas.length > 0;
  $("zonas-ayuda").textContent =
    `Incidencias sin resolver de los últimos ${ventana_minutos} minutos. ` +
    `Una zona se marca en rojo al llegar a ${umbral} del mismo servicio.`;

  for (const [cp, zona] of ordenadas) {
    const maximo = Math.max(...Object.values(zona.porServicio));
    let clase = "zona";
    if (maximo >= umbral) clase += " zona--masiva";
    else if (maximo >= Math.ceil(umbral / 3)) clase += " zona--carga";

    const losa = crear("li", clase);
    losa.append(crear("span", "zona__cp", cp));
    losa.append(crear("span", "zona__total", `${zona.total} ${zona.total === 1 ? "incidencia" : "incidencias"}`));
    const servicios = crear("ul", "zona__servicios");
    Object.entries(zona.porServicio)
      .sort((a, b) => b[1] - a[1])
      .forEach(([tipo, n]) => servicios.append(crear("li", "", `${NOMBRES_SERVICIO[tipo]}: ${n}`)));
    losa.append(servicios);

    // Una zona con averia masiva se puede resolver de una vez
    for (const m of masivas.filter((m) => m.codigo_postal === cp)) {
      const boton = crear("button", "zona__cerrar",
        `Resolver avería de ${NOMBRES_SERVICIO[m.tipo].toLowerCase()}`);
      boton.type = "button";
      boton.addEventListener("click", () => cerrarEnBloque(m.codigo_postal, m.tipo, boton));
      losa.append(boton);
    }
    mapa.append(losa);
  }
}

async function cerrarEnBloque(cp, tipo, boton) {
  const servicio = NOMBRES_SERVICIO[tipo].toLowerCase();
  const comentario = await pedirComentario({
    titulo: `Resolver la avería de ${servicio} en el ${cp}`,
    detalle: `Se cerrarán todas las incidencias abiertas de ${servicio} en el ${cp}, con este comentario.`,
    textoBoton: "Cerrar todas",
  });
  if (comentario === null) return;
  boton.disabled = true;
  try {
    const r = await pedir("/incidencias/cerrar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ codigo_postal: cp, tipo, comentario }),
    });
    mostrarAviso("ok", `Avería del ${cp} resuelta: ${r.cerradas} incidencias de ${servicio} cerradas.`);
  } catch {
    mostrarAviso("error", `No se pudieron cerrar las incidencias del ${cp}. Inténtalo de nuevo.`);
  }
  actualizar();
}

// --- Busqueda: filtros, recuento y tabla ---
function filtrosActuales() {
  const datos = new FormData($("filtros"));
  const parametros = new URLSearchParams();
  for (const [clave, valor] of datos) {
    if (!valor) continue;
    if (clave === "codigo_postal" && !/^\d{5}$/.test(valor)) continue; // se espera a tener los 5 digitos
    if (clave === "estado" && valor === "pendientes") {          // sin resolver = abiertas + reabiertas
      parametros.append("estado", "abierta");
      parametros.append("estado", "reabierta");
      continue;
    }
    parametros.set(clave, valor);
  }
  return parametros;
}

function pintarRecuento(total, mostradas) {
  const recuento = $("recuento");
  recuento.replaceChildren();
  if (total === 0) {
    recuento.textContent = "No hay incidencias con estos filtros.";
    return;
  }
  recuento.append(`Hay ${total} ${total === 1 ? "incidencia que coincide" : "incidencias que coinciden"}`);
  if (total > mostradas) recuento.append(crear("span", "", ` (se muestran las ${mostradas} más recientes)`));
}

function pintarTabla(incidencias) {
  const cuerpo = $("tabla-cuerpo");
  cuerpo.replaceChildren();

  // Si hay incidencias antiguas sin clasificar, se ofrece mandarlas a la IA
  const sinClasificar = incidencias.filter(
    (i) => !i.categoria && Date.now() - new Date(i.creada_en).getTime() >= 30000
  ).length;
  $("clasificar-pendientes").hidden = sinClasificar === 0;

  for (const i of incidencias) {
    const tr = document.createElement("tr");
    if (i.estado === "cerrada") tr.className = "fila-cerrada";
    tr.append(crear("td", "hora", fechaHora(i.creada_en)));
    tr.append(crear("td", "cp", i.codigo_postal));
    tr.append(crear("td", "", NOMBRES_SERVICIO[i.tipo]));
    tr.append(crear("td", "descripcion", i.descripcion));

    const pendiente = Date.now() - new Date(i.creada_en).getTime() < 30000;
    const textoPendiente = pendiente ? "Clasificando…" : "Sin clasificar";
    tr.append(i.categoria
      ? crear("td", "", NOMBRES_CATEGORIA[i.categoria] || i.categoria)
      : crear("td", "pendiente", textoPendiente));

    const celdaPrioridad = document.createElement("td");
    celdaPrioridad.append(i.prioridad
      ? crear("span", `prioridad prioridad--${i.prioridad}`, i.prioridad[0].toUpperCase() + i.prioridad.slice(1))
      : crear("span", "pendiente", textoPendiente));
    tr.append(celdaPrioridad);

    const cerrada = i.estado === "cerrada";
    const textoEstado = { abierta: "Abierta", reabierta: "Reabierta", cerrada: `Cerrada ${fechaHora(i.cerrada_en)}` };
    const celdaEstado = crear("td", `estado-inc estado-inc--${i.estado}`, textoEstado[i.estado]);
    if (i.ultimo_comentario) celdaEstado.append(crear("span", "comentario", i.ultimo_comentario));
    tr.append(celdaEstado);

    const celdaAccion = document.createElement("td");
    const boton = crear("button", "accion", cerrada ? "Reabrir" : "Cerrar");
    boton.type = "button";
    boton.setAttribute("aria-label", `${cerrada ? "Reabrir" : "Cerrar"} la incidencia ${i.id} del ${i.codigo_postal}`);
    boton.addEventListener("click", () => cambiarEstado(i, cerrada ? "reabierta" : "cerrada", boton));
    celdaAccion.append(boton);
    tr.append(celdaAccion);

    cuerpo.append(tr);
  }
}

async function clasificarPendientes() {
  const boton = $("clasificar-pendientes");
  boton.disabled = true;
  try {
    const r = await pedir("/incidencias/clasificar-pendientes", { method: "POST" });
    mostrarAviso("ok", r.en_cola === 0
      ? "No quedan incidencias sin clasificar."
      : `Clasificando ${r.en_cola} incidencias con la IA. Irán apareciendo en los próximos segundos.`);
  } catch (error) {
    mostrarAviso("error", error.datos?.detail || "No se pudieron mandar las incidencias a la IA.");
  }
  boton.disabled = false;
  actualizar();
}

$("clasificar-pendientes").addEventListener("click", clasificarPendientes);

async function cambiarEstado(incidencia, estado, boton) {
  const cerrar = estado === "cerrada";
  const comentario = await pedirComentario({
    titulo: `${cerrar ? "Cerrar" : "Reabrir"} la incidencia ${incidencia.id}`,
    detalle: `${NOMBRES_SERVICIO[incidencia.tipo]} en el ${incidencia.codigo_postal}: «${incidencia.descripcion}»`,
    textoBoton: cerrar ? "Cerrar incidencia" : "Reabrir incidencia",
  });
  if (comentario === null) return;
  boton.disabled = true;
  try {
    await pedir(`/incidencias/${incidencia.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ estado, comentario }),
    });
    mostrarAviso("ok", `Incidencia ${incidencia.id} ${cerrar ? "cerrada" : "reabierta"}.`);
  } catch {
    mostrarAviso("error", `No se pudo cambiar el estado de la incidencia ${incidencia.id}.`);
  }
  actualizar();
}

function mostrarAviso(tipo, texto) {
  const aviso = $("recuento-aviso") || (() => {
    const p = crear("p", "", "");
    p.id = "recuento-aviso";
    p.setAttribute("role", "status");
    $("recuento").after(p);
    return p;
  })();
  aviso.className = `aviso-form aviso-form--${tipo}`;
  aviso.textContent = texto;
}

// --- Ciclo de actualizacion ---
async function actualizar() {
  try {
    const [estado, abiertas, busqueda] = await Promise.all([
      pedir("/masivas"),
      pedir("/incidencias?estado=abierta&estado=reabierta&limite=500"),
      pedir(`/incidencias?${filtrosActuales()}&limite=50`),
    ]);
    pintarEstado(estado);
    pintarMapa(abiertas, estado);
    pintarMapaEspana(abiertas, estado);
    pintarRecuento(busqueda.total, busqueda.length);
    pintarTabla(busqueda);
    $("actualizado").textContent = `Actualizado a las ${hora(new Date().toISOString())}`;
  } catch {
    $("actualizado").textContent = "Sin conexión con la API. Se reintentará en 5 segundos.";
  }
}

// Los filtros se aplican al momento (el codigo postal, al tener 5 digitos)
$("filtros").addEventListener("input", actualizar);
$("filtros").addEventListener("reset", () => setTimeout(actualizar));
$("filtros").addEventListener("submit", (e) => { e.preventDefault(); actualizar(); });

// --- Formulario ---
$("form-incidencia").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const form = evento.target;
  const aviso = $("aviso-form");
  const boton = form.querySelector("button");
  const datos = Object.fromEntries(new FormData(form));

  if (!/^\d{5}$/.test(datos.codigo_postal)) {
    aviso.className = "aviso-form aviso-form--error";
    aviso.textContent = "El código postal debe tener 5 dígitos, por ejemplo 28005.";
    $("codigo_postal").focus();
    return;
  }
  if (datos.descripcion.trim().length < 3) {
    aviso.className = "aviso-form aviso-form--error";
    aviso.textContent = "Describe el problema del cliente (al menos 3 caracteres).";
    $("descripcion").focus();
    return;
  }

  boton.disabled = true;
  try {
    const creada = await pedir("/incidencias", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(datos),
    });
    aviso.className = "aviso-form aviso-form--ok";
    aviso.textContent = `Incidencia ${creada.id} abierta en el ${creada.codigo_postal}. La IA la clasificará en unos segundos.`;
    form.reset();
    actualizar();
  } catch {
    aviso.className = "aviso-form aviso-form--error";
    aviso.textContent = "No se pudo abrir la incidencia. Revisa los datos e inténtalo de nuevo.";
  } finally {
    boton.disabled = false;
  }
});

// Actualiza cada 5 segundos, solo mientras la pestana esta visible
iniciarMapaEspana();
actualizar();
setInterval(() => { if (!document.hidden) actualizar(); }, INTERVALO_MS);
