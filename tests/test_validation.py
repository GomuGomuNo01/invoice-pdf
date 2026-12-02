import copy

import pytest

from conftest import FACTURE
from facture import validation


def champs(corps):
    _, erreurs = validation.valider(corps)
    return {e["field"]: e["message"] for e in erreurs}


def modif(**changements):
    corps = copy.deepcopy(FACTURE)
    corps.update(changements)
    return corps


def test_facture_valide():
    requete, erreurs = validation.valider(copy.deepcopy(FACTURE))
    assert erreurs == [] and len(requete["lines"]) == 2


@pytest.mark.parametrize("corps", [[], "x", None, 3])
def test_corps_illisible(corps):
    with pytest.raises(validation.RequeteIllisible):
        validation.valider(corps)


def test_type_incorrect_est_illisible():
    with pytest.raises(validation.RequeteIllisible):
        validation.valider(modif(paymentTermsDays="abc"))


def test_limites():
    assert "invoiceNumber" in champs(modif(invoiceNumber=""))
    assert "paymentTermsDays" in champs(modif(paymentTermsDays=-1))
    assert "paymentTermsDays" in champs(modif(paymentTermsDays=366))
    assert champs(modif(paymentTermsDays=0)) == {}
    assert "notes" in champs(modif(notes="x" * 1001))
    assert "client.name" in champs(modif(client={"name": "", "addressLines": []}))
    assert "client.addressLines" in champs(modif(client={"name": "C", "addressLines": ["a"] * 6})) or \
        any(c.startswith("client.addressLines") for c in champs(modif(client={"name": "C", "addressLines": ["a"] * 6})))


def test_lignes():
    ligne = {"description": "d", "quantity": 1, "unit": "u", "unitPrice": 1}
    assert "lines" in champs(modif(lines=[]))
    assert "lines" in champs(modif(lines=[ligne] * 101))
    assert "lines[0].description" in champs(modif(lines=[{**ligne, "description": ""}]))
    assert "lines[0].description" in champs(modif(lines=[{**ligne, "description": "x" * 501}]))
    assert "lines[0].quantity" in champs(modif(lines=[{**ligne, "quantity": 0}]))
    assert "lines[0].quantity" in champs(modif(lines=[{**ligne, "quantity": 1.2345}]))
    assert "lines[0].quantity" in champs(modif(lines=[{**ligne, "quantity": 1_000_001}]))
    assert "lines[0].unitPrice" in champs(modif(lines=[{**ligne, "unitPrice": -1}]))
    assert "lines[0].unitPrice" in champs(modif(lines=[{**ligne, "unitPrice": 1.234}]))
    assert "lines[0].unit" in champs(modif(lines=[{**ligne, "unit": "x" * 21}]))
    assert champs(modif(lines=[{**ligne, "unitPrice": 0}])) == {}


def test_emetteur():
    assert "issuer.name" in champs(modif(issuer={"name": "x" * 121}))
    assert "issuer.email" in champs(modif(issuer={"email": "pas un email"}))
    assert champs(modif(issuer={"name": "Atelier", "email": "a@b.fr"})) == {}


def test_caracteres_de_controle_c1_refuses():
    assert "notes" in champs(modif(notes="a\u0085b"))
    assert "client.name" in champs(modif(client={"name": "a\u009fb", "addressLines": []}))
