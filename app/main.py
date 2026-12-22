"""Application de devis d'assurance : connexion, puis calcul d'un devis."""

import os
import secrets
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware


def lire_secret(nom: str) -> str:
    """Lit un secret dans l'environnement. Sans lui, l'application refuse de démarrer."""
    valeur = os.environ.get(nom, "")
    if len(valeur) < 16:
        raise RuntimeError(f"{nom} est absent ou trop court (16 caractères minimum).")
    return valeur


UTILISATEUR = os.environ["APP_USER"]
MOT_DE_PASSE = lire_secret("APP_PASSWORD")
CLE_DE_SESSION = lire_secret("SESSION_KEY")

# Tarifs annuels fictifs, en euros.
TARIF_DE_BASE = 300
SUPPLEMENT_JEUNE_CONDUCTEUR = 200
SUPPLEMENT_PAR_SINISTRE = 100

DOSSIER_STATIQUE = Path(__file__).parent / "static"

app = FastAPI(title="Application de devis", version="0.2.0")

# Le cookie de session est signé avec SESSION_KEY : le modifier le rend invalide.
# En production, derrière HTTPS, il faudrait passer https_only à True.
app.add_middleware(
    SessionMiddleware,
    secret_key=CLE_DE_SESSION,
    max_age=3600,
    same_site="strict",
    https_only=False,
)
app.mount("/static", StaticFiles(directory=DOSSIER_STATIQUE), name="static")


class Identifiants(BaseModel):
    utilisateur: str = Field(max_length=100)
    mot_de_passe: str = Field(max_length=200)


class DemandeDevis(BaseModel):
    """Données du formulaire. FastAPI refuse (422) toute valeur hors limites."""

    age: int = Field(ge=18, le=100)
    sinistres: int = Field(default=0, ge=0, le=10)


class Devis(BaseModel):
    prime_annuelle: int
    devise: str = "EUR"


def utilisateur_connecte(request: Request) -> str:
    """Bloque la requête (401) si personne n'est connecté."""
    utilisateur = request.session.get("utilisateur")
    if utilisateur is None:
        raise HTTPException(status_code=401, detail="Connexion requise")
    return utilisateur


UtilisateurConnecte = Annotated[str, Depends(utilisateur_connecte)]


def calculer_prime(age: int, sinistres: int) -> int:
    """Calcule la prime annuelle à partir du tarif de base et des suppléments."""
    prime = TARIF_DE_BASE + sinistres * SUPPLEMENT_PAR_SINISTRE
    if age < 25:
        prime += SUPPLEMENT_JEUNE_CONDUCTEUR
    return prime


@app.get("/", include_in_schema=False)
def accueil() -> FileResponse:
    return FileResponse(DOSSIER_STATIQUE / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    """Indique que l'application répond."""
    return {"status": "ok"}


@app.post("/login")
def login(identifiants: Identifiants, request: Request) -> dict[str, str]:
    """Ouvre une session si les identifiants sont bons."""
    # compare_digest prend le même temps que le début du mot de passe soit bon ou non.
    nom_correct = secrets.compare_digest(identifiants.utilisateur.encode(), UTILISATEUR.encode())
    mot_de_passe_correct = secrets.compare_digest(
        identifiants.mot_de_passe.encode(), MOT_DE_PASSE.encode()
    )
    if not (nom_correct and mot_de_passe_correct):
        # Même message dans les deux cas, pour ne pas révéler lequel est faux.
        raise HTTPException(status_code=401, detail="Identifiants incorrects")
    request.session["utilisateur"] = UTILISATEUR
    return {"utilisateur": UTILISATEUR}


@app.post("/logout")
def logout(request: Request) -> dict[str, str]:
    """Efface le cookie de session."""
    request.session.clear()
    return {"status": "ok"}


@app.get("/session")
def session(utilisateur: UtilisateurConnecte) -> dict[str, str]:
    """Permet à la page de savoir si quelqu'un est déjà connecté."""
    return {"utilisateur": utilisateur}


@app.post("/devis")
def creer_devis(demande: DemandeDevis, utilisateur: UtilisateurConnecte) -> Devis:
    """Retourne un devis. Aucune donnée n'est enregistrée."""
    return Devis(prime_annuelle=calculer_prime(demande.age, demande.sinistres))
