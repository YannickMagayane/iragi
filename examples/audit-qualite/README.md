# Audit qualité multi-sources avec Iragi

Livrable **v0.7.2** — moteur [Iragi](https://github.com/YannickMagayane/iragi) **0.6.4** (version épinglée).

Audit reproductible de trois fichiers hétérogènes — un CSV de commandes, un classeur Excel
de 6 onglets, un recueil PDF de tableaux : profilage, contrats métier, réconciliation
inter-sources, remédiation par règles métier, benchmark et rapports.

Le bilan des améliorations depuis la version initiale est dans [`AMELIORATIONS.md`](AMELIORATIONS.md),
le détail par version dans [`CHANGELOG.md`](CHANGELOG.md), les contributeurs dans [`CONTRIBUTORS.md`](CONTRIBUTORS.md).

## Résultats en bref

| Source | Score brut | Après remédiation | Lignes conservées | Quarantaine |
|---|---:|---:|---:|---:|
| CSV commandes | 98,63 | **99,69** | 2 206 | 294 |
| Excel · Synthese_Audit | 74,62 | **100** | 6 (formules évaluées) | — |
| Excel · 01_Ventes | 97,47 | **100** | 831 | 169 |
| Excel · 02_Logistique | 97,41 | **100** | 835 | 165 |
| Excel · 03_Finance | 97,33 | **100** | 827 | 173 |
| Excel · 04_IT_Systemes | 97,36 | **100** | 830 | 170 |
| Excel · 05_Marketing | 97,63 | **100** | 829 | 171 |
| PDF recueil | 97,08 | inchangé | — | — |

Seuil d'acceptation : 80/100. Les 34 valeurs atypiques restantes du CSV sont des commandes
exactes (elles vérifient la formule du montant) : elles sont conservées. Le PDF est un document
source et n'est pas modifié. Toutes les lignes en quarantaine étaient déjà marquées `ERREUR`
ou `ANOMALIE` dans les fichiers d'origine : aucune ligne valide n'est perdue.

Autre constat de l'audit : la réconciliation Ventes / Logistique / Finance ne trouve
**aucune clé commune** (3 000 identifiants distincts, plages `TRX-1xxxx`, `TRX-2xxxx`…), même
après extraction numérique — il manque une table de correspondance métier.

## Démarrage rapide

Ce livrable vit dans [`examples/audit-qualite/`](https://github.com/YannickMagayane/iragi/tree/main/examples/audit-qualite)
du dépôt Iragi. Toutes les commandes se lancent **depuis ce dossier** (`cd examples/audit-qualite`) :
son package `bin` est distinct du dossier `bin/` de la bibliothèque, et ses tests ne font pas partie
de la suite `pytest` de la bibliothèque.

Créer l'environnement une fois (Python 3.10 ou plus récent) :

```bash
python -m venv .venv
.venv/bin/python -m pip install "iragi[all]==0.6.4" pandas pyarrow matplotlib nbformat nbconvert ipykernel openpyxl
```

Les mesures publiées ont été faites avec Iragi 0.6.4 ; la 0.6.5 ne modifie que la documentation et
donne les mêmes résultats.

Puis, depuis ce dossier :

```bash
.venv/bin/python -m bin.build_notebook        # régénérer le notebook
.venv/bin/python -m bin.run_notebook          # l'exécuter : produit tous les rapports
.venv/bin/python -m unittest discover -s tests -t .   # lancer les tests
```

Commandes partielles :

```bash
.venv/bin/python -m bin.remediate             # nettoyer et ré-auditer
.venv/bin/python -m bin.build_html_report     # reconstruire le rapport HTML
.venv/bin/python -m bin.benchmark_performance # relancer le benchmark seul
```

La première cellule du notebook installe `iragi[all]==0.6.4` avec `%pip` : elle nécessite un
accès réseau au premier lancement. Une exécution complète dure environ 40 secondes.

## Pipeline du notebook

| Étape | Contenu | Sorties |
|---|---|---|
| 1 | CSV : profilage, pondération métier, contrat `DataContract`, `auto_clean` avant/après | — |
| 2 | Excel : synthèse, scan en flux, audit des 5 onglets métier | — |
| 3 | PDF : métadonnées, détection de scan, 22 tableaux extraits et notés | — |
| 4 | Réconciliation `reconcile_multi` sur les clés brutes puis normalisées | — |
| 5 | `batch_analyze` sur les 8 sources, export consolidé | `rapport_qualite_consolide.json`, `.html`, `rapport_qualite_lignes.json` |
| 6 | Benchmark local | `benchmark_performance.png`, `benchmark_resultats.json`, `benchmarks/*.svg` |
| 7 | Remédiation par règles métier et ré-audit | `donnees_nettoyees/`, `rapport_remediation.json` |
| — | Planche de synthèse | `rapport_professionnel_iragi.png` |

Toute cellule en erreur arrête l'exécution, et `run_notebook` renvoie alors un code de sortie non nul.

## Sources de données

| Fichier (alias) | Contenu | Défauts relevés |
|---|---|---|
| `commandes_paiements_2500_lignes_erreurs.csv` (`mon_fichier.csv`) | 2 500 commandes, séparateur `;`, BOM UTF-8 | 500 lignes `ANOMALIE` : prix `34,16 CDF`, remise `150%_ERR`, unités `INCONNU` / `-999` / ≤ 0, montants `#REF!`, `#NOM?`, `CONV_ERR`, `#DIV/0!`, `9.99e15` ou négatifs |
| `Audit_Donnees_5_Onglets_5000_Lignes.xlsx` (`mon_fichier.xlsx`) | Synthèse + 5 onglets de 1 000 transactions | 200 lignes `ERREUR` par onglet : `N/A_ERR`, `966,79 USD`, `#VALEUR!`, `ERREUR_SAISIE`, quantité `-9999`, montants sentinelles ou négatifs ; synthèse en formules jamais calculées |
| `Recueil de 20 Tableaux Analytiques et Sectoriels.pdf` (`mon_fichier.pdf`) | 9 pages, 22 tableaux vectoriels | 15 valeurs atypiques au sens IQR, aucune donnée manquante |

## Remédiation

Les originaux ne sont jamais modifiés. `bin/remediate.py` applique, dans l'ordre :

1. **Normalisation des formats** : `34,16 CDF` → `34.16`.
2. **Jetons d'erreur et sentinelles** (`#REF!`, `INCONNU`, `-999`, `9.99e15`…) traités comme inconnus.
3. **Reconstruction par identité métier**, uniquement quand **un seul** terme manque :
   - commandes : `Montant_Net_Paye = Prix_Unitaire × Unites × (1 − Remise_Pct) + Frais_Livraison` ;
   - transactions : `Total_TTC = Montant_HT × (1 + Taux_TVA)`.

   Ces identités sont vérifiées au centime sur toutes les lignes valides d'origine (2 000 commandes,
   800 transactions par onglet). Une valeur reconstruite doit être plausible — quantité entière
   positive, remise parmi 0 / 5 / 10 / 15 %, TVA parmi 5 / 16 / 20 % — et la ligne n'est gardée
   que si la formule est vérifiée au centime.
4. **Quarantaine** des lignes irréparables, avec leur motif (deux termes inconnus, quantité
   inconnue qu'aucune formule ne détermine…). Aucune valeur n'est inventée.
5. **Formules de `Synthese_Audit`** (`COUNTA`, `COUNTIF`, ratios) évaluées sur les onglets d'origine.

Les lignes corrigées prennent le statut `CORRIGE`. Fichiers produits dans `donnees_nettoyees/` :

| Fichier | Contenu |
|---|---|
| `commandes_nettoyees.csv` | Commandes conservées (séparateur `;`). |
| `audit_nettoye.xlsx` | Synthèse calculée et 5 onglets nettoyés. |
| `quarantaine.xlsx` | Un onglet par source ; colonne `Motif_Quarantaine`. |
| `journal_corrections.csv` | Une ligne par cellule modifiée : source, identifiant, colonne, avant, après, règle (434 corrections). |

## Benchmark

`bin/benchmark_performance.py` mesure, sur la machine locale, chaque opération 3 fois sans
traçage (médiane conservée), puis une fois sous `tracemalloc` pour le pic d'allocation Python.
Les mesures brutes et leur contexte (versions, plateforme, nombre de CPU) sont enregistrés dans
`benchmark_resultats.json`, et trois graphiques SVG accessibles sont produits dans `benchmarks/` :

![Scans : temps médian et mémoire Python](benchmarks/benchmark_scans.svg)

![PDF et nettoyage : temps médian](benchmarks/benchmark_pdf_remediation.svg)

![Score qualité Iragi après nettoyage](benchmarks/benchmark_scores.svg)

Mesures du 21/12/2026 (Python 3.14.4, pandas 3.1.1, Linux x86_64, 16 CPU) :

| Opération | Temps médian | Pic Python tracé |
|---|---:|---:|
| CSV 2 500 lignes — scan Iragi standard | 48 ms | 1,1 Mio |
| CSV — scan Iragi en flux | 74 ms | 2,1 Mio |
| CSV — lecture pandas seule | 12 ms | 2,2 Mio |
| Excel 01_Ventes 1 000 lignes — scan standard | 224 ms | 2,8 Mio |
| Excel — scan en flux | 204 ms | 2,5 Mio |
| Excel — lecture pandas seule | 95 ms | 2,8 Mio |
| PDF — extraction des 22 tableaux | 958 ms | 35,7 Mio |
| PDF — extraction complète (texte, métadonnées, tableaux) | 962 ms | 38,1 Mio |

Nettoyage de la même table brute — règles métier contre `auto_clean` d'Iragi (imputation par la moyenne) :

| Table | Score brut | `auto_clean` | Règles métier | Temps `auto_clean` | Temps règles |
|---|---:|---:|---:|---:|---:|
| CSV commandes | 98,63 | 98,99 | **99,69** | 18 ms | 515 ms |
| Excel 01_Ventes | 97,47 | 97,40 | **100** | 11 ms | 166 ms |

`auto_clean` est environ 15 à 30 fois plus rapide mais ne remplit que les cellules vides : sur le CSV,
il laisse en place les 65 montants sentinelles et les 197 jetons d'erreur, que les règles métier
traitent. Les règles sont plus lentes (parcours ligne à ligne), ce qui reste négligeable à cette
échelle.

Lecture des chiffres :

- un scan Iragi coûte plus qu'une lecture pandas, car il profile toutes les colonnes ;
- le mode flux réduit la mémoire sur Excel, pas sur un CSV de cette taille ;
- les temps varient d'une exécution à l'autre : comparer des mesures prises sur la même machine ;
- la grille de couverture fonctionnelle (bas de `benchmark_performance.png`) est une appréciation
  qualitative de l'auteur, **non mesurée**.

## Sorties

| Fichier | Contenu |
|---|---|
| `rapport_qualite_consolide.json` | Export brut : score, statut, compteurs structurés (`counts`), recommandations par source. |
| `rapport_qualite_consolide.html` | Rapport autonome (sans CDN ni JavaScript), imprimable, avec scores après remédiation. |
| `rapport_qualite_lignes.json` | Une ligne par source ; données du tableau de bord publié. |
| `rapport_remediation.json` | Bilan de la remédiation : règles, lignes conservées, quarantaine, corrections, score après. |
| `rapport_professionnel_iragi.png` | Planche de synthèse (◆ = score de la copie nettoyée). |
| `benchmark_performance.png` | Benchmark : scans, PDF, remédiation, couverture fonctionnelle. |
| `benchmark_resultats.json` | Mesures brutes du benchmark et contexte d'exécution. |
| `benchmarks/*.svg` | Graphiques SVG du benchmark : scans, PDF et nettoyage, scores. |

## Structure du code

| Module | Rôle |
|---|---|
| `bin/__init__.py` | Constantes partagées : `__version__` (livrable), `IRAGI_VERSION`, `ACCEPTANCE_THRESHOLD`. |
| `bin/build_notebook.py` | Génère `notebook_iragi_audit.ipynb` ; les versions sont injectées depuis `bin`. |
| `bin/run_notebook.py` | Exécute le notebook de bout en bout. |
| `bin/remediate.py` | Règles de remédiation, quarantaine, journal, ré-audit. |
| `bin/build_html_report.py` | Export JSON → rapport HTML et lignes du tableau de bord. |
| `bin/build_visual_report.py` | Planche PNG, entièrement calculée à partir des résultats. |
| `bin/benchmark_performance.py` | Benchmark, export des mesures et graphiques SVG. |
| `tests/` | 38 tests `unittest` (aucune dépendance supplémentaire). |

## Règles d'interprétation

- Une source est **validée** si son score atteint 80/100, **rejetée** sinon, et en **erreur** si l'audit échoue.
- Les valeurs atypiques (au-delà de 1,5 × l'écart interquartile) sont des candidates à vérifier,
  pas des erreurs certaines.
- Le score Iragi pénalise les cellules vides, les doublons, les valeurs atypiques, les dates
  invalides et les colonnes vides, proportionnellement au nombre de lignes.

## Limites connues

- Les lignes en quarantaine (1 142) ne peuvent être réparées qu'à partir de la source métier.
- La quantité des transactions Excel n'entre dans aucune formule : inconnue, elle n'est pas reconstructible.
- L'absence de clé commune entre onglets empêche tout rapprochement tant qu'une table de correspondance
  n'est pas fournie.

## Versions

Modifier `__version__` (livrable) ou `IRAGI_VERSION` (bibliothèque) dans `bin/__init__.py`, régénérer
et exécuter le notebook, puis consigner les changements dans `CHANGELOG.md`.
