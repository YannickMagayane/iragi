"""Tests for the benchmark helpers, the visual report helpers and the notebook builder."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import nbformat

from bin import IRAGI_VERSION, __version__
from bin.benchmark_performance import measure_execution, plot_benchmark_results, run_benchmarks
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
