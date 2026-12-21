"""Local performance benchmark of Iragi on the audit's CSV, Excel and PDF files.

Each workload is timed several times without tracing (the median is kept),
then run once more under ``tracemalloc`` for its peak Python allocation.
``tracemalloc`` only sees memory allocated through Python, not native buffers,
so the memory figures are indicative.

The capability grid drawn at the bottom is a qualitative, author-assigned
assessment (1 to 5). It is not measured and is labelled as such on the chart.

Example:
    $ .venv/bin/python -m bin.benchmark_performance
"""

from __future__ import annotations

import statistics
import time
import tracemalloc
from pathlib import Path
from typing import Any, Callable

import iragi
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be chosen first)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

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


def run_benchmarks(
    csv_path: str | Path = "mon_fichier.csv",
    xlsx_path: str | Path = "mon_fichier.xlsx",
    pdf_path: str | Path = "mon_fichier.pdf",
    excel_sheet: str = "01_Ventes",
    repeats: int = DEFAULT_REPEATS,
) -> dict[str, Any]:
    """Benchmark the workloads whose files exist; missing files are skipped.

    :return: ``{"csv": {...}, "excel": {...}, "pdf": {...}, "market_matrix": {...}}``,
        each workload mapping a mode to ``time`` (s), ``memory`` (MiB) and extras.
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


def plot_benchmark_results(benchmarks: dict[str, Any], output_image_path: str | Path = "benchmark_performance.png") -> str:
    """Draw the timing, memory and capability panels and save them as a PNG."""
    fig = plt.figure(figsize=(16, 10))
    grid = fig.add_gridspec(2, 2, hspace=0.4, wspace=0.25)

    _plot_tabular(fig.add_subplot(grid[0, 0]), benchmarks, "time", 1000, "Temps médian (ms)",
                  "Vitesse d'exécution (plus bas = plus rapide)")
    _plot_tabular(fig.add_subplot(grid[0, 1]), benchmarks, "memory", 1, "Pic d'allocation Python (Mio)",
                  "Mémoire Python tracée (indicatif, plus bas = mieux)")

    ax = fig.add_subplot(grid[1, :])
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

    fig.suptitle(f"IRAGI {iragi.__version__} — BENCHMARK LOCAL", fontsize=15, fontweight="bold", y=0.98)
    fig.text(0.5, 0.01, "Temps : médiane de plusieurs exécutions sur cette machine. "
             "Mémoire : pic tracemalloc (allocations Python uniquement).",
             ha="center", fontsize=8, color="#555")

    out_path = Path(output_image_path)
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return str(out_path)


if __name__ == "__main__":
    chart = plot_benchmark_results(run_benchmarks())
    print(f"Benchmark terminé. Graphique exporté : {chart}")
