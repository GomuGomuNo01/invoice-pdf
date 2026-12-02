from datetime import date
from decimal import Decimal

from facture import calcul, formats


def requete(lignes, jours=30):
    return {"invoiceNumber": "N1", "invoiceDate": date(2026, 1, 31), "paymentTermsDays": jours,
            "client": {"name": "C", "addressLines": []}, "lines": lignes}


def ligne(q, p):
    return {"description": "x", "quantity": Decimal(q), "unit": None, "unitPrice": Decimal(p)}


def test_montant_de_ligne_arrondi_au_centime_superieur():
    assert calcul.calculer(requete([ligne("1", "0.005")])).lignes[0].montant == Decimal("0.01")
    assert calcul.calculer(requete([ligne("3", "0.335")])).lignes[0].montant == Decimal("1.01")


def test_total_est_la_somme_des_montants_arrondis():
    f = calcul.calculer(requete([ligne("1", "0.005"), ligne("1", "0.005"), ligne("1", "0.005")]))
    assert f.total_ht == Decimal("0.03")
    assert f.total_a_payer == f.total_ht


def test_echeance():
    assert calcul.calculer(requete([ligne("1", "1")], 30)).echeance == date(2026, 3, 2)


def test_formats_montant_et_quantite():
    assert formats.montant(Decimal("1250.5")) == "1 250,50 €"
    assert formats.montant(Decimal("0")) == "0,00 €"
    assert formats.quantite(Decimal("2.000")) == "2"
    assert formats.quantite(Decimal("1.5")) == "1,5"
    assert formats.quantite(Decimal("1000")) == "1 000"
    assert formats.date_courte(date(2026, 1, 5)) == "05/01/2026"


def test_nom_de_fichier_assaini():
    assert formats.nom_fichier("558-00178") == "Facture-558-00178.pdf"
    assert formats.nom_fichier("a/b c\"") == "Facture-a-b-c-.pdf"
