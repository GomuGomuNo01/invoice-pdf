"""
api.py - Routes web servies par Streamlit (st.App) : interface, API de génération, en-têtes.

Contrat identique à l'ancien backend :
    POST /api/v1/invoices/pdf   200 PDF | 400 | 413 | 429 | 503 (problem+json)
    GET  /api/v1/issuer, /api/v1/site, /api/v1/version
"""

import json
import logging
import os
import time
import uuid
from typing import Optional

from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from facture import calcul, formats, rendu, validation
from facture.limites import OCTETS_MAX_REQUETE, LimiteDebit, LimiteRendus, ServeurOccupe, adresse_client

LOG = logging.getLogger("invoice-pdf")
DOSSIER_STATIQUE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def _charger_dotenv() -> None:
    """Développement local : lit .env à la racine sans écraser l'environnement (inutile sur Streamlit Cloud)."""
    chemin = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.isfile(chemin):
        return
    with open(chemin, encoding="utf-8") as fichier:
        for ligne in fichier:
            ligne = ligne.strip()
            if not ligne or ligne.startswith("#") or "=" not in ligne:
                continue
            nom, _, valeur = ligne.partition("=")
            os.environ.setdefault(nom.strip(), valeur.strip().strip('"').strip("'"))


_charger_dotenv()


def _env(nom: str) -> Optional[str]:
    valeur = os.environ.get(nom, "").strip()
    return valeur or None


def _entier_env(nom: str, defaut: int) -> int:
    try:
        return int(os.environ.get(nom, "") or defaut)
    except ValueError:
        return defaut


LIMITE_DEBIT = LimiteDebit(_entier_env("INVOICE_RATE_LIMIT_PER_MINUTE", 30))
LIMITE_RENDUS = LimiteRendus(_entier_env("INVOICE_API_MAX_CONCURRENT_RENDERS", 2))
ENTETE_IP = _env("INVOICE_API_CLIENT_IP_HEADER")


def emetteur_par_defaut() -> calcul.Emetteur:
    code_ville = " ".join(p for p in (_env("INVOICE_ISSUER_POSTAL_CODE"), _env("INVOICE_ISSUER_CITY")) if p) or None
    adresse = [_env("INVOICE_ISSUER_ADDRESS_LINE1"), _env("INVOICE_ISSUER_ADDRESS_LINE2"), code_ville]
    return calcul.Emetteur(
        nom=_env("INVOICE_ISSUER_NAME"), adresse=tuple(a for a in adresse if a), siret=_env("INVOICE_ISSUER_SIRET"),
        email=_env("INVOICE_ISSUER_EMAIL"), telephone=_env("INVOICE_ISSUER_PHONE"), iban=_env("INVOICE_ISSUER_IBAN"))


def probleme(statut: int, titre: str, detail: str, extra: Optional[dict] = None, entetes: Optional[dict] = None) -> Response:
    corps = {"type": "about:blank", "title": titre, "status": statut, "detail": detail}
    if extra:
        corps.update(extra)
    return JSONResponse(corps, status_code=statut, media_type="application/problem+json", headers=entetes)


def _json(donnees: dict, cache: str = "no-cache") -> Response:
    return JSONResponse(donnees, headers={"Cache-Control": cache})


async def generer_pdf(request: Request) -> Response:
    debut = time.monotonic()
    adresse = adresse_client(request.headers, ENTETE_IP, request.client.host if request.client else "")
    autorise, reste = LIMITE_DEBIT.autoriser(adresse)
    if not autorise:
        return probleme(429, "Trop de requêtes", "Trop de générations en peu de temps. Réessayer dans une minute.",
                        entetes={"Retry-After": str(reste)})

    trop_gros = probleme(413, "Requête trop volumineuse", "La requête dépasse la taille maximale autorisée.")
    annonce = request.headers.get("content-length")
    if annonce and annonce.isdigit() and int(annonce) > OCTETS_MAX_REQUETE:
        return trop_gros
    corps_brut = b""
    async for morceau in request.stream():
        corps_brut += morceau
        if len(corps_brut) > OCTETS_MAX_REQUETE:
            return trop_gros

    try:
        requete, erreurs = validation.valider(json.loads(corps_brut.decode("utf-8")))
    except (ValueError, UnicodeDecodeError, validation.RequeteIllisible):
        return probleme(400, "Requête illisible",
                        "Le contenu de la requête est illisible ou contient des champs inconnus.")
    if erreurs:
        return probleme(400, "Requête invalide", "La facture contient des erreurs.", {"errors": erreurs})

    facture = calcul.calculer(requete)
    emetteur = calcul.emetteur_depuis_requete(requete.get("issuer")) or emetteur_par_defaut()
    try:
        pdf = await run_in_threadpool(LIMITE_RENDUS.executer, lambda: rendu.generer_pdf(facture, emetteur))
    except ServeurOccupe:
        return probleme(503, "Service occupé", "Le service est très sollicité. Réessayer dans quelques secondes.",
                        entetes={"Retry-After": "5"})
    except Exception:  # noqa: BLE001 - aucun détail interne vers le client
        LOG.exception("unexpected_error")
        return probleme(500, "Erreur interne", "Une erreur interne est survenue. Réessayer plus tard.")

    # Journal technique uniquement : aucune donnée de la facture (données personnelles).
    LOG.info("pdf_generated id=%s lines=%d bytes=%d durationMs=%d", uuid.uuid4(), len(facture.lignes), len(pdf),
             int((time.monotonic() - debut) * 1000))
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{formats.nom_fichier(facture.numero)}"',
        "Cache-Control": "no-store"})


