"""Page de repli de Streamlit (l'interface réelle est servie par les routes de webapp.api)."""

import streamlit as st

st.set_page_config(page_title="Facture PDF", page_icon="🧾")
st.title("Page introuvable")
st.write("Cette adresse ne correspond à aucune page. Retourner à l'accueil du site.")
