/* HoraFácil · Calificación de barberos (0.5 a 5 estrellas)
 * - Pasar el mouse sobre las estrellas muestra la vista previa (medias estrellas).
 * - Al hacer clic se guarda al instante (fetch) sin recargar la página.
 * - Volver a hacer clic en otra estrella cambia la calificación; "Quitar" la elimina.
 */
document.querySelectorAll(".hf-rating").forEach((form) => {
  const estrellas = form.querySelector(".hf-stars");
  const relleno = estrellas.querySelector(".hf-stars-fill");
  const btnQuitar = form.querySelector(".hf-rating-clear");
  const mensaje = form.querySelector(".hf-rating-msg");
  const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const promedio = document.getElementById(form.dataset.promedio);
  let actual = Number(estrellas.dataset.valor) || 0; // 0..10 (medias estrellas)

  const pintar = (valor) => { relleno.style.width = `${valor * 10}%`; };

  // Vista previa al pasar el mouse
  form.querySelectorAll(".hf-star-hit").forEach((label) => {
    const valor = Number(document.getElementById(label.htmlFor).value);
    label.addEventListener("mouseenter", () => pintar(valor));
  });
  estrellas.addEventListener("mouseleave", () => pintar(actual));

  async function guardar(valor) {
    const datos = new FormData();
    datos.append("csrfmiddlewaretoken", csrf);
    datos.append("puntaje", valor);
    mensaje.textContent = "Guardando…";
    mensaje.className = "hf-rating-msg small text-muted";
    try {
      const resp = await fetch(form.action, {
        method: "POST",
        body: datos,
        headers: { Accept: "application/json" },
      });
      if (!resp.ok) throw new Error();
      const r = await resp.json();

      actual = r.puntaje;
      pintar(actual);
      btnQuitar.hidden = actual === 0;
      if (actual === 0) form.querySelectorAll("input[name=puntaje]").forEach((i) => { i.checked = false; });
      mensaje.textContent = actual ? "¡Guardado!" : "Calificación quitada";
      mensaje.className = "hf-rating-msg small text-success";
      actualizarPromedio(r.promedio, r.total);
    } catch {
      pintar(actual);
      mensaje.textContent = "No se pudo guardar. Intenta de nuevo.";
      mensaje.className = "hf-rating-msg small text-danger";
    }
  }

  function actualizarPromedio(valor, total) {
    if (!promedio) return;
    promedio.querySelector(".hf-stars-fill").style.width = `${(valor || 0) * 20}%`;
    const texto = promedio.querySelector(".hf-promedio-texto");
    if (!total) {
      texto.textContent = "Sin calificaciones aún";
      return;
    }
    const numero = valor.toLocaleString("es-CL", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    texto.innerHTML = `<strong class="text-body">${numero}</strong> · ${total} calificaci${total === 1 ? "ón" : "ones"}`;
  }

  // Clic (o flechas del teclado) sobre una estrella => guardar
  form.addEventListener("change", (e) => {
    if (e.target.name === "puntaje") guardar(Number(e.target.value));
  });
  btnQuitar.addEventListener("click", (e) => {
    e.preventDefault();
    guardar(0);
  });
  form.addEventListener("submit", (e) => e.preventDefault());
});
