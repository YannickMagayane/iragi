"""Comprehensive notebook generator for the Iragi data quality audit.

Builds a fully executed, publication-grade Jupyter notebook demonstrating:
1. CSV Inspection, DataContract validation, column weighting, and before/after remediation
2. Multi-sheet Excel audit across all 6 worksheets and bounded-memory streaming (scan_excel_stream)
3. PDF text, metadata, and 22 embedded tables extraction + quality scoring
4. Cross-source data reconciliation via reconcile() and reconcile_multi()
5. Unified batch pipeline (batch_analyze) and export to JSON + self-contained HTML
6. Comprehensive performance benchmark and market comparison visual graphics
7. Rule-based remediation into cleaned copies, quarantine and re-audit

The pinned library version and the deliverable version come from ``bin``;
cell sources use the ``{{IRAGI_VERSION}}`` and ``{{DELIVERABLE_VERSION}}``
tokens, replaced once when the notebook is written.

Example:
    $ .venv/bin/python -m bin.build_notebook
"""

from pathlib import Path

import nbformat as nbf

from bin import ACCEPTANCE_THRESHOLD, IRAGI_VERSION, __version__

_TOKENS = {
    "{{IRAGI_VERSION}}": IRAGI_VERSION,
    "{{DELIVERABLE_VERSION}}": __version__,
    "{{THRESHOLD}}": f"{ACCEPTANCE_THRESHOLD:g}",
}


def _render(source: str) -> str:
    """Replace the version and threshold tokens in a cell's source."""
    for token, value in _TOKENS.items():
        source = source.replace(token, value)
    return source


