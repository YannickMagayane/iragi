# Contributeurs

Personnes et outils ayant contribué au livrable d'audit qualité (`examples/audit-qualite`).

| Contributeur | Rôle | Contributions |
|---|---|---|
| **Yannick Magayane** ([@YannickMagayane](https://github.com/YannickMagayane)) | Auteur et mainteneur — auteur de la bibliothèque Iragi | Jeux de données d'audit, notebook initial (0.6.4), choix et validation des règles métier, relecture et publication |
| **Claude** (Anthropic, assistant IA via Claude Code) | Co-auteur, sous la supervision du mainteneur | Corrections de fiabilité, moteur de remédiation, rapports HTML et PNG, benchmark et graphiques SVG, tests, documentation — commits signés `Co-Authored-By: Claude` |

Le moteur d'analyse est la bibliothèque [Iragi](https://github.com/YannickMagayane/iragi) ; ses propres
règles de contribution sont dans [`CONTRIBUTING.md`](https://github.com/YannickMagayane/iragi/blob/main/CONTRIBUTING.md).

Pour contribuer à ce livrable : lancer les 38 tests (`python -m unittest discover -s tests -t .`) et
régénérer le notebook (`python -m bin.build_notebook && python -m bin.run_notebook`) avant toute pull request.
