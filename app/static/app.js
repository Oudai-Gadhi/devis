const element = (id) => document.getElementById(id);

function afficher(connecte) {
  element("vue-connexion").hidden = connecte;
  element("vue-devis").hidden = !connecte;
  element("deconnexion").hidden = !connecte;
  element("resultat").hidden = true;
  element(connecte ? "age" : "utilisateur").focus();
}

function envoyer(chemin, donnees) {
  return fetch(chemin, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(donnees),
  });
}

element("formulaire-connexion").addEventListener("submit", async (evenement) => {
  evenement.preventDefault();
  element("erreur-connexion").textContent = "";
  try {
    const reponse = await envoyer("/login", {
      utilisateur: element("utilisateur").value,
      mot_de_passe: element("mot-de-passe").value,
    });
    if (!reponse.ok) {
      element("erreur-connexion").textContent = "Utilisateur ou mot de passe incorrect.";
      return;
    }
    element("formulaire-connexion").reset();
    afficher(true);
  } catch {
    element("erreur-connexion").textContent = "Le serveur ne répond pas. Réessayez.";
  }
});

element("formulaire-devis").addEventListener("submit", async (evenement) => {
  evenement.preventDefault();
  element("erreur-devis").textContent = "";
  element("resultat").hidden = true;
  try {
    const reponse = await envoyer("/devis", {
      age: Number(element("age").value),
      sinistres: Number(element("sinistres").value),
    });
    if (reponse.status === 401) {
      afficher(false);
      element("erreur-connexion").textContent = "Votre session a expiré. Reconnectez-vous.";
      return;
    }
    if (!reponse.ok) {
      element("erreur-devis").textContent = "Vérifiez l'âge et le nombre de sinistres.";
      return;
    }
    const devis = await reponse.json();
    element("prime").textContent = `${devis.prime_annuelle} €`;
    element("resultat").hidden = false;
  } catch {
    element("erreur-devis").textContent = "Le serveur ne répond pas. Réessayez.";
  }
});

element("deconnexion").addEventListener("click", async () => {
  try {
    const reponse = await envoyer("/logout", {});
    if (!reponse.ok) throw new Error();
    element("formulaire-devis").reset();
    element("erreur-devis").textContent = "";
    afficher(false);
  } catch {
    element("erreur-devis").textContent = "La déconnexion a échoué. Réessayez.";
  }
});

// Au chargement, le serveur dit si une session est déjà ouverte.
fetch("/session")
  .then((reponse) => afficher(reponse.ok))
  .catch(() => afficher(false));
