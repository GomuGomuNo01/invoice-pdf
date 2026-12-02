"""
rendu.py - Fabrication du PDF de la facture (fpdf2).

Mise en forme : A4 portrait, marges 18/16/20/16 mm, police Carlito embarquée (sous-ensemble).
Alignements : libellés à gauche, montants à droite, quantité et unité centrées, contenu des cellules
centré verticalement. Le tableau répète son en-tête sur chaque page ; le total vient juste après la
dernière ligne. Aucune ressource externe n'est chargée.

Les couleurs et les cotes reprennent celles de l'aperçu (frontend/src/styles/sheet.css).
"""

import os
from functools import lru_cache
from typing import Optional

from fontTools.ttLib import TTFont
from fpdf import FPDF
from fpdf.fonts import FontFace

from facture import formats
from facture.calcul import Emetteur, FactureCalculee

DOSSIER_POLICES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "polices")
FAMILLE = "Carlito"

# Couleurs
PRIMAIRE = (31, 56, 100)       # #1F3864 (estimation du bleu du modèle Word, à confirmer)
BLANC = (255, 255, 255)
TEXTE = (26, 26, 26)           # #1A1A1A
GRIS_FONCE = (77, 77, 77)      # #4D4D4D
GRIS = (110, 110, 110)         # #6E6E6E (contraste 5,1:1)
FILET = (217, 217, 217)        # #D9D9D9
FOND_TOTAL = (242, 242, 242)   # #F2F2F2

# Page (mm)
MARGE_HAUT, MARGE_DROITE, MARGE_BAS, MARGE_GAUCHE = 18, 16, 20, 16
LARGEUR_PAGE = 210
LARGEUR_UTILE = LARGEUR_PAGE - MARGE_GAUCHE - MARGE_DROITE  # 178

# Tailles (points) et interligne (mm)
CORPS = 10.5
INTERLIGNE = 5.0

# Encadré FACTURE
LARGEUR_ENCADRE = 80
HAUTEUR_BANDEAU = 12.5
HAUTEUR_LIGNE_ENCADRE = 8.4
HAUTEUR_TOTAL_ENCADRE = 9.2

# Tableau : 44 / 11 / 11 / 17 / 17 % de la largeur utile
PROPORTIONS = (44, 11, 11, 17, 17)
COLONNES = tuple(LARGEUR_UTILE * p / 100 for p in PROPORTIONS)
EPAISSEUR_FILET = 0.18  # 0,5 pt

MENTION_TVA = "TVA non applicable, article 293B du code général des impôts"
TITRE_PIED = "Conditions de paiement et mentions particulières :"


@lru_cache(maxsize=1)
def _glyphes_disponibles() -> frozenset:
    """Caractères présents dans la police : les autres sont remplacés par « ? » (sinon trou dans le texte)."""
    cmap = TTFont(os.path.join(DOSSIER_POLICES, "Carlito-Regular.ttf")).getBestCmap()
    return frozenset(cmap)


def nettoyer(texte: str) -> str:
    glyphes = _glyphes_disponibles()
    return "".join(c if (c in "\n\t" or ord(c) in glyphes) else "?" for c in texte)


class _Facture(FPDF):
    def __init__(self) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_margins(MARGE_GAUCHE, MARGE_HAUT, MARGE_DROITE)
        self.set_auto_page_break(auto=True, margin=MARGE_BAS)
        self.alias_nb_pages()
        for style, fichier in (("", "Regular"), ("B", "Bold"), ("I", "Italic"), ("BI", "BoldItalic")):
            self.add_font(FAMILLE, style, os.path.join(DOSSIER_POLICES, f"Carlito-{fichier}.ttf"))

    def header(self) -> None:
        # « Page X sur Y » en haut à droite, dans la marge haute
        self.set_font(FAMILLE, "", 8.5)
        self.set_text_color(*GRIS)
        self.set_xy(MARGE_GAUCHE, 10.5)
        self.cell(LARGEUR_UTILE, 4, f"Page {self.page_no()} sur {{nb}}", align="R")
        self.set_xy(MARGE_GAUCHE, MARGE_HAUT)

    # ---------- Aides ----------
    def texte(self, contenu: str, *, style: str = "", taille: float = CORPS, couleur=TEXTE, hauteur: float = INTERLIGNE,
              x: Optional[float] = None, largeur: Optional[float] = None, align: str = "L") -> None:
        """Un bloc de texte (retour à la ligne automatique) à partir de x (ou de la marge)."""
        self.set_font(FAMILLE, style, taille)
        self.set_text_color(*couleur)
        self.set_x(x if x is not None else MARGE_GAUCHE)
        self.multi_cell(largeur if largeur is not None else LARGEUR_UTILE, hauteur, nettoyer(contenu), align=align,
                        new_x="LMARGIN", new_y="NEXT")


