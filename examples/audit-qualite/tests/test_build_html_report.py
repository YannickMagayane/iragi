"""Tests for bin.build_html_report: row building, statuses, counts and HTML safety."""

import json
import tempfile
import unittest
from pathlib import Path

from bin import ACCEPTANCE_THRESHOLD, __version__
from bin.build_html_report import (
    STATUS_ACCEPTED,
    STATUS_ERROR,
    STATUS_REJECTED,
    build_html,
    build_reports,
    build_rows,
    entry_counts,
    main,
    summarize,
)


def _entry(**overrides):
    entry = {
        "file_name": "mon_fichier.csv",
        "file_type": "csv",
        "success": True,
        "error": None,
        "quality_score": 98.63,
        "status": "Accepted",
        "issues": ["207 nulls", "139 outliers"],
        "recommendations": [],
    }
    entry.update(overrides)
    return entry


class EntryCountsTests(unittest.TestCase):
    def test_structured_counts_win_over_text_issues(self):
        entry = _entry(counts={"missing_values": 5, "outliers": 2}, issues=["999 nulls"])
        self.assertEqual(entry_counts(entry), {"missing_values": 5, "duplicate_rows": 0, "outliers": 2, "invalid_dates": 0})

    def test_legacy_issues_are_summed_not_deduplicated(self):
        # The v0.6.4 PDF export listed one "N outliers" item per table.
        entry = _entry(issues=["3 outliers", "1 outliers", "1 outliers", "2 outliers"])
        self.assertEqual(entry_counts(entry)["outliers"], 7)

    def test_french_legacy_labels_are_parsed(self):
        entry = _entry(issues=["4 doublons", "2 dates invalides"])
        counts = entry_counts(entry)
        self.assertEqual((counts["duplicate_rows"], counts["invalid_dates"]), (4, 2))


class BuildRowsTests(unittest.TestCase):
    def test_sheet_name_is_split_from_file_name(self):
        rows = build_rows({"files": [_entry(file_name="data/mon_fichier.xlsx [Sheet: 01_Ventes]", file_type="excel")]})
        self.assertEqual(rows[0]["fichier"], "mon_fichier.xlsx")
        self.assertEqual(rows[0]["onglet"], "01_Ventes")
        self.assertEqual(rows[0]["source"], "mon_fichier.xlsx · 01_Ventes")
        self.assertEqual(rows[0]["format"], "EXCEL")

    def test_status_follows_the_threshold(self):
        rows = build_rows({"files": [
            _entry(quality_score=ACCEPTANCE_THRESHOLD),
            _entry(quality_score=ACCEPTANCE_THRESHOLD - 0.01),
        ]})
        self.assertEqual([r["statut"] for r in rows], [STATUS_ACCEPTED, STATUS_REJECTED])

    def test_failed_audit_is_an_error_without_score(self):
        rows = build_rows({"files": [_entry(success=False, error="fichier corrompu", quality_score=0.0)]})
        self.assertEqual(rows[0]["statut"], STATUS_ERROR)
        self.assertIsNone(rows[0]["score"])
        self.assertIn("fichier corrompu", rows[0]["recommandations"])

    def test_clean_source_gets_a_no_action_recommendation(self):
        rows = build_rows({"files": [_entry(issues=[])]})
        self.assertEqual(rows[0]["recommandations"], "Aucune action de nettoyage requise.")


class SummaryAndHtmlTests(unittest.TestCase):
    def setUp(self):
        self.audit = {
            "iragi_version": "0.6.4",
            "audit_timestamp": "2026-11-17T12:29:51",
            "files": [
                _entry(),
                _entry(file_name="x.xlsx [Sheet: <script>alert(1)</script>]", file_type="excel", quality_score=70.0),
            ],
        }
        self.rows = build_rows(self.audit)

    def test_summary_totals(self):
        summary = summarize(self.rows)
        self.assertEqual((summary["accepted"], summary["total"]), (1, 2))
        self.assertEqual(summary["missing"], 414)
        self.assertAlmostEqual(summary["mean_score"], (98.63 + 70.0) / 2)

    def test_html_escapes_data_and_carries_versions(self):
        page = build_html(self.rows, self.audit)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn(f"Livrable v{__version__}", page)
        self.assertIn("moteur Iragi 0.6.4", page)
        self.assertNotIn("cdn.", page)  # self-contained: no external resource

    def test_build_reports_writes_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp, "audit.json")
            source.write_text(json.dumps(self.audit), encoding="utf-8")
            rows_path, html_path = Path(tmp, "rows.json"), Path(tmp, "report.html")
            build_reports(source, rows_path, html_path)
            payload = json.loads(rows_path.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["rows"]), 2)
            self.assertTrue(html_path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>"))

    def test_main_reports_a_missing_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(main([str(Path(tmp, "absent.json"))]), 1)


if __name__ == "__main__":
    unittest.main()
