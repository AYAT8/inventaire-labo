// Recherche instantanée : la requête est toujours exécutée par le serveur dans
// Azure SQL, puis seule la zone #results est remplacée. Sans JavaScript, le
// formulaire reste utilisable avec la touche Entrée ou le bouton « Rechercher ».
const SEARCH_DELAY_MS = 350;
const filters = document.getElementById("filters");

if (filters) {
  let timer;
  let request;

  const updateResults = async () => {
    clearTimeout(timer);
    request?.abort(); // une réponse ancienne ne doit pas remplacer la plus récente
    request = new AbortController();
    const { signal } = request;

    const params = new URLSearchParams(new FormData(filters));
    for (const [name, value] of [...params]) {
      if (!value.trim()) params.delete(name);
    }
    const query = params.toString();
    const url = filters.action + (query ? `?${query}` : "");
    const results = document.getElementById("results");
    results.setAttribute("aria-busy", "true");

    try {
      const response = await fetch(url, { signal });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      results.replaceWith(page.getElementById("results"));
      history.replaceState(null, "", url);
    } catch {
      // En cas d'échec, on charge la page complète, qui affiche l'erreur.
      if (!signal.aborted) window.location.assign(url);
    }
  };

  filters.addEventListener("input", (event) => {
    clearTimeout(timer);
    timer = setTimeout(updateResults, event.target.name === "etat" ? 0 : SEARCH_DELAY_MS);
  });
  filters.addEventListener("submit", (event) => {
    event.preventDefault();
    updateResults();
  });
}

// Pendant l'enregistrement, le bouton est désactivé pour éviter un double envoi.
for (const form of document.querySelectorAll("[data-loading-form]")) {
  const button = form.querySelector("button[type=submit]");
  const label = button.textContent;
  form.addEventListener("submit", () => {
    button.disabled = true;
    button.textContent = form.dataset.loadingForm || "Enregistrement…";
  });
  // Réactive le bouton si l'on revient sur la page avec « Précédent ».
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.textContent = label;
  });
}