def _bloc_emetteur(pdf: _Facture, emetteur: Emetteur) -> None:
    if emetteur.nom:
        pdf.texte(emetteur.nom, style="B", taille=15, couleur=PRIMAIRE, hauteur=6.5)
        pdf.set_y(pdf.get_y() + 1.2)
    for ligne in emetteur.adresse:
        pdf.texte(ligne)
    premier = True
    for contenu in (f"SIRET : {emetteur.siret}" if emetteur.siret else None, emetteur.contact()):
        if contenu:
            if premier:
                pdf.set_y(pdf.get_y() + 1.8)
                premier = False
            else:
                pdf.set_y(pdf.get_y() + 0.8)
            pdf.texte(contenu, taille=9, couleur=GRIS_FONCE, hauteur=4.2)


def _bloc_client(pdf: _Facture, facture: FactureCalculee, y: float) -> float:
    """Bloc « Facturé à » à gauche ; retourne le bas du bloc."""
    largeur = LARGEUR_UTILE - LARGEUR_ENCADRE - 10
    pdf.set_y(y)
    pdf.set_font(FAMILLE, "B", 8)
    pdf.set_text_color(*GRIS)
    pdf.set_char_spacing(0.5)
    pdf.set_x(MARGE_GAUCHE)
    pdf.cell(largeur, 4, "FACTURÉ À", new_x="LMARGIN", new_y="NEXT")
    pdf.set_char_spacing(0)
    pdf.set_y(pdf.get_y() + 0.8)
    pdf.texte(facture.client_nom, style="B", taille=11, hauteur=5.5, largeur=largeur)
    for ligne in facture.client_adresse:
        pdf.texte(ligne, largeur=largeur)
    return pdf.get_y()


def _bloc_encadre(pdf: _Facture, facture: FactureCalculee, y: float) -> float:
    """Encadré FACTURE à droite (bandeau, quatre lignes, total à payer) ; retourne son bas."""
    x = MARGE_GAUCHE + LARGEUR_UTILE - LARGEUR_ENCADRE
    pdf.set_fill_color(*PRIMAIRE)
    pdf.rect(x, y, LARGEUR_ENCADRE, HAUTEUR_BANDEAU, style="F")
    pdf.set_font(FAMILLE, "B", 20)
    pdf.set_text_color(*BLANC)
    pdf.set_char_spacing(1.5)
    pdf.set_xy(x, y)
    pdf.cell(LARGEUR_ENCADRE, HAUTEUR_BANDEAU, "FACTURE", align="C")
    pdf.set_char_spacing(0)

    lignes = (
        ("Date de facture", formats.date_courte(facture.date)),
        ("Numéro de facture", facture.numero),
        ("Conditions de paiement", f"{facture.delai_paiement} jours"),
        ("Date d'échéance", formats.date_courte(facture.echeance)),
    )
    courant = y + HAUTEUR_BANDEAU
    pdf.set_draw_color(*FILET)
    pdf.set_line_width(EPAISSEUR_FILET)
    for libelle, valeur in lignes:
        pdf.set_xy(x + 3, courant)
        pdf.set_font(FAMILLE, "", CORPS)
        pdf.set_text_color(*GRIS_FONCE)
        pdf.cell(LARGEUR_ENCADRE / 2, HAUTEUR_LIGNE_ENCADRE, nettoyer(libelle))
        pdf.set_xy(x + LARGEUR_ENCADRE / 2, courant)
        pdf.set_font(FAMILLE, "B", CORPS)
        pdf.set_text_color(*TEXTE)
        pdf.cell(LARGEUR_ENCADRE / 2 - 3, HAUTEUR_LIGNE_ENCADRE, nettoyer(valeur), align="R")
        courant += HAUTEUR_LIGNE_ENCADRE
        pdf.line(x, courant, x + LARGEUR_ENCADRE, courant)

    # Total à payer : une seule bande bleue
    pdf.set_fill_color(*PRIMAIRE)
    pdf.rect(x, courant, LARGEUR_ENCADRE, HAUTEUR_TOTAL_ENCADRE, style="F")
    pdf.set_font(FAMILLE, "B", CORPS)
    pdf.set_text_color(*BLANC)
    pdf.set_xy(x + 3, courant)
    pdf.cell(LARGEUR_ENCADRE / 2, HAUTEUR_TOTAL_ENCADRE, "Total à payer")
    pdf.set_xy(x + LARGEUR_ENCADRE / 2, courant)
    pdf.cell(LARGEUR_ENCADRE / 2 - 3, HAUTEUR_TOTAL_ENCADRE, formats.montant(facture.total_a_payer), align="R")
    return courant + HAUTEUR_TOTAL_ENCADRE


