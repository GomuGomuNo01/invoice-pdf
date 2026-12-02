"""
app.py - Point d'entrée Streamlit : `streamlit run app.py` (Streamlit Community Cloud lit ce fichier).

Streamlit sert l'interface compilée (webapp/static) et l'API (webapp/api.py).
"""

import streamlit as st

from webapp.api import creer_middlewares, creer_routes

PAGE_DE_REPLI = "webapp/fallback.py"

app = st.App(PAGE_DE_REPLI, routes=creer_routes(), middleware=creer_middlewares())
