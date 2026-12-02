import json

from conftest import texte_pdf
from facture import limites


def post(client, corps, **kw):
    donnees = corps if isinstance(corps, (bytes, str)) else json.dumps(corps)
    return client.post("/api/v1/invoices/pdf", content=donnees, headers={"Content-Type": "application/json"}, **kw)


def test_genere_un_pdf(client, facture):
    r = post(client, facture)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert 'filename="Facture-558-00178.pdf"' in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    assert r.content.startswith(b"%PDF")


def test_contenu_du_pdf(client, facture):
    texte = texte_pdf(post(client, facture).content)
    for attendu in ("FACTURE", "558-00178", "27/11/2026", "11/12/2026", "14 jours", "AMBASSADE DU LIBERIA",
                    "TOTAL HT", "TVA non applicable, article 293B", "Paiement par virement."):
        assert attendu in texte
    assert "1 250,00 €" in texte or "1 250,00 €" in texte.replace(" ", " ")
    assert texte.count("TOTAL HT") == 1


def test_emetteur_de_la_requete_imprime(client, facture):
    facture["issuer"] = {"name": "Atelier Dupont", "addressLines": ["8 avenue des Lilas"], "iban": "FR76 3000 6000"}
    texte = texte_pdf(post(client, facture).content)
    assert "Atelier Dupont" in texte and "IBAN : FR76 3000 6000" in texte


def test_echappement_des_caracteres_speciaux(client, facture):
    facture["lines"][0]["description"] = "<b>gras</b> & ((parenthèses)) \\ 100 %"
    assert "<b>gras</b> & ((parenthèses))" in texte_pdf(post(client, facture).content)


def test_plusieurs_pages_repetent_l_entete_et_un_seul_total(client, facture):
    facture["lines"] = [{"description": f"Ligne {i} " + "texte " * 20, "quantity": 1, "unit": "u", "unitPrice": 1}
                        for i in range(60)]
    texte = texte_pdf(post(client, facture).content)
    assert texte.count("DESCRIPTION") >= 2
    assert texte.count("TOTAL HT") == 1
    assert "Page 1 sur" in texte and "Page 2 sur" in texte


def test_erreurs_de_validation(client, facture):
    facture["invoiceNumber"] = ""
    facture["lines"][0]["quantity"] = 0
    facture["paymentTermsDays"] = 400
    r = post(client, facture)
    assert r.status_code == 400
    assert r.headers["content-type"] == "application/problem+json"
    champs = {e["field"] for e in r.json()["errors"]}
    assert {"invoiceNumber", "lines[0].quantity", "paymentTermsDays"} <= champs
    assert r.json()["errors"] == sorted(r.json()["errors"], key=lambda e: e["field"])


def test_champ_inconnu_ou_json_illisible(client, facture):
    facture["pirate"] = 1
    assert post(client, facture).json()["title"] == "Requête illisible"
    assert post(client, "pas du json").status_code == 400
    assert post(client, b"\xff\xfe").status_code == 400
    assert post(client, "[]").status_code == 400


def test_trop_volumineux(client, facture):
    facture["notes"] = "x" * (limites.OCTETS_MAX_REQUETE + 10)
    assert post(client, facture).status_code == 413


def test_limite_de_debit(client, facture):
    from facture.limites import LimiteDebit
    from webapp import api

    api.LIMITE_DEBIT = LimiteDebit(2)
    assert post(client, facture).status_code == 200
    assert post(client, facture).status_code == 200
    r = post(client, facture)
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_serveur_occupe(client, facture, monkeypatch):
    from webapp import api

    class Plein:
        def executer(self, travail):
            raise limites.ServeurOccupe()

    monkeypatch.setattr(api, "LIMITE_RENDUS", Plein())
    r = post(client, facture)
    assert r.status_code == 503 and r.headers["retry-after"] == "5"


def test_ressources_annexes(client):
    assert client.get("/api/v1/issuer").json()["addressLines"] == []
    assert set(client.get("/api/v1/site").json()) >= {"editorName", "hostName"}
    assert client.get("/api/v1/version").headers["cache-control"] == "no-store"
    r = client.get("/api/v1/inexistant")
    assert r.status_code == 404 and r.headers["content-type"] == "application/problem+json"
    assert client.get("/api/v1/version").headers["x-content-type-options"] == "nosniff"


def test_interface_servie_sans_cache(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-cache" and "last-modified" not in r.headers
    assert client.get("/theme-init.js").status_code == 200


def test_limite_debit_fenetre_fixe():
    t = [0.0]
    lim = limites.LimiteDebit(2, horloge=lambda: t[0])
    assert lim.autoriser("a")[0] and lim.autoriser("a")[0] and not lim.autoriser("a")[0]
    assert lim.autoriser("b")[0]
    t[0] = 61
    assert lim.autoriser("a")[0]


def test_adresse_client_selon_entete():
    assert limites.adresse_client({"cf-connecting-ip": "1.2.3.4, 5.6.7.8"}, "cf-connecting-ip", "9.9.9.9") == "1.2.3.4"
    assert limites.adresse_client({}, "cf-connecting-ip", "9.9.9.9") == "9.9.9.9"
    assert limites.adresse_client({"cf-connecting-ip": "1.2.3.4"}, None, "9.9.9.9") == "9.9.9.9"


def test_pied_reste_groupe_quand_la_note_est_longue(client, facture):
    from pypdf import PdfReader
    import io

    facture["lines"] = [{"description": "x", "quantity": 1, "unit": None, "unitPrice": 1}] * 21
    facture["notes"] = "mot " * 240
    pages = PdfReader(io.BytesIO(post(client, facture).content)).pages
    for page in pages:
        texte = page.extract_text()
        assert ("Conditions de paiement et mentions" in texte) == ("TVA non applicable" in texte)
