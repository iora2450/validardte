const form = document.getElementById("uploadForm");
const fileInput = document.getElementById("zipFile");
const btnSubmit = document.getElementById("btnSubmit");
const statusBox = document.getElementById("status");

const summaryCard = document.getElementById("summaryCard");
const tableCard = document.getElementById("tableCard");

const totalEl = document.getElementById("total");
const correctosEl = document.getElementById("correctos");
const fallidosEl = document.getElementById("fallidos");
const erroresEl = document.getElementById("errores");

const downloadLink = document.getElementById("downloadLink");
const resultsBody = document.getElementById("resultsBody");

fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  if (file) {
    statusBox.classList.remove("hidden");
    statusBox.textContent = `Archivo seleccionado: ${file.name}`;
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const file = fileInput.files[0];

  if (!file) {
    alert("Selecciona un archivo ZIP.");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  btnSubmit.disabled = true;
  btnSubmit.textContent = "Validando...";
  statusBox.classList.remove("hidden");
  statusBox.textContent = "Procesando ZIP. Esto puede tardar según la cantidad de JSON.";

  summaryCard.classList.add("hidden");
  tableCard.classList.add("hidden");
  downloadLink.classList.add("hidden");
  resultsBody.innerHTML = "";

  try {
    const response = await fetch("/validar", {
      method: "POST",
      body: formData,
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Error al validar el ZIP.");
    }

    statusBox.textContent = "Validación finalizada.";

    totalEl.textContent = data.total;
    correctosEl.textContent = data.correctos;
    fallidosEl.textContent = data.fallidos;
    erroresEl.textContent = data.errores;

    downloadLink.href = data.download_url;
    downloadLink.classList.remove("hidden");

    summaryCard.classList.remove("hidden");
    tableCard.classList.remove("hidden");

    data.resultados.forEach((r) => {
      const tr = document.createElement("tr");

      const badgeClass =
        r.resultado === "CORRECTO" ? "ok" :
        r.resultado === "FALLIDO" ? "bad" : "warn";

      tr.innerHTML = `
        <td>${escapeHtml(r.archivo)}</td>
        <td><span class="badge ${badgeClass}">${escapeHtml(r.resultado)}</span></td>
        <td>${escapeHtml(r.estado_detectado || "")}</td>
        <td>${escapeHtml(r.codigo_ok || "")}</td>
        <td>${escapeHtml(r.sello_ok || "")}</td>
        <td>${escapeHtml(r.numero_ok || "")}</td>
        <td>${escapeHtml(r.detalle || "")}</td>
      `;

      resultsBody.appendChild(tr);
    });

  } catch (error) {
    statusBox.textContent = `Error: ${error.message}`;
  } finally {
    btnSubmit.disabled = false;
    btnSubmit.textContent = "Validar ZIP";
  }
});

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
