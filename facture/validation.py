"""
validation.py - Contrôle de la requête de génération.

Mêmes règles et mêmes messages que le formulaire (frontend/src/domain/invoice.ts) : le serveur fait
autorité, l'interface affiche les messages sur les champs concernés. Les chemins d'erreur suivent le
format attendu par l'interface : "client.name", "lines[0].quantity", "issuer.email".

Deux familles de refus :
- RequeteIllisible : JSON invalide, type inattendu, champ inconnu, date illisible (réponse 400) ;
- erreurs de champs : liste (champ, message), réponse 400 avec le détail.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

# Bornes (identiques au frontend)
REGEX_NUMERO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-/_.]{0,29}$")
REGEX_SIRET = re.compile(r"^$|^(?:\d ?){9}(?:(?:\d ?){5})?$")
REGEX_TELEPHONE = re.compile(r"^[0-9+().\- ]{0,30}$")
REGEX_IBAN = re.compile(r"^$|^[A-Za-z]{2}[0-9]{2}[A-Za-z0-9 ]{10,38}$")
REGEX_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
# Caractères de contrôle refusés, sauf retour à la ligne et tabulation dans les champs multilignes
CONTROLE_SIMPLE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
CONTROLE_MULTILIGNE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

MAX_LIGNES = 100
MAX_NOM = 120
MAX_ADRESSE_LIGNES = 5
MAX_ADRESSE_LIGNE = 120
MAX_DESCRIPTION = 500
MAX_UNITE = 20
MAX_NOTES = 1000
MAX_EMAIL = 120
MAX_DELAI = 365
QUANTITE_MAX = Decimal("1000000")
PRIX_MAX = Decimal("100000000")

MESSAGE_CARACTERES = "Le texte contient des caractères non autorisés."

CHAMPS_FACTURE = {"invoiceNumber", "invoiceDate", "paymentTermsDays", "client", "lines", "notes", "issuer"}
CHAMPS_CLIENT = {"name", "addressLines"}
CHAMPS_LIGNE = {"description", "quantity", "unit", "unitPrice"}
CHAMPS_EMETTEUR = {"name", "addressLines", "siret", "email", "phone", "iban"}


class RequeteIllisible(Exception):
    """Contenu de la requête inutilisable (réponse 400 « Requête illisible »)."""


# ---------- Lecture typée ----------

def _objet(valeur: Any, autorises: set, obligatoire: bool = True) -> Optional[dict]:
    if valeur is None:
        if obligatoire:
            return None
        return None
    if not isinstance(valeur, dict):
        raise RequeteIllisible("objet attendu")
    if set(valeur) - autorises:
        raise RequeteIllisible("champ inconnu")
    return valeur


def _texte(valeur: Any) -> Optional[str]:
    if valeur is None or isinstance(valeur, str):
        return valeur
    raise RequeteIllisible("texte attendu")


def _nombre(valeur: Any) -> Optional[Decimal]:
    if valeur is None:
        return None
    if isinstance(valeur, bool) or not isinstance(valeur, (int, Decimal, float)):
        raise RequeteIllisible("nombre attendu")
    try:
        nombre = valeur if isinstance(valeur, Decimal) else Decimal(str(valeur))
    except InvalidOperation:
        raise RequeteIllisible("nombre illisible") from None
    if not nombre.is_finite():
        raise RequeteIllisible("nombre illisible")
    return nombre


def _entier(valeur: Any) -> Optional[int]:
    nombre = _nombre(valeur)
    if nombre is None:
        return None
    if nombre != nombre.to_integral_value():
        raise RequeteIllisible("entier attendu")
    return int(nombre)


def _liste_textes(valeur: Any) -> Optional[list]:
    if valeur is None:
        return None
    if not isinstance(valeur, list):
        raise RequeteIllisible("liste attendue")
    return [_texte(element) for element in valeur]


def _date(valeur: Any) -> Optional[date]:
    texte = _texte(valeur)
    if texte is None:
        return None
    try:
        return date.fromisoformat(texte)
    except ValueError:
        raise RequeteIllisible("date illisible") from None


# ---------- Règles ----------

def _chiffres(nombre: Decimal) -> tuple:
    """(chiffres de la partie entière, chiffres de la partie décimale) sans zéros inutiles."""
    n = abs(nombre).normalize()
    signe, chiffres, exposant = n.as_tuple()
    if exposant >= 0:
        return len(chiffres) + exposant, 0
    decimales = -exposant
    entiers = max(len(chiffres) - decimales, 0)
    return entiers or 1, decimales


class _Erreurs:
    def __init__(self) -> None:
        self.par_champ: dict = {}

    def ajouter(self, champ: str, message: str) -> None:
        self.par_champ.setdefault(champ, message)  # un seul message par champ (le premier)

    def liste(self) -> list:
        return [{"field": champ, "message": message} for champ, message in sorted(self.par_champ.items())]


def _verifier_texte(erreurs: _Erreurs, champ: str, valeur: Optional[str], *, obligatoire: bool, maximum: int,
                    depasse: str, absent: str = "", multiligne: bool = False) -> None:
    if valeur is None or (obligatoire and not valeur.strip()):
        if obligatoire:
            erreurs.ajouter(champ, absent)
        return
    if len(valeur) > maximum:
        erreurs.ajouter(champ, depasse)
        return
    if (CONTROLE_MULTILIGNE if multiligne else CONTROLE_SIMPLE).search(valeur):
        erreurs.ajouter(champ, MESSAGE_CARACTERES)


def _verifier_adresse(erreurs: _Erreurs, champ: str, lignes: Optional[list], trop_de_lignes: str) -> None:
    if lignes is None:
        return
    if len(lignes) > MAX_ADRESSE_LIGNES:
        erreurs.ajouter(champ, trop_de_lignes)
    for i, ligne in enumerate(lignes):
        chemin = f"{champ}[{i}]"
        if ligne is None:
            erreurs.ajouter(chemin, "Une ligne d'adresse est vide.")
        else:
            _verifier_texte(erreurs, chemin, ligne, obligatoire=False, maximum=MAX_ADRESSE_LIGNE,
                            depasse="Une ligne d'adresse dépasse 120 caractères.")


def _verifier_ligne(erreurs: _Erreurs, i: int, ligne: Optional[dict]) -> Optional[dict]:
    chemin = f"lines[{i}]"
    if ligne is None:
        erreurs.ajouter(chemin, "Une ligne de la facture est vide.")
        return None
    description = _texte(ligne.get("description"))
    quantite = _nombre(ligne.get("quantity"))
    unite = _texte(ligne.get("unit"))
    prix = _nombre(ligne.get("unitPrice"))

    _verifier_texte(erreurs, f"{chemin}.description", description, obligatoire=True, maximum=MAX_DESCRIPTION,
                    depasse="La description dépasse 500 caractères.", absent="La description est obligatoire.",
                    multiligne=True)
    champ = f"{chemin}.quantity"
    if quantite is None:
        erreurs.ajouter(champ, "La quantité est obligatoire.")
    elif quantite <= 0:
        erreurs.ajouter(champ, "La quantité doit être strictement positive.")
    elif quantite > QUANTITE_MAX:
        erreurs.ajouter(champ, "La quantité est trop élevée.")
    elif _chiffres(quantite)[1] > 3:
        erreurs.ajouter(champ, "La quantité accepte au plus 3 décimales.")

    _verifier_texte(erreurs, f"{chemin}.unit", unite, obligatoire=False, maximum=MAX_UNITE,
                    depasse="L'unité dépasse 20 caractères.")
    champ = f"{chemin}.unitPrice"
    if prix is None:
        erreurs.ajouter(champ, "Le prix unitaire est obligatoire.")
    elif prix < 0:
        erreurs.ajouter(champ, "Le prix unitaire doit être positif ou nul.")
    elif prix > PRIX_MAX:
        erreurs.ajouter(champ, "Le prix unitaire est trop élevé.")
    elif _chiffres(prix)[1] > 2:
        erreurs.ajouter(champ, "Le prix unitaire accepte au plus 2 décimales.")
    return {"description": description, "quantity": quantite, "unit": unite, "unitPrice": prix}


def _verifier_emetteur(erreurs: _Erreurs, emetteur: dict) -> dict:
    nom = _texte(emetteur.get("name"))
    adresse = _liste_textes(emetteur.get("addressLines"))
    siret = _texte(emetteur.get("siret"))
    email = _texte(emetteur.get("email"))
    telephone = _texte(emetteur.get("phone"))
    iban = _texte(emetteur.get("iban"))

    _verifier_texte(erreurs, "issuer.name", nom, obligatoire=True, maximum=MAX_NOM,
                    depasse="Le nom dépasse 120 caractères.",
                    absent="Votre nom ou celui de votre entreprise est obligatoire.")
    _verifier_adresse(erreurs, "issuer.addressLines", adresse, "L'adresse contient au plus 5 lignes.")
    if siret is not None and not REGEX_SIRET.match(siret):
        erreurs.ajouter("issuer.siret", "Le SIRET compte 14 chiffres (ou 9 pour un SIREN).")
    if email:
        if len(email) > MAX_EMAIL:
            erreurs.ajouter("issuer.email", "L'adresse e-mail dépasse 120 caractères.")
        elif not REGEX_EMAIL.match(email) or CONTROLE_SIMPLE.search(email):
            erreurs.ajouter("issuer.email", "L'adresse e-mail n'est pas valide.")
    if telephone is not None and not REGEX_TELEPHONE.match(telephone):
        erreurs.ajouter("issuer.phone", "Le téléphone accepte des chiffres, des espaces et + . - ( ).")
    if iban is not None and not REGEX_IBAN.match(iban):
        erreurs.ajouter("issuer.iban", "L'IBAN commence par 2 lettres et 2 chiffres (ex. FR76 ...).")
    return {"name": nom, "addressLines": adresse, "siret": siret, "email": email, "phone": telephone, "iban": iban}


def valider(corps: Any) -> tuple:
    """
    Retourne (requête_typée, erreurs). `requête_typée` contient des Decimal et une date ;
    `erreurs` est la liste triée de {"field", "message"} (vide si tout est valide).
    Lève RequeteIllisible si le contenu est inutilisable.
    """
    if not isinstance(corps, dict) or set(corps) - CHAMPS_FACTURE:
        raise RequeteIllisible("requête inattendue")

    erreurs = _Erreurs()
    numero = _texte(corps.get("invoiceNumber"))
    jour = _date(corps.get("invoiceDate"))
    delai = _entier(corps.get("paymentTermsDays"))
    client = _objet(corps.get("client"), CHAMPS_CLIENT)
    lignes_brutes = corps.get("lines")
    notes = _texte(corps.get("notes"))
    emetteur = _objet(corps.get("issuer"), CHAMPS_EMETTEUR, obligatoire=False)

    if numero is None or not numero.strip():
        erreurs.ajouter("invoiceNumber", "Le numéro de facture est obligatoire.")
    elif not REGEX_NUMERO.match(numero):
        erreurs.ajouter("invoiceNumber",
                        "Le numéro de facture accepte 1 à 30 caractères : lettres, chiffres, - / _ . (ex. 558-00178).")
    if jour is None:
        erreurs.ajouter("invoiceDate", "La date de facture est obligatoire.")
    if delai is None:
        erreurs.ajouter("paymentTermsDays", "Les conditions de paiement sont obligatoires.")
    elif not 0 <= delai <= MAX_DELAI:
        erreurs.ajouter("paymentTermsDays", "Les conditions de paiement doivent être comprises entre 0 et 365 jours.")

    client_valide = {"name": None, "addressLines": None}
    if client is None:
        erreurs.ajouter("client", "Le client est obligatoire.")
    else:
        nom = _texte(client.get("name"))
        adresse = _liste_textes(client.get("addressLines"))
        _verifier_texte(erreurs, "client.name", nom, obligatoire=True, maximum=MAX_NOM,
                        depasse="Le nom du client dépasse 120 caractères.", absent="Le nom du client est obligatoire.")
        _verifier_adresse(erreurs, "client.addressLines", adresse, "L'adresse du client contient au plus 5 lignes.")
        client_valide = {"name": nom, "addressLines": adresse}

    lignes_valides = []
    if lignes_brutes is None:
        erreurs.ajouter("lines", "Au moins une ligne est obligatoire.")
    elif not isinstance(lignes_brutes, list):
        raise RequeteIllisible("liste attendue")
    else:
        if not 1 <= len(lignes_brutes) <= MAX_LIGNES:
            erreurs.ajouter("lines", "La facture doit contenir entre 1 et 100 lignes.")
        for i, ligne in enumerate(lignes_brutes[: MAX_LIGNES + 1]):
            if ligne is not None and not isinstance(ligne, dict):
                raise RequeteIllisible("objet attendu")
            if isinstance(ligne, dict) and set(ligne) - CHAMPS_LIGNE:
                raise RequeteIllisible("champ inconnu")
            valide = _verifier_ligne(erreurs, i, ligne)
            if valide is not None:
                lignes_valides.append(valide)

    _verifier_texte(erreurs, "notes", notes, obligatoire=False, maximum=MAX_NOTES,
                    depasse="Les mentions particulières dépassent 1000 caractères.", multiligne=True)

    emetteur_valide = _verifier_emetteur(erreurs, emetteur) if emetteur is not None else None

    requete = {
        "invoiceNumber": numero,
        "invoiceDate": jour,
        "paymentTermsDays": delai,
        "client": client_valide,
        "lines": lignes_valides,
        "notes": notes,
        "issuer": emetteur_valide,
    }
    return requete, erreurs.liste()
