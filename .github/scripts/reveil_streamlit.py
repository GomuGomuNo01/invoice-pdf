"""
reveil_streamlit.py - Visite l'application comme un vrai visiteur (lancé par GitHub Actions).

Streamlit Community Cloud met l'application en veille après une longue absence de visite ;
un simple ping HTTP ne compte pas. Ce script ouvre la page dans Chromium, clique sur le
bouton de réveil si l'application dort, puis attend l'affichage du formulaire.

    pip install playwright && playwright install chromium
    python .github/scripts/reveil_streamlit.py [URL]
"""

import os
import re
import sys
import time

from playwright.sync_api import TimeoutError as DelaiDepasse
from playwright.sync_api import sync_playwright

CAPTURE_ECHEC = "reveil-echec.png"

DELAI_PAGE = 120_000       # ms : chargement de la page hôte de Streamlit
DELAI_VEILLE = 15_000      # ms : apparition éventuelle du bouton de réveil
DELAI_DEMARRAGE = 300_000  # ms : redémarrage complet après une mise en veille
DELAI_PRESENCE = 20_000    # ms : on reste sur la page (compte comme une vraie visite)
TENTATIVES = 3             # une visite échouée est refaite avant de signaler une erreur
PAUSE_TENTATIVE = 60       # s entre deux tentatives


def visiter(url: str) -> None:
    with sync_playwright() as p:
        navigateur = p.chromium.launch()
        page = navigateur.new_page(locale="fr-FR", viewport={"width": 1280, "height": 900})
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=DELAI_PAGE)

            reveil = page.get_by_role("button", name=re.compile(r"get this app back up", re.I))
            try:
                reveil.wait_for(timeout=DELAI_VEILLE)
                reveil.click()
                print("Application en veille : réveil demandé.")
            except DelaiDepasse:
                print("Application déjà éveillée.")

            # L'application tourne dans une iframe servie sous /~/+/ ; selon l'adresse, la page peut
            # aussi être servie directement : on accepte les deux.
            cadre = page.frame_locator('iframe[src*="/~/+/"]')
            titre = cadre.get_by_role("heading", name="Nouvelle facture")
            try:
                titre.wait_for(timeout=DELAI_DEMARRAGE)
            except DelaiDepasse:
                page.get_by_role("heading", name="Nouvelle facture").wait_for(timeout=10_000)
            print("Interface affichée : l'application répond.")
            page.wait_for_timeout(DELAI_PRESENCE)
        except Exception:
            page.screenshot(path=CAPTURE_ECHEC, full_page=True)
            raise
        finally:
            navigateur.close()


if __name__ == "__main__":
    adresse = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("STREAMLIT_URL")
    if not adresse:
        sys.exit("Indiquez l'adresse de l'application (argument ou variable STREAMLIT_URL).")
    for essai in range(1, TENTATIVES + 1):
        try:
            visiter(adresse)
            break
        except Exception as erreur:
            print(f"Tentative {essai}/{TENTATIVES} échouée : {erreur}")
            if essai == TENTATIVES:
                raise
            time.sleep(PAUSE_TENTATIVE)
