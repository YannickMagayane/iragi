"""Create a print-ready French quality overview (PNG) from Iragi audit results.

Every figure and sentence on the poster is computed from the objects the
notebook passes in; nothing about the data is typed by hand.

Example (inside the notebook, after steps 1 to 5):
    >>> from bin.build_visual_report import build_visual_report
    >>> build_visual_report(batch_results, csv_result_before, violations,
    ...                     multi_res, multi_res_normalized, pdf_doc)
"""

from __future__ import annotations

from pathlib import Path
from textwrap import fill
from typing import Any

import iragi
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be chosen first)
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from bin import ACCEPTANCE_THRESHOLD, __version__  # noqa: E402

SUMMARY_SHEET = "Synthese_Audit"


def _plural(count: int, singular: str, plural: str) -> str:
    """French agreement: 0 and 1 take the singular."""
    return f"{count:,} {singular if count <= 1 else plural}".replace(",", " ")


def _sheet_label(result: Any) -> str:
    if result.file_type == "csv":
        return "CSV / commandes"
    if result.file_type == "pdf":
        return "PDF / recueil"
    return f"Excel / {result.file_path.split('[Sheet:', 1)[-1].rstrip('] ').strip()}"


def _source_key(result: Any) -> str:
    """Name a result the way ``bin.remediate`` keys its sources."""
    if "[Sheet:" in result.file_path:
        base, sheet = result.file_path.split("[Sheet:", 1)
        return f"{Path(base.strip()).name} · {sheet.rstrip('] ').strip()}"
    return Path(result.file_path).name


def _column_missing(scan: Any, column: str) -> int | None:
    profile = next((p for p in scan.column_profiles if p.name == column), None)
    return None if profile is None else profile.missing_count


