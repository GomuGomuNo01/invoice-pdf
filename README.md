# invoice-pdf

[![CI](https://github.com/GomuGomuNo01/invoice-pdf/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/GomuGomuNo01/invoice-pdf/actions/workflows/ci.yml)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Application web pour faire ses factures en quelques minutes : on remplit un formulaire simple, l'aperçu se met à jour en direct, et on télécharge un PDF propre au format A4.

**En ligne : https://facture-pdf-gomu.streamlit.app** (hébergée sur Streamlit Community Cloud).

![Formulaire et aperçu, thème clair](captures/bureau-clair.png)

## Fonctionnalités

- **Formulaire en cinq étapes** : vous, le client, la facture, les prestations, les mentions.
- **Aperçu en direct**, fidèle au PDF, et calcul immédiat des montants, du total et de l'échéance.
- **PDF généré par le serveur** : montants en décimal exact (arrondi au centime), pagination « Page X sur Y », en-tête du tableau répété sur chaque page, police embarquée.
- **Mise en forme de facture classique** : libellés à gauche, montants à droite, prix unitaire et montant HT, mention « TVA non applicable, article 293B du code général des impôts ».
- **Vos coordonnées sont mémorisées** dans votre navigateur pour les factures suivantes, jamais sur le serveur.
- **Thème clair, sombre ou automatique** : par défaut, celui de l'appareil (ordinateur, téléphone).
- **Pensé pour le mobile** : saisie et aperçu séparés, barre d'action toujours visible.
- **Accessible** : navigation au clavier, messages d'erreur reliés aux champs, contrastes vérifiés (WCAG AA).
- **Aucune donnée conservée** : pas de compte, pas de base de données, pas de cookie, pas de mesure d'audience.

| Thème sombre | Sur téléphone | Aperçu sur téléphone |
|---|---|---|
| ![Thème sombre](captures/bureau-sombre.png) | ![Formulaire sur téléphone](captures/mobile-formulaire-clair.png) | ![Aperçu sur téléphone](captures/mobile-apercu-sombre.png) |

| Recommencer | Erreurs de saisie | PDF obtenu |
|---|---|---|
| ![Confirmation de Recommencer](captures/recommencer.png) | ![Erreurs de saisie](captures/erreurs.png) | ![Facture PDF](captures/facture-exemple.png) |

Exemple de PDF : [captures/facture-exemple.pdf](captures/facture-exemple.pdf). Les captures utilisent des données fictives et se regénèrent avec `npm run captures` (dossier `frontend`).

## Architecture

```
Navigateur (React)  --HTTPS-->  Streamlit Community Cloud  -->  app.py (st.App)
  formulaire, aperçu,                                           - sert l'interface compilée (webapp/static)
  calcul en direct,                                             - valide la facture (facture/validation.py)
  thème, coordonnées                                            - calcule les montants (facture/calcul.py)
  mémorisées                                                    - fabrique le PDF (facture/rendu.py, fpdf2)
```

| Partie | Technologies |
|---|---|
| Serveur | Python 3.12, Streamlit 1.67 (`st.App` : routes Starlette), fpdf2 |
| Frontend | React 19, TypeScript, Vite, Zod 4, Vitest, Playwright, axe |
| Police du PDF | Carlito (licence OFL, métriquement compatible avec Calibri), embarquée |
| Hébergement | Streamlit Community Cloud (gratuit) |
| Intégration continue | GitHub Actions, Dependabot, gitleaks |

L'interface compilée est **versionnée** dans `webapp/static` : Streamlit Community Cloud n'exécute pas npm. La CI refuse une interface qui n'est pas à jour avec `frontend/`.

## Démarrage local

Prérequis : Python 3.12 et Node 24.

1. Activer les garde-fous Git (une fois par clone) :
   ```
   git config core.hooksPath .githooks
   ```
2. Facultatif : copier `.env.example` en `.env` pour préremplir l'émetteur (fichier jamais versionné).
3. Serveur (port 8501) :
   ```
   python -m venv .venv
   .venv/Scripts/pip install -r requirements-dev.txt     (Linux et macOS : .venv/bin/pip)
   .venv/Scripts/python -m streamlit run app.py
   ```
4. Ouvrir http://localhost:8501.

Pour modifier l'interface : `cd frontend`, `npm install`, `npm run dev` (port 5173, appels `/api` relayés vers le serveur) ; puis `npm run build` met à jour `webapp/static` (à commiter).

## Tests

```
python -m pytest                   # calculs, formats, validation, API, contenu et pagination du PDF, limites
cd frontend && npm test            # calculs exacts, validation, parcours, thème, Recommencer
cd frontend && npm run lint        # ESLint, dont l'accessibilité (jsx-a11y)
cd frontend && npm run test:e2e    # Playwright sur Streamlit : parcours, accessibilité (axe), mobile, thème sombre
cd frontend && npm run captures    # regénère le dossier captures/
```

## Mise en ligne et exploitation

Hébergement : Streamlit Community Cloud (share.streamlit.io), dépôt `GomuGomuNo01/invoice-pdf`, branche `main`, fichier `app.py`, Python 3.12 (réglage « Advanced settings »). Chaque nouveau commit de `main` redéploie l'application : on développe sur `dev`, puis on livre par pull request vers `main`. Les routes ne se rechargent qu'au démarrage : après un changement de routes, utiliser « Reboot app ».

| Besoin | Outil |
|---|---|
| Réglages (émetteur par défaut, mentions légales) | Settings > Secrets de l'application (mêmes noms que `.env.example`) |
| Ce qui est en ligne | `GET /api/v1/version` |
| Éviter la mise en veille | Workflow « Réveiller l'application Streamlit » : un vrai navigateur visite l'application, quatre créneaux par heure (GitHub n'en garantit aucun ; variable de dépôt `STREAMLIT_URL`) |

## API

`POST /api/v1/invoices/pdf` (JSON) renvoie `application/pdf` en pièce jointe `Facture-<numéro>.pdf`.

```json
{
  "invoiceNumber": "2026-042",
  "invoiceDate": "2026-11-27",
  "paymentTermsDays": 14,
  "client": { "name": "Boulangerie Martin", "addressLines": ["12 rue de la Paix", "75002 Paris"] },
  "lines": [
    { "description": "Mise aux normes du tableau électrique", "quantity": 1, "unit": "forfait", "unitPrice": 850.00 }
  ],
  "notes": "Paiement par virement bancaire.",
  "issuer": {
    "name": "Atelier Dupont Électricité",
    "addressLines": ["8 avenue des Lilas", "33000 Bordeaux"],
    "siret": "362 521 879 00034",
    "email": null,
    "phone": null,
    "iban": null
  }
}
```

- Les montants, le total HT, le total à payer et la date d'échéance sont toujours calculés par le serveur ; tout champ inconnu est refusé.
- Le bloc `issuer` est facultatif : à défaut, l'émetteur de la configuration est utilisé.
- Erreurs au format `application/problem+json` (RFC 9457), avec la liste `errors` des champs invalides.
- Autres points d'accès : `GET /api/v1/issuer` (émetteur configuré), `GET /api/v1/site` (mentions légales), `GET /api/v1/version`, `GET /_stcore/health` (santé de Streamlit).

| Champ | Règle |
|---|---|
| Numéro | 1 à 30 caractères : lettres, chiffres, `-` `/` `_` `.` |
| Délai de paiement | 0 à 365 jours |
| Lignes | 1 à 100 |
| Quantité | strictement positive, 3 décimales au plus |
| Prix unitaire | positif ou nul, 2 décimales au plus |
| SIRET, IBAN, e-mail, téléphone | formats contrôlés |
| Textes | longueurs bornées, caractères de contrôle refusés |

## Sécurité

- Aucune ressource externe chargée pendant le rendu du PDF ; caractères absents de la police remplacés par « ? ».
- Validation stricte côté serveur, corps limité à 256 Ko, 30 PDF par minute et par adresse, 2 rendus simultanés au maximum.
- En-têtes `nosniff` et `Referrer-Policy`, aucune trace d'erreur renvoyée au client ; HTTPS et en-têtes de transport fournis par Streamlit.
- Aucun contenu de facture dans les journaux (identifiants techniques uniquement).
- Hook `pre-commit` et CI : refus des fichiers internes, des tirets longs et des secrets (gitleaks) ; alertes de vulnérabilités Dependabot actives.

## Organisation du dépôt

| Branche | Rôle |
|---|---|
| `dev` | Développement courant. Les mises à jour Dependabot y arrivent. |
| `main` | Version en ligne, protégée : pull request et CI verte obligatoires. |

Les branches de pull request sont temporaires et supprimées après fusion.

## Licence

MIT. La police Carlito est distribuée sous licence SIL Open Font License (`facture/polices/OFL.txt`).
