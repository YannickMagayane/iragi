"""Tests for the benchmark helpers, the visual report helpers and the notebook builder."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import nbformat

from bin import IRAGI_VERSION, __version__
import json

from bin.benchmark_performance import (
    measure_execution,
    plot_benchmark_results,
    run_benchmarks,
    write_benchmark_results,
    write_svg_charts,
)
from bin.benchmark_performance import _nice_ceiling
from bin.build_notebook import build_notebook
from bin.build_visual_report import _column_missing, _plural, _sheet_label


class MeasureExecutionTests(unittest.TestCase):
    def test_returns_result_and_non_negative_metrics(self):
        elapsed, memory, result = measure_execution(sum, [1, 2, 3], repeats=2)
        self.assertEqual(result, 6)
        self.assertGreaterEqual(elapsed, 0.0)
        self.assertGreaterEqual(memory, 0.0)

    def test_tracing_is_stopped_when_the_function_raises(self):
        import tracemalloc

        def boom():
            raise ValueError("boom")

        with self.assertRaises(ValueError):
            measure_execution(boom)
        self.assertFalse(tracemalloc.is_tracing())


class BenchmarkWithoutFilesTests(unittest.TestCase):
    def test_missing_files_are_skipped_and_the_chart_still_renders(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = run_benchmarks(Path(tmp, "a.csv"), Path(tmp, "b.xlsx"), Path(tmp, "c.pdf"), repeats=1)
            self.assertEqual(set(results), {"market_matrix"})
            self.assertFalse(results["market_matrix"]["measured"])
            image = plot_benchmark_results(results, Path(tmp, "bench.png"))
            self.assertTrue(Path(image).stat().st_size > 0)

    def test_remediation_workload_compares_rules_and_auto_clean(self):
        header = "ID_Commande;Horodatage;Ville_Livraison;Mode_Paiement;Article;Prix_Unitaire;Unites;Remise_Pct;Frais_Livraison;Montant_Net_Paye;Controle_Qualite"
        lines = [header] + [
            f"CMD-{i};2026-03-01 00:00:00;Goma;M-Pesa;Tablette;100;{i};0.1;5.0;{round(100 * i * 0.9 + 5, 2)};OK"
            for i in range(1, 21)
        ] + ["CMD-99;2026-03-01 00:00:00;Goma;M-Pesa;Tablette;100;3;0.1;5.0;#REF!;ANOMALIE"]
        with tempfile.TemporaryDirectory() as tmp:
            csv = Path(tmp, "orders.csv")
            csv.write_text("\n".join(lines), encoding="utf-8")
            results = run_benchmarks(csv, Path(tmp, "b.xlsx"), Path(tmp, "c.pdf"), repeats=1)
            (item,) = results["remediation"]
            self.assertEqual(item["rows"], 21)
            self.assertEqual(item["business_rules"]["kept"], 21)
            self.assertGreaterEqual(item["business_rules"]["score"], item["score_raw"])
            self.assertIn("score", item["iragi_auto_clean"])

    def test_svg_charts_are_valid_and_accessible(self):
        import xml.dom.minidom

        benchmarks = {
            "csv": {"rows": 10, **{m: {"time": 0.05, "memory": 1.0}
                                   for m in ("iragi_standard", "iragi_stream", "pandas_baseline")}},
            "remediation": [{"label": "T", "rows": 10, "score_raw": 97.5,
                             "iragi_auto_clean": {"time": 0.01, "memory": 1.0, "score": 97.4},
                             "business_rules": {"time": 0.3, "memory": 1.0, "score": 100.0}}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_svg_charts(benchmarks, tmp)
            self.assertEqual([Path(p).name for p in paths],
                             ["benchmark_scans.svg", "benchmark_pdf_remediation.svg", "benchmark_scores.svg"])
            for path in paths:
                svg = xml.dom.minidom.parse(path).documentElement
                self.assertEqual(svg.getAttribute("role"), "img")
                self.assertTrue(svg.getElementsByTagName("title"))
                self.assertTrue(svg.getElementsByTagName("desc"))
            self.assertEqual(write_svg_charts({"market_matrix": {}}, Path(tmp, "vide")), [])

    def test_nice_ceiling(self):
        self.assertEqual(_nice_ceiling(370), 500)
        self.assertEqual(_nice_ceiling(1362), 2000)
        self.assertEqual(_nice_ceiling(185), 200)
        self.assertEqual(_nice_ceiling(0), 1.0)

    def test_results_are_saved_with_their_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_benchmark_results({"market_matrix": {}}, Path(tmp, "bench.json"), repeats=2)
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            self.assertEqual(payload["method"]["repeats"], 2)
            self.assertEqual(payload["deliverable_version"], __version__)
            self.assertIn("python", payload["environment"])


class VisualReportHelperTests(unittest.TestCase):
    def test_french_plural(self):
        self.assertEqual(_plural(0, "clé commune", "clés communes"), "0 clé commune")
        self.assertEqual(_plural(1, "clé commune", "clés communes"), "1 clé commune")
        self.assertEqual(_plural(3000, "clé", "clés"), "3 000 clés")

    def test_sheet_label(self):
        excel = SimpleNamespace(file_type="excel", file_path="x.xlsx [Sheet: 03_Finance]")
        self.assertEqual(_sheet_label(excel), "Excel / 03_Finance")
        self.assertEqual(_sheet_label(SimpleNamespace(file_type="pdf", file_path="x.pdf")), "PDF / recueil")

    def test_column_missing(self):
        scan = SimpleNamespace(column_profiles=[SimpleNamespace(name="Montant_Net_Paye", missing_count=83)])
        self.assertEqual(_column_missing(scan, "Montant_Net_Paye"), 83)
        self.assertIsNone(_column_missing(scan, "Absente"))


class NotebookBuilderTests(unittest.TestCase):
    def test_notebook_is_valid_and_versions_are_rendered(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = build_notebook(str(Path(tmp, "nb.ipynb")))
            nb = nbformat.read(path, as_version=4)
            nbformat.validate(nb)
            text = "\n".join(cell.source for cell in nb.cells)
            self.assertNotIn("{{", text.replace("{{exc}}", ""))
            self.assertIn(f'iragi[all]=={IRAGI_VERSION}', text)
            self.assertIn(f"Livrable v{__version__}", text)
            self.assertNotIn("cdn.tailwindcss.com", text)
            for cell in nb.cells:
                if cell.cell_type == "code":
                    python_only = "\n".join(line for line in cell.source.splitlines() if not line.startswith("%"))
                    compile(python_only, "<cell>", "exec")


if __name__ == "__main__":
    unittest.main()
