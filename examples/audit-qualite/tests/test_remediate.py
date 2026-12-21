"""Tests for bin.remediate: parsing, reconstruction, quarantine and summary formulas."""

import unittest

import pandas as pd

from bin.build_html_report import build_rows
from bin.remediate import (
    STATUS_REPAIRED,
    evaluate_summary,
    parse_number,
    remediate_orders,
    remediate_transactions,
)


def _order(**overrides):
    row = {
        "ID_Commande": "CMD-1", "Horodatage": "2026-03-01 00:00:00", "Ville_Livraison": "Goma",
        "Mode_Paiement": "M-Pesa", "Article": "Tablette", "Prix_Unitaire": "466.86", "Unites": "7",
        "Remise_Pct": "0.1", "Frais_Livraison": 18.88, "Montant_Net_Paye": "2960.1", "Controle_Qualite": "OK",
    }
    row.update(overrides)
    return row


def _transaction(**overrides):
    row = {
        "ID_Transaction": "TRX-1", "Date": "2026-01-01 00:00", "Departement": "Ventes", "Montant_HT": "4665.48",
        "Quantite": 23.0, "Taux_TVA": "0.05", "Total_TTC": "4898.75", "Statut_Audit": "VALIDE",
    }
    row.update(overrides)
    return row


class ParseNumberTests(unittest.TestCase):
    def test_plain_and_formatted_numbers(self):
        self.assertEqual(parse_number("12.5"), (12.5, False))
        self.assertEqual(parse_number(7), (7.0, False))
        self.assertEqual(parse_number("34,16 CDF"), (34.16, True))
        self.assertEqual(parse_number("966,79 USD"), (966.79, True))

    def test_error_tokens_and_sentinels_are_unknown(self):
        for value in ("#REF!", "#NOM?", "INCONNU", "N/A_ERR", "150%_ERR", None, float("nan"), -999, -9999, 9.99e15):
            self.assertIsNone(parse_number(value)[0], value)


class OrdersTests(unittest.TestCase):
    def test_valid_row_is_kept_untouched(self):
        result = remediate_orders(pd.DataFrame([_order()]))
        self.assertEqual(len(result.clean), 1)
        self.assertEqual(result.corrections, [])
        self.assertEqual(result.clean.loc[0, "Controle_Qualite"], "OK")

    def test_single_unknown_amount_is_recomputed(self):
        result = remediate_orders(pd.DataFrame([_order(Montant_Net_Paye="#REF!", Controle_Qualite="ANOMALIE")]))
        self.assertAlmostEqual(result.clean.loc[0, "Montant_Net_Paye"], 2960.1)
        self.assertEqual(result.clean.loc[0, "Controle_Qualite"], STATUS_REPAIRED)
        self.assertEqual(result.corrections[0].column, "Montant_Net_Paye")

    def test_single_unknown_quantity_is_solved_from_the_amount(self):
        result = remediate_orders(pd.DataFrame([_order(Unites="INCONNU")]))
        self.assertEqual(result.clean.loc[0, "Unites"], 7)

    def test_single_unknown_rate_is_snapped_to_the_known_set(self):
        result = remediate_orders(pd.DataFrame([_order(Remise_Pct="150%_ERR")]))
        self.assertAlmostEqual(result.clean.loc[0, "Remise_Pct"], 0.10)

    def test_inconsistent_amount_is_recomputed(self):
        result = remediate_orders(pd.DataFrame([_order(Montant_Net_Paye="-1250.4")]))
        self.assertAlmostEqual(result.clean.loc[0, "Montant_Net_Paye"], 2960.1)

    def test_formatted_price_is_normalized(self):
        result = remediate_orders(pd.DataFrame([_order(Prix_Unitaire="466,86 CDF")]))
        self.assertAlmostEqual(result.clean.loc[0, "Prix_Unitaire"], 466.86)
        self.assertEqual(result.corrections[0].rule, "format normalisé (virgule décimale, devise)")

    def test_two_unknowns_go_to_quarantine(self):
        result = remediate_orders(pd.DataFrame([_order(Unites="-999", Montant_Net_Paye="#NOM?")]))
        self.assertTrue(result.clean.empty)
        self.assertEqual(len(result.quarantine), 1)
        self.assertIn("2 termes inconnus", result.quarantine.loc[0, "Motif_Quarantaine"])

    def test_implausible_reconstruction_goes_to_quarantine(self):
        # A non-integer quantity cannot be the solution.
        result = remediate_orders(pd.DataFrame([_order(Unites="INCONNU", Montant_Net_Paye="3000")]))
        self.assertEqual(len(result.quarantine), 1)


