const form = document.querySelector("#report-form");
const input = document.querySelector("#report-input");
const submit = document.querySelector("#report-submit");
const intro = document.querySelector("#report-intro");
const result = document.querySelector("#report-result");
const question = document.querySelector("#report-question");
const status = document.querySelector("#report-status");
const loader = document.querySelector("#report-loader");
const download = document.querySelector("#report-download");
const suggestions = document.querySelector("#report-suggestions");

function showStatus(message, error = false) {
  status.textContent = message;
  status.toggleAttribute("data-error", error);
}

input.addEventListener("input", () => {
  submit.disabled = !input.value.trim();
});
submit.disabled = !input.value.trim();

for (const button of suggestions.querySelectorAll("button")) {
  button.disabled = false;
  button.addEventListener("click", () => {
    if (input.readOnly) return;
    input.value = button.textContent.trim();
    form.requestSubmit();
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const request = input.value.trim();
  if (!request || input.readOnly) return;

  input.readOnly = true;
  submit.disabled = true;
  suggestions.hidden = true;
  if (download.href) URL.revokeObjectURL(download.href);
  download.removeAttribute("href");
  download.hidden = true;
  question.textContent = request;
  intro.hidden = true;
  result.hidden = false;
  loader.hidden = false;
  showStatus("L’agent analyse les données et prépare le PDF…");

  try {
    if (location.protocol === "file:") {
      showStatus("Ouvre le Studio depuis son serveur local pour générer un rapport.", true);
      return;
    }
    const response = await fetch("./api/rapport", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: request }),
    });
    const type = response.headers.get("Content-Type") || "";
    if (!response.ok || !type.startsWith("application/pdf")) {
      const message = type.startsWith("application/json") ? (await response.json()).error : null;
      showStatus(message || "Le service de génération de rapports est indisponible.", true);
      return;
    }
    download.href = URL.createObjectURL(await response.blob());
    download.hidden = false;
    input.value = "";
    showStatus("Ton rapport est prêt.");
  } catch {
    showStatus("Impossible de joindre le service de génération. Réessaie.", true);
  } finally {
    loader.hidden = true;
    input.readOnly = false;
    submit.disabled = !input.value.trim();
    suggestions.hidden = false;
  }
});