def _tableau(pdf: _Facture, facture: FactureCalculee) -> None:
    pdf.set_draw_color(*FILET)
    pdf.set_line_width(EPAISSEUR_FILET)
    pdf.set_font(FAMILLE, "", CORPS)
    pdf.set_text_color(*TEXTE)
    style_entete = FontFace(emphasis="BOLD", size_pt=8.5, color=BLANC, fill_color=PRIMAIRE)
    with pdf.table(
        col_widths=COLONNES,
        width=LARGEUR_UTILE,
        text_align=("LEFT", "CENTER", "CENTER", "RIGHT", "RIGHT"),
        headings_style=style_entete,
        borders_layout="HORIZONTAL_LINES",
        line_height=INTERLIGNE,
        padding=(2.2, 2.5),
        v_align="MIDDLE",
    ) as tableau:
        entete = tableau.row()
        for titre in ("DESCRIPTION", "QUANTITÉ", "UNITÉ", "PRIX UNITAIRE HT", "MONTANT HT"):
            entete.cell(titre)
        corps = FontFace(emphasis="", size_pt=CORPS, color=TEXTE, fill_color=BLANC)
        for ligne in facture.lignes:
            rang = tableau.row()
            for valeur in (nettoyer(ligne.description), formats.quantite(ligne.quantite), nettoyer(ligne.unite or ""),
                           formats.montant(ligne.prix_unitaire), formats.montant(ligne.montant)):
                rang.cell(valeur, style=corps)


def _total_ht(pdf: _Facture, facture: FactureCalculee) -> None:
    """Bande « TOTAL HT » sous les deux dernières colonnes, juste après la dernière ligne."""
    hauteur = 9.6
    if pdf.get_y() + hauteur > pdf.h - MARGE_BAS:
        pdf.add_page()
    y = pdf.get_y()
    x = MARGE_GAUCHE + sum(COLONNES[:3])
    largeur = COLONNES[3] + COLONNES[4]
    pdf.set_fill_color(*FOND_TOTAL)
    pdf.rect(x, y, largeur, hauteur, style="F")
    pdf.set_draw_color(*PRIMAIRE)
    pdf.set_line_width(0.35)
    pdf.line(x, y, x + largeur, y)
    pdf.set_font(FAMILLE, "B", CORPS)
    pdf.set_text_color(*TEXTE)
    pdf.set_xy(x, y)
    pdf.cell(COLONNES[3] - 2.5, hauteur, "TOTAL HT", align="R")
    pdf.set_xy(x + COLONNES[3], y)
    pdf.cell(COLONNES[4] - 2.5, hauteur, formats.montant(facture.total_ht), align="R")
    pdf.set_y(y + hauteur)
    pdf.set_line_width(EPAISSEUR_FILET)


def _pied(pdf: _Facture, facture: FactureCalculee, emetteur: Emetteur) -> None:
    """Mentions : titre en italique, notes éventuelles, TVA non applicable, IBAN."""
    lignes_notes = 0
    if facture.notes:
        # Lignes réellement occupées une fois le texte replié à la largeur de la page
        pdf.set_font(FAMILLE, "", CORPS)
        lignes_notes = len(pdf.multi_cell(LARGEUR_UTILE, INTERLIGNE, nettoyer(facture.notes), dry_run=True,
                                          output="LINES"))
    hauteur = 10 + INTERLIGNE * (3 + lignes_notes + (1 if emetteur.iban else 0))
    if pdf.get_y() + hauteur > pdf.h - MARGE_BAS:
        pdf.add_page()
    pdf.set_y(pdf.get_y() + 10)
    pdf.texte(TITRE_PIED, style="I")
    pdf.set_y(pdf.get_y() + 1.0)
    if facture.notes:
        pdf.texte(facture.notes)
        pdf.set_y(pdf.get_y() + 1.0)
    pdf.texte(MENTION_TVA)
    if emetteur.iban:
        pdf.set_y(pdf.get_y() + 1.0)
        pdf.texte(f"IBAN : {emetteur.iban}")


def generer_pdf(facture: FactureCalculee, emetteur: Emetteur) -> bytes:
    pdf = _Facture()
    pdf.set_title(nettoyer(f"Facture {facture.numero}"))
    pdf.set_producer("invoice-pdf")
    pdf.add_page()

    _bloc_emetteur(pdf, emetteur)
    debut_parties = pdf.get_y() + 12
    bas_client = _bloc_client(pdf, facture, debut_parties)
    bas_encadre = _bloc_encadre(pdf, facture, debut_parties)

    pdf.set_y(max(bas_client, bas_encadre) + 11)
    pdf.set_x(MARGE_GAUCHE)
    _tableau(pdf, facture)
    _total_ht(pdf, facture)
    _pied(pdf, facture, emetteur)
    return bytes(pdf.output())
