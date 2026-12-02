"""
calcul.py - Calculs de la facture.

Decimal uniquement, arrondi à 2 décimales au centime supérieur (ROUND_HALF_UP). Le montant de chaque
ligne est arrondi, puis le total est la somme des montants arrondis (ce que le lecteur peut vérifier sur
le PDF). TVA non applicable : total à payer = total HT.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

CENTIME = Decimal("0.01")


@dataclass(frozen=True)
class Emetteur:
    nom: Optional[str] = None
    adresse: tuple = ()
    siret: Optional[str] = None
    email: Optional[str] = None
    telephone: Optional[str] = None
    iban: Optional[str] = None

    def contact(self) -> Optional[str]:
        """'email - téléphone', ou None."""
        morceaux = [m for m in (self.email, self.telephone) if m]
        return " - ".join(morceaux) if morceaux else None


@dataclass(frozen=True)
class LigneCalculee:
    description: str
    quantite: Decimal
    unite: Optional[str]
    prix_unitaire: Decimal
    montant: Decimal


@dataclass(frozen=True)
class FactureCalculee:
    numero: str
    date: date
    delai_paiement: int
    echeance: date
    client_nom: str
    client_adresse: tuple
    lignes: tuple = field(default_factory=tuple)
    total_ht: Decimal = Decimal("0.00")
    total_a_payer: Decimal = Decimal("0.00")
    notes: Optional[str] = None


def _ou_none(valeur: Optional[str]) -> Optional[str]:
    return valeur.strip() if valeur and valeur.strip() else None


def calculer_ligne(description: str, quantite: Decimal, unite: Optional[str], prix_unitaire: Decimal) -> LigneCalculee:
    montant = (quantite * prix_unitaire).quantize(CENTIME, rounding=ROUND_HALF_UP)
    return LigneCalculee(
        description=description.strip(),
        quantite=quantite,
        unite=_ou_none(unite),
        prix_unitaire=prix_unitaire.quantize(CENTIME, rounding=ROUND_HALF_UP),
        montant=montant,
    )


def calculer(requete: dict) -> FactureCalculee:
    """`requete` : dictionnaire déjà validé (voir validation.valider) avec Decimal et date."""
    lignes = tuple(
        calculer_ligne(l["description"], l["quantity"], l.get("unit"), l["unitPrice"]) for l in requete["lines"]
    )
    total = sum((l.montant for l in lignes), Decimal("0.00"))
    adresse_client = tuple(a.strip() for a in (requete["client"].get("addressLines") or []) if a and a.strip())
    return FactureCalculee(
        numero=requete["invoiceNumber"].strip(),
        date=requete["invoiceDate"],
        delai_paiement=requete["paymentTermsDays"],
        echeance=requete["invoiceDate"] + timedelta(days=requete["paymentTermsDays"]),
        client_nom=requete["client"]["name"].strip(),
        client_adresse=adresse_client,
        lignes=lignes,
        total_ht=total,
        total_a_payer=total,
        notes=_ou_none(requete.get("notes")),
    )


def emetteur_depuis_requete(donnees: Optional[dict]) -> Optional[Emetteur]:
    """Émetteur saisi dans la requête (facultatif), ou None."""
    if not donnees:
        return None
    return Emetteur(
        nom=_ou_none(donnees.get("name")),
        adresse=tuple(a.strip() for a in (donnees.get("addressLines") or []) if a and a.strip()),
        siret=_ou_none(donnees.get("siret")),
        email=_ou_none(donnees.get("email")),
        telephone=_ou_none(donnees.get("phone")),
        iban=_ou_none(donnees.get("iban")),
    )