async def emetteur(_: Request) -> Response:
    e = emetteur_par_defaut()
    return _json({"name": e.nom, "addressLines": list(e.adresse), "siret": e.siret, "email": e.email,
                  "phone": e.telephone, "iban": e.iban})


async def site(_: Request) -> Response:
    return _json({
        "editorName": _env("INVOICE_SITE_EDITOR_NAME"), "editorAddress": _env("INVOICE_SITE_EDITOR_ADDRESS"),
        "editorEmail": _env("INVOICE_SITE_EDITOR_EMAIL"),
        "publicationDirector": _env("INVOICE_SITE_PUBLICATION_DIRECTOR"),
        "hostName": _env("INVOICE_SITE_HOST_NAME"), "hostAddress": _env("INVOICE_SITE_HOST_ADDRESS"),
        "hostContact": _env("INVOICE_SITE_HOST_CONTACT")})


async def version(_: Request) -> Response:
    return _json({"version": _env("INVOICE_VERSION") or "2.0.0", "commit": _env("GIT_COMMIT") or "inconnu"},
                 cache="no-store")


def _fichier(chemin: str) -> Response:
    """Fichier de l'interface compilée ; jamais mis en cache durablement (versions toujours à jour)."""
    complet = os.path.join(DOSSIER_STATIQUE, chemin)
    if not os.path.isfile(complet):
        return probleme(404, "Introuvable", "Ressource introuvable.")
    # Réponse construite à la main : pas de Last-Modified ni d'ETag (dates des fichiers déployés non fiables).
    with open(complet, "rb") as fichier:
        contenu = fichier.read()
    type_media = "text/html; charset=utf-8" if chemin.endswith(".html") else "text/javascript; charset=utf-8"
    return Response(contenu, media_type=type_media, headers={"Cache-Control": "no-cache"})


async def accueil(_: Request) -> Response:
    return _fichier("index.html")


async def theme_init(_: Request) -> Response:
    return _fichier("theme-init.js")


async def api_inconnue(_: Request) -> Response:
    return probleme(404, "Introuvable", "Ressource introuvable.")


class FichiersImmuables(StaticFiles):
    """/assets : noms hachés par Vite, donc cache long sans risque."""

    def file_response(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        reponse = super().file_response(*args, **kwargs)
        reponse.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        for entete in ("last-modified", "etag"):
            if entete in reponse.headers:
                del reponse.headers[entete]
        return reponse


class EntetesSecurite:
    """En-têtes de sécurité ; l'interface est affichée dans un cadre de même origine (Streamlit)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def envoyer(message) -> None:  # type: ignore[no-untyped-def]
            if message["type"] == "http.response.start":
                entetes = list(message.get("headers", []))
                presents = {cle.lower() for cle, _ in entetes}
                for cle, valeur in ((b"x-content-type-options", b"nosniff"),
                                    (b"referrer-policy", b"strict-origin-when-cross-origin")):
                    if cle not in presents:
                        entetes.append((cle, valeur))
                message["headers"] = entetes
            await send(message)

        await self.app(scope, receive, envoyer)


async def _debug(request: Request) -> Response:  # TEMPORAIRE
    return JSONResponse({"client": request.client.host if request.client else None, "headers": {k: v for k, v in request.headers.items() if k.lower() not in ("cookie", "authorization")}})


def creer_routes() -> list:
    return [
        Route("/api/v1/_debug", _debug, methods=["GET"]),
        Route("/", accueil, methods=["GET"]),
        Route("/index.html", accueil, methods=["GET"]),
        Route("/theme-init.js", theme_init, methods=["GET"]),
        Route("/api/v1/invoices/pdf", generer_pdf, methods=["POST"]),
        Route("/api/v1/issuer", emetteur, methods=["GET"]),
        Route("/api/v1/site", site, methods=["GET"]),
        Route("/api/v1/version", version, methods=["GET"]),
        Mount("/assets", FichiersImmuables(directory=os.path.join(DOSSIER_STATIQUE, "assets"), check_dir=False),
              name="assets"),
        Route("/api/{chemin:path}", api_inconnue, methods=["GET", "POST", "PUT", "DELETE", "PATCH"]),
    ]


def creer_middlewares() -> list:
    return [Middleware(EntetesSecurite)]