class TransactionsTests(unittest.TestCase):
    def test_vat_rate_is_reconstructed(self):
        result = remediate_transactions(pd.DataFrame([_transaction(Taux_TVA="#VALEUR!")]), source="s")
        self.assertAlmostEqual(result.clean.loc[0, "Taux_TVA"], 0.05)

    def test_amount_with_currency_is_normalized(self):
        result = remediate_transactions(pd.DataFrame([_transaction(Montant_HT="4665,48 USD")]), source="s")
        self.assertAlmostEqual(result.clean.loc[0, "Montant_HT"], 4665.48)

    def test_unknown_quantity_is_not_invented(self):
        result = remediate_transactions(pd.DataFrame([_transaction(Quantite=-9999.0)]), source="s")
        self.assertTrue(result.clean.empty)
        self.assertIn("Quantite", result.quarantine.loc[0, "Motif_Quarantaine"])

    def test_every_kept_row_satisfies_the_formula(self):
        rows = [_transaction(), _transaction(ID_Transaction="TRX-2", Total_TTC="ERREUR_SAISIE"),
                _transaction(ID_Transaction="TRX-3", Montant_HT="N/A_ERR")]
        clean = remediate_transactions(pd.DataFrame(rows), source="s").clean
        self.assertEqual(len(clean), 3)
        gap = (clean["Montant_HT"] * (1 + clean["Taux_TVA"])).round(2) - clean["Total_TTC"]
        self.assertTrue((gap.abs() <= 0.011).all())


class SummaryTests(unittest.TestCase):
    def test_summary_formulas_are_evaluated(self):
        sheets = {"01_Ventes": pd.DataFrame({"ID": ["a", "b", "c", "d"],
                                             "Statut_Audit": ["VALIDE", "ERREUR", "VALIDE", "VALIDE"]})}
        summary = evaluate_summary(sheets)
        first, total = summary.iloc[0], summary.iloc[-1]
        self.assertEqual((first["Total Lignes"], first["Lignes avec Erreurs"], first["Lignes Valides"]), (4, 1, 3))
        self.assertEqual(first["Taux d'Anomalie (%)"], 25.0)
        self.assertEqual(total["Onglet / Département"], "TOTAL GLOBAL")
        self.assertFalse(summary.isna().any().any())


class ReportMergeTests(unittest.TestCase):
    def test_rows_carry_the_score_after_remediation(self):
        audit = {"files": [{"file_name": "mon_fichier.csv", "file_type": "csv", "success": True,
                            "quality_score": 98.0, "counts": {}},
                           {"file_name": "mon_fichier.pdf", "file_type": "pdf", "success": True,
                            "quality_score": 97.0, "counts": {}}]}
        remediation = {"sources": {"mon_fichier.csv": {"score_after": 99.7, "quarantined": 3, "corrections": 5}}}
        csv_row, pdf_row = build_rows(audit, remediation)
        self.assertEqual((csv_row["score_apres"], csv_row["quarantaine"], csv_row["corrections"]), (99.7, 3, 5))
        self.assertIsNone(pdf_row["score_apres"])
        self.assertEqual(pdf_row["statut_apres"], "Inchangé")


if __name__ == "__main__":
    unittest.main()
