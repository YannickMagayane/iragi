"""Local benchmark of Iragi and of the audit's remediation on the CSV, Excel and PDF files.

Workloads:

* **scans** — Iragi standard and streaming scans against a plain pandas read
  (CSV, one Excel sheet);
* **PDF** — table extraction and full extraction (text, metadata, tables);
* **remediation** — ``bin.remediate`` business rules against Iragi's generic
  ``auto_clean`` (mean imputation) on the same tables: time, and the Iragi
  quality score each one reaches.

Each workload is timed several times without tracing (the median is kept),
then run once more under ``tracemalloc`` for its peak Python allocation.
``tracemalloc`` only sees memory allocated through Python, not native buffers,
so the memory figures are indicative. ``write_benchmark_results`` saves the raw
figures with the machine context to ``benchmark_resultats.json``.

The capability grid drawn at the bottom is a qualitative, author-assigned
assessment (1 to 5). It is not measured and is labelled as such on the chart.

Example:
    $ .venv/bin/python -m bin.benchmark_performance
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import time
import tracemalloc
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import iragi
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be chosen first)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from iragi.scan import auto_clean  # noqa: E402

from bin import __version__  # noqa: E402
from bin.remediate import remediate_orders, remediate_transactions  # noqa: E402

DEFAULT_REPEATS = 3
TABULAR_MODES = (
    ("iragi_standard", "Iragi — scan standard", "#1e3a8a"),
    ("iragi_stream", "Iragi — scan en flux", "#0284c7"),
    ("pandas_baseline", "pandas — lecture seule", "#94a3b8"),
)


def measure_execution(func: Callable[..., Any], *args: Any, repeats: int = 1, **kwargs: Any) -> tuple[float, float, Any]:
    """Return ``(median_seconds, peak_traced_mib, result)`` for ``func(*args, **kwargs)``.

    Timing runs are made without tracing so ``tracemalloc`` does not slow them;
    one extra traced run gives the peak Python allocation.

    Example:
        >>> elapsed, mem, res = measure_execution(sum, [1, 2, 3])
        >>> res, elapsed >= 0.0, mem >= 0.0
        (6, True, True)
    """
    timings = []
    result = None
    for _ in range(max(1, repeats)):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        timings.append(time.perf_counter() - start)

    tracemalloc.start()
    try:
        func(*args, **kwargs)
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return statistics.median(timings), peak_bytes / (1024 * 1024), result


def _metrics(elapsed: float, memory: float, **extra: Any) -> dict[str, Any]:
    return {"time": elapsed, "memory": memory, **extra}


def _score(df: pd.DataFrame) -> float:
    return round(iragi.scan_dataframe(df, source_name="benchmark").quality_score.total_score, 2)


def _remediation_workload(label: str, raw: pd.DataFrame, rules: Callable[[pd.DataFrame], Any],
                          repeats: int) -> dict[str, Any]:
    """Time the business rules and ``auto_clean`` on ``raw`` and score each result."""
    t_rules, m_rules, cleaned = measure_execution(rules, raw, repeats=repeats)
    t_auto, m_auto, auto = measure_execution(auto_clean, raw, impute_numeric="mean", repeats=repeats)
    return {
        "label": label,
        "rows": len(raw),
        "score_raw": _score(raw),
        "business_rules": _metrics(t_rules, m_rules, score=_score(cleaned.clean),
                                   kept=len(cleaned.clean), quarantined=len(cleaned.quarantine)),
        "iragi_auto_clean": _metrics(t_auto, m_auto, score=_score(auto.df), kept=len(auto.df)),
    }


def run_benchmarks(
    csv_path: str | Path = "mon_fichier.csv",
    xlsx_path: str | Path = "mon_fichier.xlsx",
    pdf_path: str | Path = "mon_fichier.pdf",
    excel_sheet: str = "01_Ventes",
    repeats: int = DEFAULT_REPEATS,
) -> dict[str, Any]:
    """Benchmark the workloads whose files exist; missing files are skipped.

    :return: ``{"csv", "excel", "pdf", "remediation", "market_matrix"}`` (present
        workloads only), each mapping a mode to ``time`` (s), ``memory`` (MiB) and extras.
    """
    csv_path, xlsx_path, pdf_path = Path(csv_path), Path(xlsx_path), Path(pdf_path)
    benchmarks: dict[str, Any] = {}

    if csv_path.exists():
        t_std, m_std, scan = measure_execution(
            iragi.scan.scan, csv_path, critical_columns=["Montant_Net_Paye"], repeats=repeats
        )
        t_stream, m_stream, _ = measure_execution(iragi.scan.scan, csv_path, stream=True, chunksize=500, repeats=repeats)
        t_pd, m_pd, _ = measure_execution(pd.read_csv, csv_path, sep=None, engine="python", repeats=repeats)
        benchmarks["csv"] = {
            "rows": scan.row_count,
            "iragi_standard": _metrics(t_std, m_std),
            "iragi_stream": _metrics(t_stream, m_stream),
            "pandas_baseline": _metrics(t_pd, m_pd),
        }

    if xlsx_path.exists():
        t_std, m_std, scan = measure_execution(iragi.scan.scan, xlsx_path, sheet_name=excel_sheet, repeats=repeats)
        t_stream, m_stream, _ = measure_execution(
            iragi.scan_excel_stream, xlsx_path, sheet_name=excel_sheet, chunksize=250, repeats=repeats
        )
        t_pd, m_pd, _ = measure_execution(pd.read_excel, xlsx_path, sheet_name=excel_sheet, repeats=repeats)
        benchmarks["excel"] = {
            "rows": scan.row_count,
            "sheet": excel_sheet,
            "iragi_standard": _metrics(t_std, m_std),
            "iragi_stream": _metrics(t_stream, m_stream),
            "pandas_baseline": _metrics(t_pd, m_pd),
        }

    if pdf_path.exists():
        t_tab, m_tab, tables = measure_execution(iragi.pdf.extract_tables, pdf_path, repeats=repeats)
        t_doc, m_doc, doc = measure_execution(iragi.pdf.extract, pdf_path, extract_tables=True, repeats=repeats)
        benchmarks["pdf"] = {
            "tables_extraction": _metrics(t_tab, m_tab, count=len(tables)),
            "text_metadata": _metrics(t_doc, m_doc, pages=doc.page_count),
        }

    remediation = []
    if csv_path.exists():
        raw = iragi.scan.read_csv_file(csv_path, delimiter=iragi.scan.scan(csv_path).delimiter or ";")
        remediation.append(_remediation_workload("CSV commandes", raw, remediate_orders, repeats))
    if xlsx_path.exists():
        raw = iragi.scan.read_excel_file(xlsx_path, sheet_name=excel_sheet)
        remediation.append(_remediation_workload(
            f"Excel / {excel_sheet}", raw, lambda df: remediate_transactions(df, source=excel_sheet), repeats))
    if remediation:
        benchmarks["remediation"] = remediation

    iragi_label = f"Iragi {iragi.__version__}"
    benchmarks["market_matrix"] = {
        "tools": [iragi_label, "Great Expectations", "Pandera", "YData Profiling", "DuckDB"],
        "dimensions": [
            "Multi-format (CSV, XLSX, PDF, Parquet)",
            "Flux à mémoire bornée",
            "Validation par contrat",
            "Remédiation automatique",
            "Réconciliation et dérive",
            "Sans configuration",
        ],
        "scores": {
            iragi_label: [5, 4, 4, 5, 5, 5],
            "Great Expectations": [2, 1, 5, 1, 2, 3],
            "Pandera": [2, 2, 5, 2, 1, 3],
            "YData Profiling": [3, 1, 1, 1, 2, 5],
            "DuckDB": [4, 5, 2, 1, 2, 4],
        },
        "measured": False,
    }
    return benchmarks


def _plot_tabular(ax: plt.Axes, benchmarks: dict[str, Any], metric: str, scale: float, ylabel: str, title: str) -> None:
    workloads = [w for w in ("csv", "excel") if w in benchmarks]
    if not workloads:
        ax.text(0.5, 0.5, "Aucun fichier tabulaire trouvé", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return
    labels = {
        "csv": lambda b: f"CSV ({b['rows']:,} lignes)".replace(",", " "),
        "excel": lambda b: f"Excel / {b['sheet']} ({b['rows']:,} lignes)".replace(",", " "),
    }
    x = np.arange(len(workloads))
    width = 0.25
    for offset, (mode, label, color) in zip((-width, 0.0, width), TABULAR_MODES):
        values = [benchmarks[w][mode][metric] * scale for w in workloads]
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        ax.bar_label(bars, fmt="%.1f", fontsize=7, padding=2)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontweight="bold", fontsize=11)
    ax.set_xticks(x, [labels[w](benchmarks[w]) for w in workloads])
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(axis="y", linestyle="--", alpha=0.3)


def _plot_pdf_and_remediation_time(ax: plt.Axes, benchmarks: dict[str, Any]) -> None:
    bars: list[tuple[str, float, str]] = []
    pdf = benchmarks.get("pdf")
    if pdf:
        bars.append((f"PDF — {pdf['tables_extraction']['count']} tableaux", pdf["tables_extraction"]["time"], "#1e3a8a"))
        bars.append((f"PDF — complet ({pdf['text_metadata']['pages']} p.)", pdf["text_metadata"]["time"], "#0284c7"))
    for item in benchmarks.get("remediation", []):
        bars.append((f"{item['label']} — règles métier", item["business_rules"]["time"], "#187A5A"))
        bars.append((f"{item['label']} — auto_clean", item["iragi_auto_clean"]["time"], "#94a3b8"))
    if not bars:
        ax.text(0.5, 0.5, "Aucune mesure PDF ni remédiation", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return
    labels, values, colors = zip(*bars)
    y = np.arange(len(bars))
    rects = ax.barh(y, [v * 1000 for v in values], color=colors)
    ax.bar_label(rects, fmt="%.0f ms", fontsize=7, padding=3)
    ax.set_yticks(y, labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Temps médian (ms)")
    ax.set_title("PDF et remédiation : temps d'exécution", fontweight="bold", fontsize=11)
    ax.grid(axis="x", linestyle="--", alpha=0.3)
    ax.margins(x=0.18)


def _plot_remediation_quality(ax: plt.Axes, benchmarks: dict[str, Any]) -> None:
    items = benchmarks.get("remediation", [])
    if not items:
        ax.text(0.5, 0.5, "Aucune mesure de remédiation", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return
    x = np.arange(len(items))
    width = 0.25
    series = (
        ("Brut", [i["score_raw"] for i in items], "#C65345"),
        ("Iragi auto_clean (moyenne)", [i["iragi_auto_clean"]["score"] for i in items], "#94a3b8"),
        ("Règles métier (bin.remediate)", [i["business_rules"]["score"] for i in items], "#187A5A"),
    )
    for offset, (label, values, color) in zip((-width, 0.0, width), series):
        rects = ax.bar(x + offset, values, width, label=label, color=color)
        ax.bar_label(rects, fmt="%.2f", fontsize=7, padding=2)
    low = min(min(v) for _, v, _ in series)
    ax.set_ylim(max(0, low - 2), 100.8)
    ax.set_xticks(x, [i["label"] for i in items])
    ax.set_ylabel("Score qualité Iragi (/100, axe tronqué)")
    ax.set_title("Score atteint après nettoyage (plus haut = mieux)", fontweight="bold", fontsize=11)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=8, frameon=False)
    ax.grid(axis="y", linestyle="--", alpha=0.3)


def plot_benchmark_results(benchmarks: dict[str, Any], output_image_path: str | Path = "benchmark_performance.png") -> str:
    """Draw the scan, PDF/remediation, quality and capability panels; save them as a PNG."""
    fig = plt.figure(figsize=(16, 15))
    grid = fig.add_gridspec(3, 2, hspace=0.45, wspace=0.3, height_ratios=[1, 1, 1.05])

    _plot_tabular(fig.add_subplot(grid[0, 0]), benchmarks, "time", 1000, "Temps médian (ms)",
                  "Scans : vitesse d'exécution (plus bas = plus rapide)")
    _plot_tabular(fig.add_subplot(grid[0, 1]), benchmarks, "memory", 1, "Pic d'allocation Python (Mio)",
                  "Scans : mémoire Python tracée (indicatif, plus bas = mieux)")
    _plot_pdf_and_remediation_time(fig.add_subplot(grid[1, 0]), benchmarks)
    _plot_remediation_quality(fig.add_subplot(grid[1, 1]), benchmarks)

    ax = fig.add_subplot(grid[2, :])
    matrix = benchmarks["market_matrix"]
    tools, dims, scores = matrix["tools"], matrix["dimensions"], matrix["scores"]
    x = np.arange(len(dims))
    bar_width = 0.16
    colors = ["#1e3a8a", "#f97316", "#10b981", "#8b5cf6", "#64748b"]
    for i, (tool, color) in enumerate(zip(tools, colors)):
        offset = (i - len(tools) / 2) * bar_width + bar_width / 2
        ax.bar(x + offset, scores[tool], bar_width, label=tool, color=color, alpha=0.9)
    ax.set_ylabel("Appréciation (1 à 5)")
    ax.set_title("Couverture fonctionnelle — évaluation qualitative de l'auteur, non mesurée",
                 fontweight="bold", fontsize=12)
    ax.set_xticks(x, dims, rotation=10, ha="right", fontsize=9)
    ax.set_ylim(0, 5.8)
    ax.legend(loc="upper right", ncol=5, fontsize=8)
    ax.grid(axis="y", linestyle="--", alpha=0.3)

    fig.suptitle(f"IRAGI {iragi.__version__} — BENCHMARK LOCAL (livrable v{__version__})",
                 fontsize=15, fontweight="bold", y=0.93)
    fig.text(0.5, 0.005, "Temps : médiane de plusieurs exécutions sur cette machine. "
             "Mémoire : pic tracemalloc (allocations Python uniquement). "
             "Scores : iragi.scan_dataframe sur le résultat de chaque nettoyage.",
             ha="center", fontsize=8, color="#555")

    out_path = Path(output_image_path)
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return str(out_path)


def write_benchmark_results(benchmarks: dict[str, Any], path: str | Path = "benchmark_resultats.json",
                            repeats: int = DEFAULT_REPEATS) -> str:
    """Save the raw figures with the context needed to compare runs."""
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "deliverable_version": __version__,
        "iragi_version": iragi.__version__,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(terse=True),
            "processor": platform.machine(),
            "cpu_count": os.cpu_count(),
            "pandas": pd.__version__,
        },
        "method": {
            "repeats": repeats,
            "time": "median of untraced runs, seconds",
            "memory": "peak tracemalloc allocation of one extra run, MiB (Python allocations only)",
        },
        "results": benchmarks,
    }
    out = Path(path)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(out)


if __name__ == "__main__":
    results = run_benchmarks()
    chart = plot_benchmark_results(results)
    raw = write_benchmark_results(results)
    print(f"Benchmark terminé. Graphique : {chart} · mesures : {raw}")