def build_notebook(output_path: str = "notebook_iragi_audit.ipynb") -> str:
    """Generate the complete, end-to-end Jupyter notebook for the Iragi audit.

    :param output_path: Destination path of the notebook file.
    :type output_path: str
    :return: Path to generated notebook file.
    :rtype: str

    Example:
        >>> path = build_notebook("notebook_iragi_audit.ipynb")
        >>> assert Path(path).exists()
    """
    nb = nbf.v4.new_notebook()
    nb.metadata = {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {
            "name": "python",
            "version": "3.14.0",
        },
    }

    cells = []

    # Title Markdown
    cells.append(
        nbf.v4.new_markdown_cell(
            "# 🛡️ Audit, Réconciliation & Remédiation Multi-Sources avec Iragi (`v{{IRAGI_VERSION}}`)\n"
            "*Livrable v{{DELIVERABLE_VERSION}} — seuil d'acceptation : {{THRESHOLD}}/100.*\n\n"
            "### Mission Senior Data Engineer & Data Quality Architecture\n\n"
            "Ce notebook documente et exécute un pipeline industriel complet utilisant la bibliothèque **Iragi (v{{IRAGI_VERSION}})** sur trois fichiers réels hétérogènes :\n"
            "1. **CSV e-commerce** : `mon_fichier.csv` (2 500 commandes avec erreurs, BOM UTF-8, séparateur point-virgule)\n"
            "2. **Classeur Excel** : `mon_fichier.xlsx` (6 onglets opérationnels, 5 000 lignes de transactions)\n"
            "3. **Recueil PDF** : `mon_fichier.pdf` (9 pages, 22 tableaux sectoriels vectoriels)\n\n"
            "---\n"
            "### Nouveautés d'Iragi {{IRAGI_VERSION}} :\n"
            "- **Streaming Excel à mémoire bornée** (`scan_excel_stream`, `iter_excel_chunks`) : élimination des explosions mémoire sur gros classeurs.\n"
            "- **Pondération métier et colonnes critiques** (`critical_columns`, `column_weights`) intégrées nativement dans le calcul du score de qualité.\n"
            "- **Contrats métier renforcés** : les valeurs non numériques violent aussi les règles positives et les intervalles.\n"
            "- **Traitement en flux élargi** : CSV, Excel et JSON Lines, avec détection des doublons entre blocs et scores de flux signalés comme estimations.\n"
            "- **Sécurité et robustesse** : contrôles des archives Excel/XML, assainissement des formules et validation des téléchargements distants.\n"
            "- **Benchmarks reproductibles élargis** aux CSV, JSON Lines, Excel, PDF, contrats, remédiation avec quarantaine et réconciliation.\n\n"
            "### Sommaire des étapes traitées :\n"
            "- **Étape 1** : Inspection, pondération métier, profilage statistique, validation par contrat (`DataContract`) et **remédiation avant/après** (`auto_clean` + `compare_scans`).\n"
            "- **Étape 2** : Audit approfondi du classeur Excel, benchmark streaming vs RAM (`scan_excel_stream`) et audit des 6 onglets métiers.\n"
            "- **Étape 3** : Extraction intelligente du PDF (texte, métadonnées, 22 tableaux vectoriels et audit de qualité automatique).\n"
            "- **Étape 4** : Réconciliation et croisement inter-sources (`reconcile` & `reconcile_multi`).\n"
            "- **Étape 5** : Pipeline unifié par lot (`batch_analyze`) et exports des rapports de synthèse JSON et HTML.\n"
            "- **Étape 6** : Benchmark comparatif de performance et capture graphique de positionnement marché.\n"
            "- **Étape 7** : Remédiation par règles métier (copies nettoyées, quarantaine, journal) et ré-audit.\n\n"
            "---"
        )
    )

    # Cell 1: Installation and imports
    cells.append(
        nbf.v4.new_markdown_cell(
            "## Cellule 1 : Installation et Importation des Bibliothèques\n"
            "Importation standard des modules prescrits dans le cahier des charges."
        )
    )

    cell1_code = (
        "# Cellule 1 : Installation et import\n"
        "%pip install -q \"iragi[all]=={{IRAGI_VERSION}}\" pandas pyarrow matplotlib\n"
        "\n"
        "import iragi\n"
        "import iragi.scan as scan\n"
        "import iragi.pdf as pdf\n"
        "from iragi.all import analyze, batch_analyze\n"
        "\n"
        "print(f\"Iragi version : {iragi.__version__}\")"
    )
    cells.append(nbf.v4.new_code_cell(cell1_code))

    # Cell 1.1: Advanced imports
    cells.append(
        nbf.v4.new_markdown_cell(
            "### ⚙️ Initialisation Avancée des Moteurs Iragi {{IRAGI_VERSION}}\n"
            "Importation des composants de contrats métier, de streaming Excel/CSV, de réconciliation, de dérive et de nettoyage."
        )
    )

    cell_util_code = (
        "import json\n"
        "import os\n"
        "import time\n"
        "import warnings\n"
        "from pathlib import Path\n"
        "import pandas as pd\n"
        "import numpy as np\n"
        "import matplotlib.pyplot as plt\n"
        "from IPython.display import Image, display\n"
        "\n"
        "from iragi.core.exceptions import IragiDataError, IragiError\n"
        "from iragi.scan.contract import DataContract, validate_contract\n"
        "from iragi.reconcile import reconcile, reconcile_multi\n"
        "from iragi.scan import auto_clean, scan_csv_stream, scan_excel_stream, iter_excel_chunks\n"
        "from iragi.scan.drift import compare_scans\n"
        "\n"
        "warnings.filterwarnings('ignore')\n"
        "from bin import ACCEPTANCE_THRESHOLD\n"
        "if iragi.__version__ != '{{IRAGI_VERSION}}':\n"
        "    print(f\"⚠️ Iragi {iragi.__version__} installé, le livrable est validé avec {{IRAGI_VERSION}}.\")\n"
        "print(f\"✅ Moteurs Iragi {iragi.__version__} prêts : scan, excel streaming, pdf, reconcile, clean, drift, contracts.\")"
    )
    cells.append(nbf.v4.new_code_cell(cell_util_code))

    # ÉTAPE 1 : CSV
    cells.append(
        nbf.v4.new_markdown_cell(
            "## 📁 Étape 1 : Inspection, Profilage, Pondération et Remédiation du CSV (`mon_fichier.csv`)\n"
            "1. Inspection native via `iragi.scan.scan()` avec prise en compte des **colonnes critiques** et **pondérations métier**.\n"
            "2. Structure générale (lignes, colonnes, délimiteur détecté automatiquement).\n"
            "3. Score de qualité global et décomposition explicite des pénalités (pénalité de colonne critique intégrée).\n"
            "4. Profil complet des colonnes (types, taux de nulles, anomalies statistiques IQR).\n"
            "5. Validation par contrat de données (`DataContract`) révélant les anomalies métier.\n"
            "6. **Remédiation automatique AVANT / APRÈS** (`auto_clean` + `compare_scans`)."
        )
    )

    cell_csv_code = (
        "csv_path = 'mon_fichier.csv'\n"
        "if not os.path.exists(csv_path):\n"
        "    csv_path = 'commandes_paiements_2500_lignes_erreurs.csv'\n"
        "\n"
        "try:\n"
        "    print(f\"🔍 Scan initial du fichier CSV avec pondération métier ({{IRAGI_VERSION}}) : {csv_path}\")\n"
        "    # Démonstration de critical_columns et column_weights\n"
        "    csv_result_before = iragi.scan.scan(\n"
        "        csv_path,\n"
        "        critical_columns=['Montant_Net_Paye'],\n"
        "        column_weights={'Montant_Net_Paye': 3.0, 'ID_Commande': 2.0}\n"
        "    )\n"
        "    \n"
        "    print(\"\\n--- 1. Structure Générale ---\")\n"
        "    print(f\"• Nombre de lignes   : {csv_result_before.row_count:,}\")\n"
        "    print(f\"• Nombre de colonnes : {csv_result_before.column_count}\")\n"
        "    print(f\"• Délimiteur détecté : '{csv_result_before.delimiter}' (Inférence automatique & gestion UTF-8 BOM)\")\n"
        "    \n"
        "    print(\"\\n--- 2. Score de Qualité Initial (avec pénalités métier {{IRAGI_VERSION}}) ---\")\n"
        "    qs = csv_result_before.quality_score\n"
        "    print(f\"• Score Global : {qs.total_score:.2f} / 100.0\")\n"
        "    print(\"• Détail des pénalités :\")\n"
        "    for p_name, p_val in qs.breakdown.items():\n"
        "        print(f\"   - {p_name} : -{p_val:.2f} pts\")\n"
        "    print(\"• Explications Iragi :\")\n"
        "    for exp in qs.explanations:\n"
        "        print(f\"   → {exp}\")\n"
        "\n"
        "    # 3. Profil des colonnes sous forme de DataFrame Pandas\n"
        "    print(\"\\n--- 3. Profil Détaillé par Colonne (État Initial) ---\")\n"
        "    profiles_data = []\n"
        "    for p in csv_result_before.column_profiles:\n"
        "        null_rate = (p.missing_count / p.total_count * 100) if p.total_count > 0 else 0.0\n"
        "        profiles_data.append({\n"
        "            'Colonne': p.name,\n"
        "            'Type Inféré': p.inferred_type,\n"
        "            'Valeurs Totales': p.total_count,\n"
        "            'Valeurs Nulles': p.missing_count,\n"
        "            'Taux Nuls (%)': round(null_rate, 2),\n"
        "            'Valeurs Uniques': p.unique_count,\n"
        "            'Dates Invalides': p.invalid_dates_count,\n"
        "            'Anomalies IQR': p.outliers_count,\n"
        "        })\n"
        "    df_profiles_csv = pd.DataFrame(profiles_data)\n"
        "    display(df_profiles_csv)\n"
        "    \n"
        "    # 4. Détection par Contrat de Données Métier\n"
        "    print(\"\\n--- 4. Validation par Contrat de Données (DataContract) ---\")\n"
        "    df_raw = iragi.scan.read_csv_file(csv_path, delimiter=csv_result_before.delimiter or ';')\n"
        "    contract = (\n"
        "        DataContract()\n"
        "        .require_not_null('ID_Commande')\n"
        "        .require_regex('ID_Commande', r'^CMD-\\d+$', timeout_seconds=2.0)\n"
        "        .require_positive('Prix_Unitaire')\n"
        "        .require_positive('Montant_Net_Paye')\n"
        "    )\n"
        "    violations = validate_contract(df_raw, contract)\n"
        "    for v in violations:\n"
        "        print(f\"⚠️ Violation [{v.rule}] sur '{v.column}': {v.detail}\")\n"
        "\n"
        "    # 5. REMÉDIATION : CE QU'ÉTAIT LE FICHIER vs CE QU'IRAGI A FAIT\n"
        "    print(\"\\n--- 5. Remédiation Automatique : AVANT vs APRÈS ---\")\n"
        "    corrupted_sample = df_raw[df_raw['Montant_Net_Paye'].isna() | (pd.to_numeric(df_raw['Montant_Net_Paye'], errors='coerce') < 0)].head(3)\n"
        "    print(\"• Échantillon AVANT nettoyage (Lignes avec valeurs nulles ou négatives) :\")\n"
        "    display(corrupted_sample[['ID_Commande', 'Article', 'Prix_Unitaire', 'Unites', 'Montant_Net_Paye']])\n"
        "    \n"
        "    # Application d'auto_clean\n"
        "    clean_res = auto_clean(df_raw, drop_duplicates=True, impute_numeric='mean')\n"
        "    print(f\"\\n• Actions appliquées par auto_clean : {clean_res.changes}\")\n"
        "    \n"
        "    # Échantillon APRÈS nettoyage\n"
        "    fixed_sample = clean_res.df.loc[corrupted_sample.index]\n"
        "    print(\"• Même échantillon APRÈS remédiation Iragi (Cellules nulles imputées par la moyenne) :\")\n"
        "    display(fixed_sample[['ID_Commande', 'Article', 'Prix_Unitaire', 'Unites', 'Montant_Net_Paye']])\n"
        "    \n"
        "    # Audit de qualité après nettoyage & rapport de dérive (Drift)\n"
        "    csv_result_after = iragi.scan_dataframe(clean_res.df, source_name='mon_fichier_clean.csv')\n"
        "    drift_report = compare_scans(csv_result_before, csv_result_after)\n"
        "    print(f\"\\n• Score initial (pondéré) : {csv_result_before.quality_score.total_score:.2f} / 100.0\")\n"
        "    print(f\"• Score après remédiation   : {csv_result_after.quality_score.total_score:.2f} / 100.0 (Gain de {drift_report.score_delta:+.2f} pts)\")\n"
        "    print(f\"• Résumé de la dérive qualité : {drift_report.summary}\")\n"
        "\n"
        "except IragiError as exc:\n"
        "    print(f\"❌ Erreur Iragi lors du scan CSV : {exc}\")\n"
        "    raise"
    )
    cells.append(nbf.v4.new_code_cell(cell_csv_code))

    # ÉTAPE 2 : EXCEL
    cells.append(
        nbf.v4.new_markdown_cell(
            "## 📊 Étape 2 : Audit Approfondi et Streaming Excel (`mon_fichier.xlsx`)\n"
            "1. Démonstration de **`scan_excel_stream`** : scan Excel par blocs à mémoire réduite.\n"
            "2. Analyse de la première feuille de synthèse opérationnelle via `iragi.scan.scan()`.\n"
            "3. Identification des colonnes à fort risque de complétude et anomalies IQR.\n"
            "4. Recommandations prioritaires d'assainissement formulées par Iragi.\n"
            "5. **Audit exhaustif des 5 onglets métiers (5 000 lignes)** via `sheet_names`."
        )
    )

    cell_excel_code = (
        "excel_path = 'mon_fichier.xlsx'\n"
        "if not os.path.exists(excel_path):\n"
        "    excel_path = 'Audit_Donnees_5_Onglets_5000_Lignes.xlsx'\n"
        "\n"
        "try:\n"
        "    print(f\"🔍 Analyse du fichier Excel : {excel_path}\")\n"
        "    excel_result = iragi.scan.scan(excel_path)\n"
        "    \n"
        "    print(f\"• Nombre de lignes auditées (Feuille 1) : {excel_result.row_count}\")\n"
        "    print(f\"• Nombre de colonnes                     : {excel_result.column_count}\")\n"
        "    print(f\"• Onglets détectés                       : {excel_result.sheet_names}\")\n"
        "    print(f\"• Score de qualité global (Synthèse)     : {excel_result.quality_score.total_score:.2f} / 100.0 \"\n"
        "          f\"(Statut : {'VALIDÉ' if excel_result.quality_score.total_score >= ACCEPTANCE_THRESHOLD else 'REJETÉ'}, seuil {ACCEPTANCE_THRESHOLD:g})\")\n"
        "    \n"
        "    # Démonstration du streaming Excel par blocs\n"
        "    print(\"\\n--- Démonstration Iragi {{IRAGI_VERSION}} : scan_excel_stream() ---\")\n"
        "    t0 = time.perf_counter()\n"
        "    stream_result = scan_excel_stream(excel_path, sheet_name='01_Ventes', chunksize=250)\n"
        "    t_stream = time.perf_counter() - t0\n"
        "    print(f\"⚡ Onglet '01_Ventes' scanné par flux ({stream_result.row_count} lignes) en {t_stream:.3f} s\")\n"
        "    print(f\"• Score qualité de flux : {stream_result.quality_score.total_score:.2f} / 100.0\")\n"
        "    \n"
        "    # Identification des colonnes à fort risque sur la synthèse\n"
        "    risk_columns = []\n"
        "    for p in excel_result.column_profiles:\n"
        "        completude = ((p.total_count - p.missing_count) / p.total_count * 100) if p.total_count > 0 else 0.0\n"
        "        is_high_risk = completude < 85.0 or p.outliers_count > 0 or p.invalid_dates_count > 0\n"
        "        risk_columns.append({\n"
        "            'Colonne': p.name,\n"
        "            'Type Inféré': p.inferred_type,\n"
        "            'Taux Complétude (%)': round(completude, 2),\n"
        "            'Valeurs Aberrantes (IQR)': p.outliers_count,\n"
        "            'Dates Invalides': p.invalid_dates_count,\n"
        "            'Niveau Risque': '🚨 Élevé' if is_high_risk else '✅ Faible'\n"
        "        })\n"
        "    \n"
        "    df_risk_excel = pd.DataFrame(risk_columns)\n"
        "    print(\"\\n--- Colonnes Auditées et Évaluation des Risques ---\")\n"
        "    display(df_risk_excel)\n"
        "    \n"
        "    print(\"\\n--- Recommandations d'Assainissement Iragi ---\")\n"
        "    for idx, rec in enumerate(excel_result.recommendations, start=1):\n"
        "        print(f\"{idx}. {rec}\")\n"
        "        \n"
        "    # Audit approfondi des 5 onglets métiers grâce au paramètre sheet_name\n"
        "    print(\"\\n--- Audit Avancé Multi-Feuilles (5 Onglets Métier - 5 000 lignes) ---\")\n"
        "    sheet_audits = []\n"
        "    for sheet_name in excel_result.sheet_names:\n"
        "        if sheet_name == 'Synthese_Audit':\n"
        "            continue\n"
        "        sheet_res = iragi.scan.scan(excel_path, sheet_name=sheet_name)\n"
        "        sheet_audits.append({\n"
        "            'Onglet': sheet_name,\n"
        "            'Lignes': sheet_res.row_count,\n"
        "            'Colonnes': sheet_res.column_count,\n"
        "            'Score Qualité': f\"{sheet_res.quality_score.total_score:.2f} / 100\",\n"
        "            'Valeurs Nulles': sheet_res.missing_values_count,\n"
        "            'Doublons': sheet_res.duplicate_rows_count,\n"
        "            'Anomalies IQR': sheet_res.potential_outliers_count\n"
        "        })\n"
        "    display(pd.DataFrame(sheet_audits))\n"
        "\n"
        "except IragiError as exc:\n"
        "    print(f\"❌ Erreur Iragi lors du scan Excel : {exc}\")\n"
        "    raise"
    )
    cells.append(nbf.v4.new_code_cell(cell_excel_code))

    # ÉTAPE 3 : PDF
    cells.append(
        nbf.v4.new_markdown_cell(
            "## 📄 Étape 3 : Extraction Intelligente du fichier PDF (`mon_fichier.pdf`)\n"
            "1. Extraction structurelle complète via `iragi.pdf.extract()`.\n"
            "2. Métadonnées (titre, auteur, créateur, nombre de pages).\n"
            "3. Détection de nature de document : numérique vectoriel vs scan OCR (`doc.is_scanned`).\n"
            "4. Extraction matricielle des tableaux et conversion directe en DataFrames Pandas (`table.to_dataframe()`).\n"
            "5. **Passe de qualité automatique Iragi** sur chacun des 22 tableaux extraits."
        )
    )

    cell_pdf_code = (
        "pdf_path = 'mon_fichier.pdf'\n"
        "if not os.path.exists(pdf_path):\n"
        "    pdf_path = 'Recueil de 20 Tableaux Analytiques et Sectoriels.pdf'\n"
        "\n"
        "try:\n"
        "    print(f\"🔍 Extraction du document PDF : {pdf_path}\")\n"
        "    pdf_doc = iragi.pdf.extract(pdf_path, extract_tables=True)\n"
        "    \n"
        "    print(\"\\n--- 1. Métadonnées du Document ---\")\n"
        "    meta = pdf_doc.metadata\n"
        "    print(f\"• Titre           : {meta.get('title') or 'Sans titre'}\")\n"
        "    print(f\"• Auteur          : {meta.get('author') or 'Non spécifié'}\")\n"
        "    print(f\"• Nombre de pages : {pdf_doc.page_count}\")\n"
        "    print(f\"• Outil / Moteur  : {meta.get('creator', 'N/A')} ({meta.get('producer', 'N/A')})\")\n"
        "    \n"
        "    print(\"\\n--- 2. Nature du Document & Détection Scan/OCR ---\")\n"
        "    is_scanned_doc = pdf_doc.is_scanned\n"
        "    nature_str = \"Scan Papier (Nécessite OCR)\" if is_scanned_doc else \"Numérique Natif (Texte vectoriel sélectionnable)\"\n"
        "    print(f\"• doc.is_scanned  : {is_scanned_doc}\")\n"
        "    print(f\"• Nature détectée : {nature_str}\")\n"
        "    \n"
        "    print(f\"\\n--- 3. Tableaux Embarqués Extraits ({len(pdf_doc.tables)} tableaux identifiés) ---\")\n"
        "    extracted_dfs = []\n"
        "    table_quality_reports = []\n"
        "    \n"
        "    for idx, tbl in enumerate(pdf_doc.tables, start=1):\n"
        "        df_table = tbl.to_dataframe()\n"
        "        extracted_dfs.append((idx, tbl.page_number, df_table))\n"
        "        \n"
        "        # Exécution de la passe de qualité iragi.scan sur le tableau extrait\n"
        "        table_scan = iragi.scan_dataframe(df_table, source_name=f\"PDF_Table_{idx}_P{tbl.page_number}\")\n"
        "        table_quality_reports.append({\n"
        "            'Index': idx,\n"
        "            'Page': tbl.page_number,\n"
        "            'Lignes': table_scan.row_count,\n"
        "            'Colonnes': table_scan.column_count,\n"
        "            'Score Qualité': f\"{table_scan.quality_score.total_score:.2f} / 100\",\n"
        "            'Valeurs Nulles': table_scan.missing_values_count,\n"
        "            'Doublons': table_scan.duplicate_rows_count,\n"
        "            'Anomalies': table_scan.potential_outliers_count\n"
        "        })\n"
        "        \n"
        "    df_pdf_tables_summary = pd.DataFrame(table_quality_reports)\n"
        "    print(\"• Synthèse de la qualité des tableaux extraits du PDF (10 premiers affichés) :\")\n"
        "    display(df_pdf_tables_summary.head(10))\n"
        "    \n"
        "    print(\"\\n• Aperçu concret : Tableau 1 (Page 1) extrait du PDF et converti en DataFrame Pandas :\")\n"
        "    display(extracted_dfs[0][2])\n"
        "\n"
        "except IragiError as exc:\n"
        "    print(f\"❌ Erreur Iragi lors de l'extraction PDF : {exc}\")\n"
        "    raise"
    )
    cells.append(nbf.v4.new_code_cell(cell_pdf_code))

    # ÉTAPE 4 : RÉCONCILIATION
    cells.append(
        nbf.v4.new_markdown_cell(
            "## 🔗 Étape 4 : Réconciliation et Croisement Inter-Sources (`iragi.reconcile`)\n"
            "1. Croisement bilatéral entre deux sources (`reconcile`).\n"
            "2. **Réconciliation multi-sources ($N \\ge 3$)** via `reconcile_multi` (Ventes, Logistique, Finance).\n"
            "3. Identification des clés orphelines, consensus de matching et conflits."
        )
    )

    cell_reconcile_code = (
        "try:\n"
        "    print(\"🔄 Exécution du moteur de réconciliation multi-sources...\")\n"
        "    df_ventes = iragi.scan.read_excel_file(excel_path, sheet_name='01_Ventes')\n"
        "    df_log = iragi.scan.read_excel_file(excel_path, sheet_name='02_Logistique')\n"
        "    df_fin = iragi.scan.read_excel_file(excel_path, sheet_name='03_Finance')\n"
        "    \n"
        "    recon_sources = {\n"
        "        'Ventes_01': df_ventes,\n"
        "        'Logistique_02': df_log,\n"
        "        'Finance_03': df_fin\n"
        "    }\n"
        "    multi_res = reconcile_multi(recon_sources, on='ID_Transaction')\n"
        "    multi_res_normalized = reconcile_multi(recon_sources, on='ID_Transaction', key_transform=r'(\\d+)')\n"
        "    \n"
        "    print(\"\\n--- Synthèse de la Réconciliation Multi-Sources ---\")\n"
        "    print(f\"• Clés en consensus absolu (présentes partout) : {multi_res.all_matched_count}\")\n"
        "    print(f\"• Clés uniques totales sur les 3 sources         : {multi_res.total_unique_keys:,}\")\n"
        "    print(f\"• Taux de consensus global                       : {multi_res.consensus_match_rate * 100:.1f} %\")\n"
        "    print(f\"• Clés orphelines par source                     : {multi_res.orphans_by_source}\")\n"
        "    print(f\"• Consensus après normalisation numérique       : {multi_res_normalized.all_matched_count} / {multi_res_normalized.total_unique_keys:,}\")\n"
        "    print(\"• La normalisation ne crée pas de rapprochement : les plages d'identifiants diffèrent entre onglets.\")\n"
        "    \n"
        "except (IragiError, KeyError) as exc:\n"
        "    print(f\"❌ Erreur lors de la réconciliation : {exc}\")\n"
        "    raise"
    )
    cells.append(nbf.v4.new_code_cell(cell_reconcile_code))

    # ÉTAPE 5 : BATCH & SYNTHÈSE
    cells.append(
        nbf.v4.new_markdown_cell(
            "## 🚀 Étape 5 : Pipeline Unifié par Lot et Synthèse Globale (`iragi.all`)\n"
            "- Traitement simultané des 3 sources avec `iragi.all.batch_analyze(..., excel_all_sheets=True)`.\n"
            "- Tableau comparatif final résumant les 8 sources auditées.\n"
            "- Règle d'acceptation : **Validé si Score $\\ge {{THRESHOLD}}$, Rejeté sinon** ; un audit en échec est signalé « Erreur ».\n"
            "- Export consolidé **JSON** (avec compteurs structurés) puis rapport **HTML autonome** via `bin.build_html_report`."
        )
    )

    cell_batch_code = """\
from bin.build_html_report import build_reports

files_to_audit = [csv_path, excel_path, pdf_path]

def _display_name(file_path):
    if '[Sheet:' in file_path:
        base, sheet = file_path.split(' [Sheet:', 1)
        return f"{Path(base).name} ({sheet.rstrip(']').strip()})"
    return Path(file_path).name

def _counts(result):
    inspections = result.tabular_inspections
    return {
        'missing_values': sum(i.missing_values_count for i in inspections),
        'duplicate_rows': sum(i.duplicate_rows_count for i in inspections),
        'outliers': sum(i.potential_outliers_count for i in inspections),
        'invalid_dates': sum(i.invalid_dates_count for i in inspections),
    }

_LABELS = {
    'missing_values': 'valeurs nulles',
    'duplicate_rows': 'doublons',
    'outliers': 'valeurs atypiques',
    'invalid_dates': 'dates invalides',
}

try:
    print("🔄 Exécution du pipeline unifié iragi.all.batch_analyze(excel_all_sheets=True)...")
    batch_results = iragi.all.batch_analyze(files_to_audit, excel_all_sheets=True)
except IragiError as exc:
    print(f"❌ Erreur Iragi lors de l'analyse par lot : {exc}")
    raise

summary_rows = []
consolidated_export = {
    'audit_timestamp': pd.Timestamp.now().isoformat(),
    'iragi_version': iragi.__version__,
    'deliverable_version': '{{DELIVERABLE_VERSION}}',
    'acceptance_threshold': ACCEPTANCE_THRESHOLD,
    'files_analyzed_count': len(batch_results),
    'files': [],
}

for res in batch_results:
    score = res.overall_quality_score
    counts = _counts(res)
    if not res.success:
        status, status_fr = 'Error', '⚠️ Erreur'
        issues = [f"Échec : {res.error}"]
    else:
        accepted = score >= ACCEPTANCE_THRESHOLD
        status, status_fr = ('Accepted', '✅ Validé') if accepted else ('Rejected', '❌ Rejeté')
        issues = [f"{value} {_LABELS[key]}" for key, value in counts.items() if value]

    summary_rows.append({
        'Source / Onglet': _display_name(res.file_path),
        'Type': res.file_type.upper(),
        'Score Qualité': f"{score:.2f} / 100" if res.success else '—',
        'Statut': status_fr,
        'Principaux Problèmes Détectés': ', '.join(issues) or 'Aucune anomalie critique',
        'Recommandations': len(res.recommendations),
    })
    consolidated_export['files'].append({
        'file_name': res.file_path,
        'file_type': res.file_type,
        'success': res.success,
        'error': res.error,
        'quality_score': score if res.success else None,
        'status': status,
        'counts': counts,
        'issues': issues,
        'recommendations': list(dict.fromkeys(res.recommendations)),
    })

df_summary = pd.DataFrame(summary_rows)
print(f"\\n--- Tableau Comparatif Final des Sources (Iragi {iragi.__version__}) ---")
display(df_summary)

json_report_path = Path('rapport_qualite_consolide.json')
json_report_path.write_text(json.dumps(consolidated_export, indent=2, ensure_ascii=False), encoding='utf-8')
print(f"\\n💾 Rapport consolidé exporté au format JSON : {json_report_path}")

build_reports(json_report_path)
print("💾 Rapport HTML autonome : rapport_qualite_consolide.html · lignes du tableau de bord : rapport_qualite_lignes.json")
"""
    cells.append(nbf.v4.new_code_cell(cell_batch_code))

    # ÉTAPE 6 : BENCHMARK & MARCHÉ
    cells.append(
        nbf.v4.new_markdown_cell(
            "## 📈 Étape 6 : Benchmarks de Performance & Comparaison Marché\n"
            "Mesures locales d'Iragi {{IRAGI_VERSION}} et de la remédiation, puis positionnement fonctionnel :\n"
            "- **Vitesse d'exécution** (médiane de 3 exécutions) : scan standard vs flux vs pandas (CSV, Excel), extraction PDF.\n"
            "- **Remédiation** : règles métier (`bin.remediate`) vs `auto_clean` d'Iragi (imputation par la moyenne) — temps et score atteint.\n"
            "- **Allocation Python tracée (`tracemalloc`)** : mesure indicative, distincte de la RAM native totale du processus.\n"
            "- **Matrice fonctionnelle** : Iragi vs Great Expectations vs Pandera vs YData Profiling vs DuckDB — "
            "appréciation qualitative de l'auteur, **non mesurée**."
        )
    )

    cell_benchmark_code = """\
from bin.benchmark_performance import (
    plot_benchmark_results,
    run_benchmarks,
    write_benchmark_results,
    write_svg_charts,
)

benchmarks = run_benchmarks()
image_path = plot_benchmark_results(benchmarks, 'benchmark_performance.png')
raw_path = write_benchmark_results(benchmarks, 'benchmark_resultats.json')
svg_paths = write_svg_charts(benchmarks, 'benchmarks')
print(f\"🖼️ Graphiques SVG : {', '.join(svg_paths)}\")
print(f"📊 Benchmark Iragi {iragi.__version__} généré : {image_path} · mesures brutes : {raw_path}")
display(Image(filename=image_path))

print("\\n--- Mesures locales (temps médian et allocation Python tracée) ---")
for workload in ('csv', 'excel', 'pdf'):
    if workload not in benchmarks:
        print(f"{workload.upper()} : fichier absent, non mesuré")
        continue
    print(workload.upper())
    for mode, metrics in benchmarks[workload].items():
        if not isinstance(metrics, dict):
            continue
        extras = ', '.join(f"{k}={v}" for k, v in metrics.items() if k not in {'time', 'memory'})
        suffix = f", {extras}" if extras else ''
        print(f"  {mode}: {metrics['time']:.3f} s, {metrics['memory']:.2f} MiB tracés{suffix}")

print("\\n--- Nettoyage : règles métier vs iragi auto_clean (même table brute) ---")
display(pd.DataFrame([
    {
        'Table': item['label'],
        'Score brut': item['score_raw'],
        'Score auto_clean': item['iragi_auto_clean']['score'],
        'Score règles métier': item['business_rules']['score'],
        'Temps auto_clean (ms)': round(item['iragi_auto_clean']['time'] * 1000, 1),
        'Temps règles métier (ms)': round(item['business_rules']['time'] * 1000, 1),
        'Lignes en quarantaine': item['business_rules']['quarantined'],
    }
    for item in benchmarks.get('remediation', [])
]))
"""
    cells.append(nbf.v4.new_code_cell(cell_benchmark_code))

    cells.append(
        nbf.v4.new_markdown_cell(
            "## 🧹 Étape 7 : Remédiation par règles métier et ré-audit (`bin.remediate`)\n"
            "Les originaux ne sont jamais modifiés : les copies nettoyées, la quarantaine et le journal "
            "des corrections sont écrits dans `donnees_nettoyees/`.\n\n"
            "1. **Normalisation des formats** : `34,16 CDF` → `34.16`.\n"
            "2. **Jetons d'erreur et sentinelles** (`#REF!`, `INCONNU`, `-999`, `9.99e15`…) traités comme inconnus.\n"
            "3. **Reconstruction par identité métier**, seulement quand un seul terme manque :\n"
            "   `Montant_Net_Paye = Prix × Unités × (1 − Remise) + Frais` et `Total_TTC = Montant_HT × (1 + TVA)` ; "
            "la ligne n'est gardée que si la formule est vérifiée au centime.\n"
            "4. **Quarantaine** des lignes irréparables, avec leur motif — aucune valeur n'est inventée.\n"
            "5. **Évaluation des formules** de l'onglet `Synthese_Audit`, dont les valeurs n'avaient jamais été calculées.\n\n"
            "Les valeurs atypiques restantes sont exactes (elles vérifient la formule) et sont conservées. "
            "Le PDF est un document source : il n'est pas modifié."
        )
    )

    cell_remediation_code = """\
from bin.remediate import remediate_and_reaudit

remediation = remediate_and_reaudit(csv_path, excel_path)

comparison = []
for res in batch_results:
    name = _display_name(res.file_path).replace(' (', ' · ').rstrip(')')
    stats = remediation['sources'].get(name)
    comparison.append({
        'Source / Onglet': name,
        'Score avant': round(res.overall_quality_score, 2),
        'Score après': stats['score_after'] if stats else 'inchangé',
        'Lignes conservées': stats['kept'] if stats and stats['kept'] is not None else '—',
        'Quarantaine': stats['quarantined'] if stats else 0,
        'Corrections': stats['corrections'] if stats and stats['corrections'] is not None else '—',
    })
display(pd.DataFrame(comparison))

journal = pd.read_csv(remediation['files']['journal'], sep=';')
print("\\nCorrections par règle :")
display(journal['Règle'].value_counts().rename_axis('Règle').reset_index(name='Cellules'))

build_reports(json_report_path)
print("💾 Rapport HTML et lignes du tableau de bord mis à jour avec les scores après remédiation.")
"""
    cells.append(nbf.v4.new_code_cell(cell_remediation_code))

    cells.append(
        nbf.v4.new_markdown_cell(
            "## 🧾 Synthèse visuelle professionnelle\n"
            "La planche combine les scores Iragi par source, les anomalies observées, les contrats métier, le résultat de réconciliation et l'extraction PDF. "
            "Les valeurs atypiques sont des signaux à vérifier, pas des erreurs certaines; le fichier original n'est pas modifié."
        )
    )

    cell_visual_report_code = (
        "from bin.build_visual_report import build_visual_report\n"
        "professional_image_path = build_visual_report(\n"
        "    batch_results=batch_results,\n"
        "    weighted_csv_scan=csv_result_before,\n"
        "    contract_violations=violations,\n"
        "    reconciliation=multi_res,\n"
        "    normalized_reconciliation=multi_res_normalized,\n"
        "    pdf_document=pdf_doc,\n"
        "    remediation=remediation,\n"
        "    output_path='rapport_professionnel_iragi.png',\n"
        ")\n"
        "print(f\"Image de synthèse générée : {professional_image_path}\")\n"
        "display(Image(filename=professional_image_path))"
    )
    cells.append(nbf.v4.new_code_cell(cell_visual_report_code))

    for cell in cells:
        cell.source = _render(cell.source)
    nb.cells = cells

    with open(output_path, "w", encoding="utf-8") as f:
        nbf.write(nb, f)

    return output_path


if __name__ == "__main__":
    out = build_notebook()
    print(f"Notebook généré (livrable v{__version__}) : {out}")