def build_visual_report(
    batch_results,
    weighted_csv_scan,
    contract_violations,
    reconciliation,
    normalized_reconciliation,
    pdf_document,
    output_path: str = "rapport_professionnel_iragi.png",
    critical_column: str = "Montant_Net_Paye",
    remediation: dict[str, Any] | None = None,
) -> str:
    """Render the PNG summary from Iragi's results and return its path.

    :param batch_results: ``batch_analyze(..., excel_all_sheets=True)`` results.
    :param weighted_csv_scan: CSV scan run with critical columns and weights.
    :param contract_violations: ``validate_contract`` output for the CSV.
    :param reconciliation: ``reconcile_multi`` result on raw keys.
    :param normalized_reconciliation: same, after numeric key extraction.
    :param pdf_document: ``iragi.pdf.extract`` result, or ``None``.
    :param critical_column: CSV column whose missing values are called out.
    :param remediation: optional ``bin.remediate`` report; adds the score after cleaning.
    """
    background = "#F2F4F0"
    ink = "#172A25"
    muted = "#68766F"
    line = "#D7DED8"
    green = "#187A5A"
    coral = "#C65345"
    amber = "#C18A2E"
    white = "#FFFFFF"

    inspections = [
        inspection
        for result in batch_results
        for inspection in result.tabular_inspections
    ]
    accepted_count = sum(r.success and r.overall_quality_score >= ACCEPTANCE_THRESHOLD for r in batch_results)
    missing_count = sum(item.missing_values_count for item in inspections)
    outlier_count = sum(item.potential_outliers_count for item in inspections)
    pdf_result = next((r for r in batch_results if r.file_type == "pdf"), None)
    excel_results = [
        result
        for result in batch_results
        if result.file_type == "excel" and SUMMARY_SHEET not in result.file_path
    ]
    summary_result = next(
        (r for r in batch_results if r.file_type == "excel" and SUMMARY_SHEET in r.file_path), None
    )
    excel_rows = sum(item.row_count for result in excel_results for item in result.tabular_inspections)
    excel_missing = [
        item.missing_values_count
        for result in excel_results
        for item in result.tabular_inspections
    ]
    excel_outliers = [
        item.potential_outliers_count
        for result in excel_results
        for item in result.tabular_inspections
    ]
    pdf_inspections = pdf_result.tabular_inspections if pdf_result else []
    pdf_missing = sum(item.missing_values_count for item in pdf_inspections)
    pdf_duplicates = sum(item.duplicate_rows_count for item in pdf_inspections)
    pdf_outliers = sum(item.potential_outliers_count for item in pdf_inspections)
    pdf_scores = [item.quality_score.total_score for item in pdf_inspections]
    weighted_score = weighted_csv_scan.quality_score.total_score
    default_csv_result = next((r for r in batch_results if r.file_type == "csv"), None)
    contract_columns = ", ".join(dict.fromkeys(item.column for item in contract_violations)) or "aucune colonne"
    critical_missing = _column_missing(weighted_csv_scan, critical_column)

    labels = [_sheet_label(result) for result in batch_results]
    scores = [result.overall_quality_score for result in batch_results]
    threshold = ACCEPTANCE_THRESHOLD

    fig = plt.figure(figsize=(16, 10), facecolor=background)
    fig.text(0.055, 0.955, "IRAGI  /  RAPPORT D'AUDIT", color=green, fontsize=10, weight="bold")
    fig.text(
        0.055,
        0.905,
        "État de santé des données",
        color=ink,
        fontsize=27,
        weight="bold",
        family="DejaVu Serif",
    )
    fig.text(
        0.055,
        0.87,
        f"CSV · Excel · PDF   /   {len(batch_results)} audits   /   "
        + (f"{_plural(len(pdf_document.tables), 'tableau PDF', 'tableaux PDF')} sur {pdf_document.page_count} pages"
           if pdf_document is not None else "aucun PDF"),
        color=muted,
        fontsize=11,
    )
    fig.text(0.945, 0.95, "LIVRABLE", color=muted, fontsize=8, ha="right", weight="bold")
    fig.text(0.945, 0.922, __version__, color=ink, fontsize=14, ha="right", weight="bold")

    cards = [
        ("SOURCES ACCEPTÉES", f"{accepted_count}/{len(batch_results)}", f"seuil de décision : {threshold:.0f} / 100", green),
        ("VALEURS MANQUANTES", f"{missing_count:,}".replace(",", " "), "cellules relevées par Iragi", amber),
        ("VALEURS ATYPIQUES", f"{outlier_count:,}".replace(",", " "), "candidates à vérifier, non des erreurs certaines", coral),
        ("CONSENSUS INTER-SOURCES", f"{reconciliation.consensus_match_rate * 100:.0f}%", "après normalisation : "
         + _plural(normalized_reconciliation.all_matched_count, "clé commune", "clés communes"),
         green if reconciliation.consensus_match_rate >= 0.95 else coral),
    ]
    card_x = [0.055, 0.282, 0.509, 0.736]
    for x, (heading, value, note, accent) in zip(card_x, cards):
        card = FancyBboxPatch(
            (x, 0.735),
            0.205,
            0.105,
            boxstyle="round,pad=0.008,rounding_size=0.012",
            transform=fig.transFigure,
            facecolor=white,
            edgecolor=line,
            linewidth=0.8,
        )
        fig.add_artist(card)
        fig.add_artist(plt.Line2D([x + 0.012, x + 0.045], [0.824, 0.824], transform=fig.transFigure,
                                  color=accent, linewidth=2.5))
        fig.text(x + 0.013, 0.805, heading, color=muted, fontsize=7.8, weight="bold")
        fig.text(x + 0.013, 0.769, value, color=ink, fontsize=19, weight="bold")
        fig.text(x + 0.013, 0.747, note, color=muted, fontsize=7.2)

    left_panel = FancyBboxPatch(
        (0.055, 0.22), 0.525, 0.465,
        boxstyle="round,pad=0.008,rounding_size=0.012",
        transform=fig.transFigure, facecolor=white, edgecolor=line, linewidth=0.8,
    )
    right_panel = FancyBboxPatch(
        (0.605, 0.22), 0.34, 0.465,
        boxstyle="round,pad=0.008,rounding_size=0.012",
        transform=fig.transFigure, facecolor=white, edgecolor=line, linewidth=0.8,
    )
    fig.add_artist(left_panel)
    fig.add_artist(right_panel)

    fig.text(0.078, 0.651, "SCORE PAR SOURCE", color=ink, fontsize=10, weight="bold")
    fig.text(0.078, 0.628, f"Score du pipeline Iragi  ·  accepté à partir de {threshold:.0f}", color=muted, fontsize=8.5)
    ax = fig.add_axes([0.19, 0.265, 0.36, 0.335], facecolor=white, zorder=2)
    bar_colors = [green if score >= threshold else coral for score in scores]
    positions = list(range(len(scores)))
    ax.barh(positions, scores, color=bar_colors, height=0.56, zorder=2)
    ax.axvline(threshold, color=amber, linewidth=1.2, linestyle=(0, (3, 3)), zorder=1)
    ax.set_xlim(0, 108)
    ax.set_yticks(positions, labels=labels, fontsize=8)
    ax.invert_yaxis()
    ticks = sorted({0, 50, int(threshold), 100})
    ax.set_xticks(ticks, labels=[str(t) for t in ticks])
    ax.tick_params(axis="x", labelsize=7, colors=muted, length=0, pad=5)
    ax.tick_params(axis="y", length=0, pad=8, colors=ink)
    ax.grid(axis="x", color=line, linewidth=0.6, zorder=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    after_scores = [
        ((remediation or {}).get("sources", {}).get(_source_key(result)) or {}).get("score_after")
        for result in batch_results
    ]
    for position, score, after in zip(positions, scores, after_scores):
        label = f"{score:.1f}" if after is None else f"{score:.1f} → {after:.1f}"
        ax.text(max(score, after or 0) + (3.0 if after is not None else 1.5), position, label, va="center", fontsize=7.5, color=ink, weight="bold")
        if after is not None:
            ax.plot([after], [position], marker="D", markersize=5, color=ink, zorder=3)
    if any(a is not None for a in after_scores):
        ax.set_xlim(0, 118)
        fig.text(0.078, 0.607, "◆ score de la copie nettoyée (bin.remediate)", color=muted, fontsize=7.5)

    fig.text(0.628, 0.651, "LECTURE MÉTIER", color=ink, fontsize=10, weight="bold")
    insights = _business_insights(
        default_csv_result=default_csv_result,
        weighted_score=weighted_score,
        contract_columns=contract_columns,
        critical_column=critical_column,
        critical_missing=critical_missing,
        summary_result=summary_result,
        excel_results=excel_results,
        excel_rows=excel_rows,
        excel_missing=excel_missing,
        excel_outliers=excel_outliers,
        reconciliation=reconciliation,
        normalized_reconciliation=normalized_reconciliation,
        pdf_document=pdf_document,
        pdf_scores=pdf_scores,
        pdf_counts=(pdf_outliers, pdf_missing, pdf_duplicates),
        colors=(green, amber, coral),
    )
    y = 0.615
    for heading, detail, accent in insights:
        fig.add_artist(plt.Line2D([0.628, 0.628], [y - 0.065, y - 0.004], transform=fig.transFigure,
                                  color=accent, linewidth=2.2))
        fig.text(0.64, y, heading, color=ink, fontsize=8, weight="bold", va="top")
        fig.text(0.64, y - 0.023, fill(detail, width=58), color=muted, fontsize=7.1,
                 va="top", linespacing=1.35)
        y -= 0.105

    footer = FancyBboxPatch(
        (0.055, 0.105), 0.89, 0.075,
        boxstyle="round,pad=0.008,rounding_size=0.012",
        transform=fig.transFigure, facecolor="#E6ECE7", edgecolor="none",
    )
    fig.add_artist(footer)
    fig.text(0.073, 0.151, "PRIORITÉ", color=green, fontsize=8, weight="bold")
    fig.text(
        0.16,
        0.151,
        "Corriger les règles métier et la correspondance des clés avant d'automatiser le nettoyage.",
        color=ink,
        fontsize=9,
        weight="bold",
    )
    fig.text(
        0.073,
        0.124,
        f"Les scores et anomalies sont issus d'Iragi {iragi.__version__}. Les valeurs IQR sont à examiner ; "
        "auto_clean ne remplace pas une validation métier.",
        color=muted,
        fontsize=7.4,
    )
    fig.text(0.055, 0.063, "AUDIT MULTI-FORMAT  /  CSV · XLSX · PDF", color=muted, fontsize=7.5, weight="bold")
    fig.text(0.945, 0.063, "GÉNÉRÉ DEPUIS LE NOTEBOOK", color=muted, fontsize=7.5, ha="right", weight="bold")

    destination = Path(output_path)
    fig.savefig(destination, dpi=180, facecolor=background, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)
    return str(destination)

def _business_insights(
    *,
    default_csv_result: Any,
    weighted_score: float,
    contract_columns: str,
    critical_column: str,
    critical_missing: int | None,
    summary_result: Any,
    excel_results: list[Any],
    excel_rows: int,
    excel_missing: list[int],
    excel_outliers: list[int],
    reconciliation: Any,
    normalized_reconciliation: Any,
    pdf_document: Any,
    pdf_scores: list[float],
    pdf_counts: tuple[int, int, int],
    colors: tuple[str, str, str],
) -> list[tuple[str, str, str]]:
    """Write the four 'business reading' notes from the audit results."""
    green, amber, coral = colors
    threshold = ACCEPTANCE_THRESHOLD

    if default_csv_result is None:
        csv_note = ("CSV non audité dans ce lot.", amber)
    else:
        missing_text = (
            f"La colonne critique {critical_column} contient "
            + _plural(critical_missing, "valeur manquante", "valeurs manquantes") + "."
            if critical_missing is not None
            else f"La colonne critique {critical_column} est absente du fichier."
        )
        csv_note = (
            f"Score standard {default_csv_result.overall_quality_score:.2f} ; score pondéré {weighted_score:.2f}/100. "
            f"Contrat en échec sur {contract_columns}. {missing_text}",
            coral if critical_missing else green,
        )

    if excel_results:
        summary_text = ""
        if summary_result is not None:
            summary_score = summary_result.overall_quality_score
            summary_missing = sum(i.missing_values_count for i in summary_result.tabular_inspections)
            verdict = "rejeté" if summary_score < threshold else "validé"
            summary_text = (
                f"L'onglet {SUMMARY_SHEET} est {verdict} ({summary_score:.2f}/100, "
                + _plural(summary_missing, "cellule vide", "cellules vides") + "). "
            )
        excel_note = (
            summary_text
            + f"Les {len(excel_results)} onglets métier totalisent {_plural(excel_rows, 'ligne', 'lignes')}, "
            f"{min(excel_missing)}–{max(excel_missing)} manquants et "
            f"{min(excel_outliers)}–{max(excel_outliers)} valeurs atypiques par onglet.",
            amber,
        )
    else:
        excel_note = ("Aucun onglet Excel métier audité dans ce lot.", amber)

    raw_common = reconciliation.all_matched_count
    normalized_common = normalized_reconciliation.all_matched_count
    if raw_common == 0 and normalized_common == 0:
        recon_text = ("aucune clé commune avant ni après extraction numérique. "
                      "Les plages d'identifiants diffèrent : vérifier la table de correspondance métier.")
        recon_color = coral
    else:
        recon_text = (f"{_plural(raw_common, 'clé commune', 'clés communes')} avant normalisation, "
                      f"{normalized_common} après extraction numérique.")
        recon_color = green if reconciliation.consensus_match_rate >= 0.95 else amber
    recon_note = (
        f"{_plural(reconciliation.total_unique_keys, 'clé distincte', 'clés distinctes')} ; {recon_text}",
        recon_color,
    )

    if pdf_document is None or not pdf_scores:
        pdf_note = ("Aucun tableau PDF audité dans ce lot.", amber)
    else:
        outliers, missing, duplicates = pdf_counts
        nature = "scanné" if pdf_document.is_scanned else "numérique"
        pdf_note = (
            f"Document {nature} de {pdf_document.page_count} pages ; "
            f"{_plural(len(pdf_document.tables), 'tableau extrait', 'tableaux extraits')}. "
            f"Scores des tableaux : {min(pdf_scores):.0f}–{max(pdf_scores):.0f}/100 ; "
            f"{_plural(outliers, 'valeur atypique', 'valeurs atypiques')}, "
            f"{_plural(missing, 'manquant', 'manquants')} et {_plural(duplicates, 'doublon', 'doublons')}.",
            green if min(pdf_scores) >= threshold else amber,
        )

    return [
        ("01  /  CSV", *csv_note),
        ("02  /  EXCEL", *excel_note),
        ("03  /  RAPPROCHEMENT", *recon_note),
        ("04  /  PDF", *pdf_note),
    ]
