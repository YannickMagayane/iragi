# Améliorations du livrable d'audit

Bilan des améliorations apportées depuis la version initiale **0.6.4** jusqu'à **0.7.2**.
Le détail version par version est dans [`CHANGELOG.md`](CHANGELOG.md).

## 1. Fiabilité des chiffres

| Problème en 0.6.4 | Correction |
|---|---|
| Les anomalies des 22 tableaux PDF étaient dédoublonnées à l'export (« 3 outliers, 1 outliers, 2 outliers ») | Elles sont additionnées : **15 valeurs atypiques** au total |
| Le statut de l'onglet de synthèse Excel était écrit « REJETÉ » quel que soit le score | Statut calculé à partir du score et du seuil |
| Un audit en échec apparaissait « Rejeté » avec un score de 0 | Signalé « Erreur », sans score |
| La planche PNG contenait des valeurs tapées à la main (83 valeurs manquantes, 5 000 lignes, « aucune clé commune », version) | Toutes calculées à partir des résultats d'Iragi |
| Le benchmark affichait « Iragi 0.6.0 » | Version lue dans la bibliothèque installée |
| Les colonnes « Recommandations » ne contenaient qu'un nombre | Recommandations rédigées en français, à partir des compteurs |

## 2. Robustesse du pipeline

- Les erreurs des cellules du notebook étaient affichées puis ignorées, et l'exécution annoncée
  réussie : elles sont désormais **remontées**, et `run_notebook` renvoie un code d'échec.
- L'export JSON porte des **compteurs structurés** (`counts`) au lieu de phrases à découper.
- Version du livrable, version d'Iragi et seuil d'acceptation sont **définis une seule fois**
  (`bin/__init__.py`) et injectés partout, notebook compris.
- Le benchmark ne plante plus quand un fichier manque.

## 3. Qualité des données : remédiation par règles métier

Nouvelle étape 7 (`bin/remediate.py`), sans jamais modifier les originaux :

- normalisation des formats (`34,16 CDF` → `34.16`) ;
- jetons d'erreur et sentinelles traités comme inconnus ;
- reconstruction par les identités métier, vérifiées au centime sur toutes les lignes valides,
  uniquement quand un seul terme manque ;
- quarantaine motivée des lignes irréparables (1 142), journal cellule par cellule (434 corrections) ;
- formules de la synthèse Excel évaluées.

| Source | Avant | Après |
|---|---:|---:|
| Excel · Synthese_Audit | 74,62 | **100** |
| Excel · 5 onglets métier | 97,33 – 97,63 | **100** |
| CSV commandes | 98,63 | **99,69** |
| PDF | 97,08 | inchangé (document source) |

Aucune ligne valide n'est perdue : toutes les lignes mises en quarantaine étaient déjà marquées
`ERREUR` ou `ANOMALIE` à l'origine.

## 4. Benchmark

| 0.6.4 | 0.7.2 |
|---|---|
| Une seule mesure par opération, chronométrée sous `tracemalloc` | Médiane de 3 exécutions non tracées, mémoire mesurée à part |
| PDF mesuré mais jamais tracé | Panneau PDF |
| Aucune mesure du nettoyage | Règles métier contre `auto_clean` d'Iragi : temps et score atteint |
| Grille « marché » présentée comme une mesure | Signalée comme appréciation qualitative, non mesurée |
| Image PNG seule | PNG + 3 graphiques SVG accessibles (`benchmarks/`) + mesures brutes avec leur contexte (`benchmark_resultats.json`) |

Résultat mesuré : `auto_clean` est 15 à 30 fois plus rapide, mais ne remplit que les cellules vides —
il laisse les montants sentinelles et les jetons d'erreur. Les règles métier atteignent 99,69 (CSV)
et 100 (Excel) contre 98,99 et 97,40.

## 5. Rapports

- Rapport HTML **autonome** (plus de Tailwind chargé depuis un CDN), en français, imprimable,
  avec indicateurs, barres de score et scores après remédiation.
- Planche PNG avec le score de la copie nettoyée (◆) pour chaque source.
- Tableau de bord publié, alimenté par `rapport_qualite_lignes.json`.

## 6. Tests, documentation et versionnement

- **38 tests** `unittest` : rapport, remédiation, benchmark (dont les SVG), planche, notebook.
- README complet : résultats, pipeline, défauts par source, règles, benchmark commenté, limites.
- Journal des versions, fichier des contributeurs, historique git (versions taguées `audit-v0.7.x`).
- Intégré au dépôt Iragi dans `examples/audit-qualite/`, exclu du package publié sur PyPI.

## Limites qui demeurent

- Les 1 142 lignes en quarantaine ne peuvent être réparées qu'à partir de la source métier.
- La quantité des transactions Excel n'entre dans aucune formule : inconnue, elle reste inconnue.
- Les onglets Ventes, Logistique et Finance n'ont aucune clé commune : il manque une table de correspondance.
- Les 34 valeurs atypiques restantes du CSV sont des commandes exactes, conservées volontairement.
