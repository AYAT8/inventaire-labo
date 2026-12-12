// Change l'état sans recharger la page : le formulaire est envoyé en arrière-plan,
// puis seul le contenu de <main> est remplacé. Sans JavaScript, le formulaire
// fonctionne normalement (POST puis redirection).
document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (!form.matches(".status-form")) return;
  event.preventDefault();

  const button = form.querySelector("button");
  const body = new FormData(form);
  button.disabled = true;

  try {
    const response = await fetch(form.action, { method: "POST", body });
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    document.querySelector("main").replaceWith(page.querySelector("main"));
    window.scrollTo({ top: 0 });
  } catch {
    // Réseau coupé ou réponse inattendue : on revient à l'envoi classique.
    form.submit();
  }
});
