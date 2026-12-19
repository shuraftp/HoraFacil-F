// Lógica del formulario de agendamiento: filtra barberos por servicio y carga horas disponibles.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("form-agendar");
  if (!form) return;

  const urlApi = form.dataset.urlDisponibilidad;
  const radiosServicio = form.querySelectorAll("input[name=servicio]");
  const radiosBarbero = form.querySelectorAll("input[name=barbero]");
  const inputFecha = form.querySelector("input[name=fecha]");
  const inputHora = form.querySelector("input[name=hora]");
  const contenedor = document.getElementById("horas-disponibles");
  const btnConfirmar = document.getElementById("btn-confirmar");
  const checkCondiciones = document.getElementById("id_acepta_condiciones");
  const deuda = Number(form.dataset.deuda) || 0;
  const proxima = form.dataset.proxima; // "YYYY-MM-DDTHH:MM" de la cita que hoy lleva el recargo
  const filaRecargo = [document.getElementById("res-recargo-titulo"), document.getElementById("res-recargo")];

  // El recargo se cobra en la cita más temprana del calendario: aplica a esta reserva
  // si no hay otra cita activa o si esta queda antes que la que hoy lo lleva.
  function recargoDeEstaReserva() {
    if (!deuda) return 0;
    if (!proxima) return deuda;
    if (!inputFecha.value || !inputHora.value) return 0;
    return `${inputFecha.value}T${inputHora.value}` < proxima ? deuda : 0;
  }
  // Mismo formato que usa el proyecto en el servidor (intcomma): $15 000
  const pesos = (n) => `$${n.toLocaleString("es-CL").replace(/\./g, "\u00a0")}`;
  const resumen = {
    servicio: document.getElementById("res-servicio"),
    barbero: document.getElementById("res-barbero"),
    fecha: document.getElementById("res-fecha"),
    hora: document.getElementById("res-hora"),
    precio: document.getElementById("res-precio"),
  };

  const valor = (radios) => [...radios].find((r) => r.checked);

  function filtrarBarberos() {
    const servicio = valor(radiosServicio);
    radiosBarbero.forEach((r) => {
      const ids = (r.dataset.servicios || "").split(",");
      const disponible = !servicio || ids.includes(servicio.value);
      r.disabled = !disponible;
      r.closest(".hf-opcion").classList.toggle("d-none", !disponible);
      if (!disponible && r.checked) r.checked = false;
    });
    const hayBarberos = [...radiosBarbero].some((r) => !r.disabled);
    document.getElementById("sin-barberos").classList.toggle("d-none", hayBarberos);
  }

  function formatearFecha(iso) {
    if (!iso) return "—";
    const [a, m, d] = iso.split("-").map(Number);
    return new Date(a, m - 1, d).toLocaleDateString("es-CL", {
      weekday: "long", day: "numeric", month: "long",
    });
  }

  function actualizarResumen() {
    const s = valor(radiosServicio);
    const b = valor(radiosBarbero);
    resumen.servicio.textContent = s ? s.dataset.nombre : "—";
    const recargo = recargoDeEstaReserva();
    filaRecargo.forEach((el) => { el.hidden = !recargo; });
    filaRecargo[1].textContent = pesos(recargo);
    resumen.precio.textContent = s ? pesos(Number(s.dataset.precio) + recargo) : "—";
    resumen.barbero.textContent = b ? b.dataset.nombre : "—";
    resumen.fecha.textContent = formatearFecha(inputFecha.value);
    resumen.hora.textContent = inputHora.value || "—";
    btnConfirmar.disabled = !(s && b && inputFecha.value && inputHora.value && checkCondiciones.checked);
  }

  function mensaje(html) {
    contenedor.innerHTML = html;
  }

  async function cargarHoras() {
    inputHora.value = "";
    actualizarResumen();
    const s = valor(radiosServicio);
    const b = valor(radiosBarbero);
    if (!s || !b || !inputFecha.value) {
      mensaje('<p class="text-muted mb-0"><i class="bi bi-info-circle"></i> Elige servicio, barbero y fecha para ver las horas disponibles.</p>');
      return;
    }
    mensaje('<div class="text-center py-3"><div class="spinner-border text-warning" role="status"></div></div>');
    const params = new URLSearchParams({ servicio: s.value, barbero: b.value, fecha: inputFecha.value });
    try {
      const resp = await fetch(`${urlApi}?${params}`, { headers: { Accept: "application/json" } });
      const data = await resp.json();
      if (!data.horas.length) {
        mensaje(`<div class="alert alert-warning mb-0"><i class="bi bi-calendar-x"></i> ${data.mensaje || "No hay horas disponibles."}</div>`);
        return;
      }
      contenedor.innerHTML = "";
      const grilla = document.createElement("div");
      grilla.className = "hf-slots";
      data.horas.forEach((h) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-outline-dark slot-btn";
        btn.textContent = h;
        btn.addEventListener("click", () => {
          grilla.querySelectorAll(".slot-btn").forEach((x) => x.classList.remove("active"));
          btn.classList.add("active");
          inputHora.value = h;
          actualizarResumen();
        });
        grilla.appendChild(btn);
      });
      contenedor.appendChild(grilla);
    } catch (e) {
      mensaje('<div class="alert alert-danger mb-0">No se pudieron cargar las horas. Intenta nuevamente.</div>');
    }
  }

  radiosServicio.forEach((r) => r.addEventListener("change", () => { filtrarBarberos(); cargarHoras(); }));
  radiosBarbero.forEach((r) => r.addEventListener("change", cargarHoras));
  inputFecha.addEventListener("change", cargarHoras);
  checkCondiciones.addEventListener("change", actualizarResumen);

  filtrarBarberos();
  cargarHoras();
});
