/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const backend = process.env.VITE_BACKEND_URL ?? 'http://localhost:8501';

export default defineConfig({
  // Adresses relatives : sur Streamlit Community Cloud, l'application est servie sous /~/+/ (dans un cadre).
  base: './',
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    // En local, le front appelle /api sur sa propre origine : pas de CORS à gérer.
    proxy: { '/api': { target: backend, changeOrigin: false } },
  },
  preview: {
    port: 4173,
    strictPort: true,
    proxy: { '/api': { target: backend, changeOrigin: false } },
  },
  build: {
    // Le build est versionné : Streamlit Community Cloud n'exécute pas npm.
    outDir: '../webapp/static',
    emptyOutDir: true,
    sourcemap: false,
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
    // Les tests de parcours simulent la frappe au clavier : 5 s par défaut est trop court sur un poste chargé.
    testTimeout: 20_000,
  },
});
