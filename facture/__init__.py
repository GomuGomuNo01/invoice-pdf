"""
facture : cœur de l'application (indépendant de Streamlit et du web).

    validation  contrôle de la requête, mêmes règles et mêmes messages que le formulaire
    calcul      montants exacts (Decimal, arrondi au centime supérieur), total, échéance
    formats     formats français (montants, quantités, dates)
    rendu       fabrication du PDF (fpdf2, police Carlito embarquée)
    limites     limitation de débit par adresse, rendus simultanés
"""
