"""
limites.py - Protections de l'API : débit par adresse et rendus simultanés.

Tout est en mémoire : suffisant pour une instance unique (Streamlit Community Cloud).
"""

import threading
import time
from typing import Callable, Optional

MAX_CLIENTS_SUIVIS = 10_000
OCTETS_MAX_REQUETE = 256 * 1024


class LimiteDebit:
    """Fenêtre fixe d'une minute par adresse."""

    def __init__(self, par_minute: int = 30, horloge: Callable[[], float] = time.time) -> None:
        self.par_minute = max(1, par_minute)
        self._horloge = horloge
        self._fenetres: dict = {}
        self._verrou = threading.Lock()

    def autoriser(self, adresse: str) -> tuple:
        """Retourne (autorisé, secondes_avant_nouvelle_fenêtre)."""
        maintenant = self._horloge()
        minute = int(maintenant // 60)
        reste = max(1, 60 - int(maintenant % 60))
        with self._verrou:
            if len(self._fenetres) > MAX_CLIENTS_SUIVIS:
                self._fenetres = {a: f for a, f in self._fenetres.items() if f[0] >= minute}
            courante = self._fenetres.get(adresse)
            compte = courante[1] + 1 if courante and courante[0] == minute else 1
            self._fenetres[adresse] = (minute, compte)
        return compte <= self.par_minute, reste


class ServeurOccupe(Exception):
    """Trop de rendus en cours : réponse 503, le client peut réessayer."""


class LimiteRendus:
    """Nombre maximal de rendus PDF simultanés (mémoire) ; au-delà, attente courte puis refus."""

    def __init__(self, maximum: int = 2, attente: float = 10.0) -> None:
        self._places = threading.BoundedSemaphore(max(1, maximum))
        self._attente = attente

    def executer(self, travail: Callable[[], bytes]) -> bytes:
        if not self._places.acquire(timeout=self._attente):
            raise ServeurOccupe()
        try:
            return travail()
        finally:
            self._places.release()


def adresse_client(en_tetes, entete_configure: Optional[str], adresse_connexion: str) -> str:
    """En-tête de la plateforme s'il est configuré et présent, sinon adresse de connexion."""
    if entete_configure:
        valeur = en_tetes.get(entete_configure)
        if valeur and valeur.strip():
            return valeur.split(",")[0].strip()
    return adresse_connexion or "inconnue"
