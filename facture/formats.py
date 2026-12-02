"""
formats.py - Formats français du PDF.

L'espace des milliers est l'espace insécable U+00A0 (présente dans toutes les polices).
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

NBSP = " "
CENTIME = Decimal("0.01")


def _grouper(entiers: str) -> str:
    """'1250000' -> '1 250 000' (espaces insécables)."""
    morceaux = []
    while len(entiers) > 3:
        morceaux.insert(0, entiers[-3:])
        entiers = entiers[:-3]
    morceaux.insert(0, entiers)
    return NBSP.join(morceaux)


def montant(valeur: Decimal) -> str:
    """Decimal('1250.5') -> '1 250,50 €' (espaces insécables)."""
    return f"{nombre_monetaire(valeur)}{NBSP}€"


def nombre_monetaire(valeur: Decimal) -> str:
    """Montant sans symbole : '1 250,50'."""
    arrondi = valeur.quantize(CENTIME, rounding=ROUND_HALF_UP)
    signe = "-" if arrondi < 0 else ""
    entiers, _, decimales = f"{abs(arrondi):f}".partition(".")
    return f"{signe}{_grouper(entiers)},{decimales.ljust(2, '0')}"


def quantite(valeur: Decimal) -> str:
    """2 -> '2', 1.5 -> '1,5', 0.125 -> '0,125', 1000 -> '1 000'."""
    texte = f"{valeur:f}"
    entiers, _, decimales = texte.partition(".")
    decimales = decimales.rstrip("0")
    resultat = _grouper(entiers)
    return f"{resultat},{decimales}" if decimales else resultat


def date_courte(valeur: date) -> str:
    """jj/mm/aaaa."""
    return valeur.strftime("%d/%m/%Y")


def nom_fichier(numero: str) -> str:
    """Facture-558-00178.pdf ; les caractères hors [A-Za-z0-9_.-] sont remplacés par '-'."""
    import re

    return "Facture-" + re.sub(r"[^A-Za-z0-9_.-]", "-", numero) + ".pdf"
