# Journal des versions

## 0.7.0 — 2026-12-21

Moteur inchangé : Iragi 0.6.4.

### Ajouté
- `bin/remediate.py` : remédiation par règles métier vers des copies nettoyées (originaux intacts),
  quarantaine motivée des lignes irréparables, journal cellule par cellule, puis ré-audit.
- Étape 7 du notebook : comparaison avant / après et corrections par règle.
- Rapport HTML, tableau de bord et planche PNG : score après remédiation et quarantaine par source.
- 16 tests de remédiation (34 tests au total).

### Résultats
- Excel : 6 onglets sur 6 à 100/100 (synthèse : 74,62 → 100).
- CSV : 98,63 → 99,69/100 ; 2 206 lignes conservées, 294 en quarantaine, 282 corrections.
- PDF inchangé : 97,08/100.

## 0.6.5 — 2026-12-21

Moteur inchangé : Iragi 0.6.4.

### Corrigé
- Les anomalies des tableaux PDF étaient dédoublonnées à l'export (« 3 outliers, 1 outliers, 2 outliers ») ;
  elles sont désormais additionnées : 15 valeurs atypiques au total.
- Le statut de l'onglet Excel de synthèse était écrit « REJETÉ » quel que soit le score ; il est calculé.
- Un audit en échec était classé « Rejeté » avec un score de 0 ; il est maintenant signalé « Erreur ».
- Les erreurs des cellules étaient affichées puis ignorées, et `run_notebook` annonçait un succès ;
  elles sont désormais remontées.
- La planche PNG contenait des valeurs écrites à la main (83 valeurs manquantes, 5 000 lignes,
  « aucune clé commune », version 0.6.4) ; tout est calculé à partir des résultats.
- Le benchmark affichait « Iragi 0.6.0 ».

### Amélioré
- Rapport HTML autonome (sans CDN ni JavaScript), en français, imprimable, avec indicateurs et recommandations.
- Export JSON enrichi de compteurs structurés (`counts`), de la version du livrable et du seuil.
- Benchmark : temps médian sur plusieurs exécutions, mesure de la mémoire séparée du chronométrage,
  fichiers absents ignorés proprement, libellés en français ; la grille fonctionnelle est signalée comme non mesurée.
- Versions et seuil centralisés dans `bin/__init__.py`.
- Tableau de bord publié à partir de `rapport_qualite_lignes.json`.
- Ajout de tests unitaires, d'un README et de ce journal.

## 0.6.4

Version initiale du livrable, construite avec Iragi 0.6.4.
