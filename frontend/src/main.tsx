import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles/tokens.css';
import './styles/app.css';
import './styles/sheet.css';

const root = document.getElementById('root');
if (!root) throw new Error('Élément #root introuvable');

// Streamlit affiche l'application dans un cadre et attend ce signal pour le montrer.
if (window.parent !== window) {
  window.parent.postMessage({ stCommVersion: 1, type: 'GUEST_READY' }, '*');
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
