# Audit qualité multi-sources avec Iragi

Livrable **v0.7.0** — moteur [Iragi](https://github.com/YannickMagayane/iragi) **0.6.4** (version épinglée).

Audit de trois fichiers hétérogènes — un CSV de commandes, un classeur Excel de 6 onglets,
un recueil PDF de tableaux : profilage, contrats métier, réconciliation inter-sources,
benchmark, remédiation par règles métier et rapports.

## Contenu

| Élément | Rôle |
|---|---|
| `bin/__init__.py` | Constantes partagées : version du livrable, version d'Iragi, seuil d'acceptation (80/100). |
| `bin/build_notebook.py` | Génère `notebook_iragi_audit.ipynb` (7 étapes). |
| `bin/run_notebook.py` | Exécute le notebook de bout en bout ; code de sortie ≠ 0 si une cellule échoue. |
| `bin/build_html_report.py` | Transforme l'export JSON en rapport HTML autonome et en lignes pour le tableau de bord. |
| `bin/build_visual_report.py` | Planche PNG de synthèse (`rapport_professionnel_iragi.png`). |
| `bin/benchmark_performance.py` | Benchmark local temps / mémoire (`benchmark_performance.png`). |
| `bin/remediate.py` | Copies nettoyées, quarantaine et journal des corrections, puis ré-audit. |
| `tests/` | Tests unitaires (`unittest`, aucune dépendance supplémentaire). |

Les fichiers `mon_fichier.csv`, `mon_fichier.xlsx` et `mon_fichier.pdf` sont des liens
symboliques vers les données d'origine.

## Utilisation

Toutes les commandes se lancent depuis la racine du projet, avec l'environnement `.venv` :

```bash
.venv/bin/python -m bin.build_notebook        # régénérer le notebook
.venv/bin/python -m bin.run_notebook          # l'exécuter et produire tous les rapports
.venv/bin/python -m bin.remediate             # nettoyer et ré-auditer seulement
.venv/bin/python -m bin.build_html_report     # reconstruire seulement le rapport HTML
.venv/bin/python -m unittest discover -s tests -t .   # lancer les tests
```

La première cellule du notebook installe `iragi[all]==0.6.4` avec `%pip` : elle nécessite
un accès réseau au premier lancement.

## Sorties

| Fichier | Contenu |
|---|---|
| `rapport_qualite_consolide.json` | Export brut : score, statut, compteurs structurés et recommandations par source. |
| `rapport_qualite_consolide.html` | Rapport autonome (sans CDN ni JavaScript), imprimable. |
| `rapport_qualite_lignes.json` | Une ligne par source ; données du tableau de bord publié. |
| `rapport_professionnel_iragi.png` | Planche de synthèse. |
| `benchmark_performance.png` | Benchmark local. |
| `rapport_remediation.json` | Bilan de la remédiation : lignes conservées, quarantaine, corrections, score après. |
| `donnees_nettoyees/` | `commandes_nettoyees.csv`, `audit_nettoye.xlsx`, `quarantaine.xlsx`, `journal_corrections.csv`. |

## Remédiation

Les originaux ne sont jamais modifiés. Les règles, appliquées par `bin/remediate.py` :

1. normalisation des formats (`34,16 CDF` → `34.16`) ;
2. jetons d'erreur (`#REF!`, `INCONNU`…) et sentinelles (`-999`, `9.99e15`) traités comme inconnus ;
3. reconstruction par identité métier quand **un seul** terme manque —
   `Montant_Net_Paye = Prix × Unités × (1 − Remise) + Frais`, `Total_TTC = Montant_HT × (1 + TVA)` —
   la ligne n'étant gardée que si la formule est vérifiée au centime ;
4. quarantaine des lignes irréparables, avec leur motif ; aucune valeur n'est inventée ;
5. évaluation des formules de `Synthese_Audit`, jamais calculées dans le fichier d'origine.

Résultat : les 6 onglets Excel atteignent 100/100 et le CSV 99,69/100. Les 34 valeurs atypiques
restantes du CSV sont des commandes exactes (elles vérifient la formule) et sont conservées. Le PDF,
document source, n'est pas modifié (97,08/100). Toutes les lignes mises en quarantaine étaient déjà
marquées `ERREUR` ou `ANOMALIE` dans les fichiers d'origine.

## Règles et limites

- Une source est **validée** si son score atteint 80/100, **rejetée** sinon, et en **erreur** si l'audit échoue.
- Les valeurs atypiques (au-delà de 1,5 × l'écart interquartile) sont des candidates à vérifier, pas des erreurs certaines.
- Le benchmark donne des temps médians sur la machine locale ; la mémoire est le pic `tracemalloc`
  (allocations Python uniquement). La grille de couverture fonctionnelle est une appréciation
  qualitative, **non mesurée**.

## Changer de version

Modifier `__version__` (livrable) ou `IRAGI_VERSION` (bibliothèque) dans `bin/__init__.py`,
puis régénérer et exécuter le notebook. Consigner les changements dans `CHANGELOG.md`.
