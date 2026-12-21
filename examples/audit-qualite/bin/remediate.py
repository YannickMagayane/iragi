"""Rule-based remediation of the audit sources into cleaned copies.

The original files are never modified. For each source the module writes a
cleaned copy, a quarantine of the rows it could not repair, and a journal of
every value it changed, with the rule that justified the change.

Rules (no value is invented):

1. **Format normalization** — ``"34,16 CDF"`` or ``"966,79 USD"`` becomes ``34.16``.
2. **Error tokens** — spreadsheet errors (``#REF!``, ``#NOM?``…), placeholders
   (``INCONNU``, ``N/A_ERR``…) and sentinel values (``-999``, ``9.99e15``…) are
   treated as unknown.
3. **Reconstruction by business identity** — the files obey exact formulas:

   * orders (CSV): ``Montant_Net_Paye = Prix_Unitaire × Unites × (1 − Remise_Pct) + Frais_Livraison``
   * transactions (Excel): ``Total_TTC = Montant_HT × (1 + Taux_TVA)``

   When exactly one term of the formula is unknown, it is solved for, then the
   row is kept only if it satisfies the formula to the cent and the solved value
   is plausible (positive, integer quantity, rate from the known set).
4. **Quarantine** — a row with two or more unknown terms, or an unknown field
   that no formula determines, is moved to the quarantine with its reason.
5. **Summary sheet** — ``Synthese_Audit`` holds formulas whose values were never
   computed; they are evaluated on the original sheets and written as values.

Example:
    $ .venv/bin/python -m bin.remediate
"""

from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import iragi
import pandas as pd

from bin import ACCEPTANCE_THRESHOLD, __version__

ORDERS_RATES = (0.0, 0.05, 0.10, 0.15)
VAT_RATES = (0.05, 0.16, 0.20)
CENT = 0.011  # tolerance for amounts rounded to the cent
SENTINEL_ABS = 1e9  # amounts beyond this are placeholders, not real values
SENTINEL_CODES = {-999.0, -9999.0}
STATUS_REPAIRED = "CORRIGE"

OUTPUT_DIR = Path("donnees_nettoyees")
REPORT_PATH = Path("rapport_remediation.json")
SUMMARY_SHEET = "Synthese_Audit"

_NUMBER_WITH_UNIT = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(?:CDF|USD|EUR|\$|€)?\s*$", re.IGNORECASE)


@dataclass
class Correction:
    """One changed cell, with the rule that justified it."""

    source: str
    row_id: str
    column: str
    before: Any
    after: Any
    rule: str


@dataclass
class RemediationResult:
    """Cleaned rows, quarantined rows (with a ``Motif_Quarantaine`` column) and the journal."""

    clean: pd.DataFrame
    quarantine: pd.DataFrame
    corrections: list[Correction] = field(default_factory=list)


def parse_number(value: Any) -> tuple[float | None, bool]:
    """Read a cell as a number.

    :return: ``(number, reformatted)``; ``number`` is ``None`` for empty cells,
        error tokens and sentinels; ``reformatted`` is true when the text needed
        normalizing (decimal comma, currency suffix).
    """
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None, False
    if isinstance(value, (int, float)):
        number, reformatted = float(value), False
    else:
        text = str(value).strip()
        match = _NUMBER_WITH_UNIT.match(text)
        if not match:
            return None, False
        number = float(match.group(1).replace(",", "."))
        reformatted = match.group(0).strip() != match.group(1) or "," in match.group(1)
    if number in SENTINEL_CODES or abs(number) >= SENTINEL_ABS:
        return None, False
    return number, reformatted


def _snap(value: float, allowed: tuple[float, ...], tolerance: float = 5e-4) -> float | None:
    best = min(allowed, key=lambda a: abs(a - value))
    return best if abs(best - value) <= tolerance else None


def _as_quantity(value: float | None) -> float | None:
    """A quantity must be a positive whole number."""
    if value is None or value < 1:
        return None
    rounded = round(value)
    return float(rounded) if abs(rounded - value) <= 0.01 else None


@dataclass
class _Term:
    """One term of a business formula: its parsed value and how to validate it."""

    column: str
    validate: Callable[[float | None], float | None]
    value: float | None = None
    reformatted: bool = False


def _remediate_rows(
    df: pd.DataFrame,
    *,
    source: str,
    id_column: str,
    status_column: str,
    terms: list[str],
    validators: dict[str, Callable[[float | None], float | None]],
    formula: Callable[[dict[str, float]], float],
    solvers: dict[str, Callable[[dict[str, float]], float]],
    result_column: str,
    money_columns: set[str],
    extra_required: dict[str, Callable[[float | None], float | None]] | None = None,
) -> RemediationResult:
    """Apply rules 1–4 to every row of a table governed by one formula."""
    clean_rows, quarantine_rows, journal = [], [], []
    for _, row in df.iterrows():
        row = row.copy()
        row_id = str(row[id_column])
        parsed: dict[str, _Term] = {}
        for column in terms + list((extra_required or {}).keys()):
            validate = validators.get(column) or (extra_required or {})[column]
            number, reformatted = parse_number(row[column])
            parsed[column] = _Term(column, validate, validate(number), reformatted)

        unknown_extra = [c for c in (extra_required or {}) if parsed[c].value is None]
        inputs = {c: parsed[c].value for c in terms if c != result_column}
        result = parsed[result_column].value
        if result is not None and all(v is not None for v in inputs.values()):
            if abs(formula(inputs) - result) > CENT:
                result = None  # inconsistent amount: recompute it from its inputs
        values = {**inputs, result_column: result}
        unknown = [c for c, v in values.items() if v is None]

        reason = None
        if unknown_extra:
            reason = f"{', '.join(unknown_extra)} inconnu(e) et non reconstructible"
        elif len(unknown) > 1:
            reason = f"{len(unknown)} termes inconnus ({', '.join(unknown)})"
        elif len(unknown) == 1:
            missing = unknown[0]
            known = {c: v for c, v in values.items() if v is not None}
            try:
                solved = formula(known) if missing == result_column else solvers[missing](known)
            except ZeroDivisionError:
                solved = None
            if solved is not None and missing in money_columns:
                solved = round(solved, 2)
            solved = parsed[missing].validate(solved)
            if solved is None:
                reason = f"valeur reconstruite de {missing} non plausible"
            else:
                values[missing] = solved
                if abs(formula({c: values[c] for c in inputs}) - values[result_column]) > CENT:
                    reason = f"{missing} reconstruit ne vérifie pas la formule"

        if reason:
            row["Motif_Quarantaine"] = reason
            quarantine_rows.append(row)
            continue

        changed = False
        for column in terms + list((extra_required or {}).keys()):
            new_value = values.get(column, parsed[column].value)
            old_value = row[column]
            old_number, _ = parse_number(old_value)
            if old_number is not None and not parsed[column].reformatted and abs(old_number - new_value) < 1e-9:
                continue
            if column in unknown and parsed[column].value is None:
                rule = "reconstruit par la formule métier (valeur absente ou invalide)"
            elif column in unknown:
                rule = "recalculé : montant incohérent avec ses termes"
            elif parsed[column].reformatted:
                rule = "format normalisé (virgule décimale, devise)"
            else:
                rule = "valeur normalisée"
            journal.append(Correction(source, row_id, column, old_value, new_value, rule))
            row[column] = new_value
            changed = True
        for column in terms + list((extra_required or {}).keys()):
            row[column] = values.get(column, parsed[column].value)
        if changed:
            row[status_column] = STATUS_REPAIRED
        clean_rows.append(row)

    clean = pd.DataFrame(clean_rows, columns=df.columns).reset_index(drop=True)
    for column in terms + list((extra_required or {}).keys()):
        clean[column] = pd.to_numeric(clean[column])
    quarantine = pd.DataFrame(quarantine_rows, columns=[*df.columns, "Motif_Quarantaine"]).reset_index(drop=True)
    return RemediationResult(clean, quarantine, journal)


def _positive(value: float | None) -> float | None:
    return value if value is not None and value > 0 else None


def _non_negative(value: float | None) -> float | None:
    return value if value is not None and value >= 0 else None


def remediate_orders(df: pd.DataFrame, source: str = "mon_fichier.csv") -> RemediationResult:
    """Clean the orders table (CSV)."""
    def net(v: dict[str, float]) -> float:
        return round(v["Prix_Unitaire"] * v["Unites"] * (1 - v["Remise_Pct"]) + v["Frais_Livraison"], 2)

    solvers = {
        "Prix_Unitaire": lambda v: (v["Montant_Net_Paye"] - v["Frais_Livraison"]) / (v["Unites"] * (1 - v["Remise_Pct"])),
        "Unites": lambda v: (v["Montant_Net_Paye"] - v["Frais_Livraison"]) / (v["Prix_Unitaire"] * (1 - v["Remise_Pct"])),
        "Remise_Pct": lambda v: 1 - (v["Montant_Net_Paye"] - v["Frais_Livraison"]) / (v["Prix_Unitaire"] * v["Unites"]),
        "Frais_Livraison": lambda v: v["Montant_Net_Paye"] - v["Prix_Unitaire"] * v["Unites"] * (1 - v["Remise_Pct"]),
    }
    validators = {
        "Prix_Unitaire": _positive,
        "Unites": _as_quantity,
        "Remise_Pct": lambda x: None if x is None else _snap(x, ORDERS_RATES),
        "Frais_Livraison": _non_negative,
        "Montant_Net_Paye": _positive,
    }
    result = _remediate_rows(
        df, source=source, id_column="ID_Commande", status_column="Controle_Qualite",
        terms=list(validators), validators=validators, formula=net, solvers=solvers,
        result_column="Montant_Net_Paye",
        money_columns={"Prix_Unitaire", "Frais_Livraison", "Montant_Net_Paye"},
    )
    result.clean["Unites"] = result.clean["Unites"].astype("int64")
    return result


def remediate_transactions(df: pd.DataFrame, source: str) -> RemediationResult:
    """Clean one business sheet of the workbook (01_Ventes … 05_Marketing)."""
    def ttc(v: dict[str, float]) -> float:
        return round(v["Montant_HT"] * (1 + v["Taux_TVA"]), 2)

    solvers = {
        "Montant_HT": lambda v: v["Total_TTC"] / (1 + v["Taux_TVA"]),
        "Taux_TVA": lambda v: v["Total_TTC"] / v["Montant_HT"] - 1,
    }
    validators = {
        "Montant_HT": _positive,
        "Taux_TVA": lambda x: None if x is None else _snap(x, VAT_RATES, tolerance=2e-3),
        "Total_TTC": _positive,
    }
    result = _remediate_rows(
        df, source=source, id_column="ID_Transaction", status_column="Statut_Audit",
        terms=list(validators), validators=validators, formula=ttc, solvers=solvers,
        result_column="Total_TTC", money_columns={"Montant_HT", "Total_TTC"},
        extra_required={"Quantite": _as_quantity},
    )
    result.clean["Quantite"] = result.clean["Quantite"].astype("int64")
    return result


def evaluate_summary(sheets: dict[str, pd.DataFrame], status_column: str = "Statut_Audit") -> pd.DataFrame:
    """Compute the values of the ``Synthese_Audit`` formulas on the original sheets.

    Mirrors ``COUNTA(A2:A1001)``, ``COUNTIF(H, "ERREUR")``, ``COUNTIF(H, "VALIDE")``,
    the error ratio and the ``TOTAL GLOBAL`` row.
    """
    rows = []
    for name, df in sheets.items():
        total = int(df.iloc[:, 0].notna().sum())
        errors = int((df[status_column] == "ERREUR").sum())
        valid = int((df[status_column] == "VALIDE").sum())
        rows.append({"Onglet / Département": name, "Total Lignes": total, "Lignes avec Erreurs": errors,
                     "Lignes Valides": valid, "Taux d'Anomalie (%)": round(errors / total * 100, 2) if total else 0.0})
    total = sum(r["Total Lignes"] for r in rows)
    errors = sum(r["Lignes avec Erreurs"] for r in rows)
    rows.append({"Onglet / Département": "TOTAL GLOBAL", "Total Lignes": total, "Lignes avec Erreurs": errors,
                 "Lignes Valides": sum(r["Lignes Valides"] for r in rows),
                 "Taux d'Anomalie (%)": round(errors / total * 100, 2) if total else 0.0})
    return pd.DataFrame(rows)


def _journal_frame(corrections: list[Correction]) -> pd.DataFrame:
    return pd.DataFrame(
        [(c.source, c.row_id, c.column, c.before, c.after, c.rule) for c in corrections],
        columns=["Source", "Identifiant", "Colonne", "Avant", "Après", "Règle"],
    )


def remediate_all(
    csv_path: str | Path = "mon_fichier.csv",
    xlsx_path: str | Path = "mon_fichier.xlsx",
    output_dir: str | Path = OUTPUT_DIR,
) -> dict[str, Any]:
    """Clean the CSV and the workbook into ``output_dir`` and return a summary.

    Writes ``commandes_nettoyees.csv``, ``audit_nettoye.xlsx``,
    ``quarantaine.xlsx`` (one sheet per source) and ``journal_corrections.csv``.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    csv_path, xlsx_path = Path(csv_path), Path(xlsx_path)

    delimiter = iragi.scan.scan(csv_path).delimiter or ";"
    orders = remediate_orders(iragi.scan.read_csv_file(csv_path, delimiter=delimiter), source=csv_path.name)

    sheet_names = [s for s in iragi.scan.scan(xlsx_path).sheet_names or [] if s != SUMMARY_SHEET]
    originals = {s: iragi.scan.read_excel_file(xlsx_path, sheet_name=s) for s in sheet_names}
    sheets = {s: remediate_transactions(df, source=f"{xlsx_path.name} · {s}") for s, df in originals.items()}

    clean_csv = out / "commandes_nettoyees.csv"
    orders.clean.to_csv(clean_csv, sep=delimiter, index=False, encoding="utf-8")

    clean_xlsx = out / "audit_nettoye.xlsx"
    with pd.ExcelWriter(clean_xlsx, engine="openpyxl") as writer:
        evaluate_summary(originals).to_excel(writer, sheet_name=SUMMARY_SHEET, index=False)
        for name, result in sheets.items():
            result.clean.to_excel(writer, sheet_name=name, index=False)

    quarantine_xlsx = out / "quarantaine.xlsx"
    with pd.ExcelWriter(quarantine_xlsx, engine="openpyxl") as writer:
        orders.quarantine.to_excel(writer, sheet_name="commandes", index=False)
        for name, result in sheets.items():
            result.quarantine.to_excel(writer, sheet_name=name, index=False)

    corrections = orders.corrections + [c for r in sheets.values() for c in r.corrections]
    journal_csv = out / "journal_corrections.csv"
    _journal_frame(corrections).to_csv(journal_csv, sep=";", index=False, encoding="utf-8")

    per_source = {csv_path.name: orders, **{f"{xlsx_path.name} · {s}": r for s, r in sheets.items()}}
    return {
        "files": {"csv": clean_csv, "xlsx": clean_xlsx, "quarantine": quarantine_xlsx, "journal": journal_csv},
        "sources": {
            name: {"kept": len(r.clean), "quarantined": len(r.quarantine), "corrections": len(r.corrections)}
            for name, r in per_source.items()
        },
    }


def reaudit(summary: dict[str, Any], xlsx_name: str = "mon_fichier.xlsx") -> dict[str, dict[str, Any]]:
    """Audit the cleaned copies with Iragi and key the results by original source name."""
    files = summary["files"]
    results = iragi.all.batch_analyze([files["csv"], files["xlsx"]], excel_all_sheets=True)
    after: dict[str, dict[str, Any]] = {}
    for result in results:
        if "[Sheet:" in result.file_path:
            sheet = result.file_path.split("[Sheet:", 1)[1].rstrip("] ").strip()
            name = f"{xlsx_name} · {sheet}"
        else:
            name = next(n for n in summary["sources"] if not n.startswith(xlsx_name))
        inspections = result.tabular_inspections
        after[name] = {
            "score_after": round(result.overall_quality_score, 2) if result.success else None,
            "accepted_after": result.success and result.overall_quality_score >= ACCEPTANCE_THRESHOLD,
            "counts_after": {
                "missing_values": sum(i.missing_values_count for i in inspections),
                "duplicate_rows": sum(i.duplicate_rows_count for i in inspections),
                "outliers": sum(i.potential_outliers_count for i in inspections),
                "invalid_dates": sum(i.invalid_dates_count for i in inspections),
            },
        }
    return after


def remediate_and_reaudit(
    csv_path: str | Path = "mon_fichier.csv",
    xlsx_path: str | Path = "mon_fichier.xlsx",
    output_dir: str | Path = OUTPUT_DIR,
    report_path: str | Path = REPORT_PATH,
) -> dict[str, Any]:
    """Clean, re-audit, and write ``rapport_remediation.json``; return its content."""
    summary = remediate_all(csv_path, xlsx_path, output_dir)
    after = reaudit(summary, Path(xlsx_path).name)
    sources = dict(summary["sources"])
    sources[f"{Path(xlsx_path).name} · {SUMMARY_SHEET}"] = {"kept": None, "quarantined": 0, "corrections": None}
    rules = __doc__.split("Rules (no value is invented):", 1)[1].split("Example:", 1)[0].strip()
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "deliverable_version": __version__,
        "iragi_version": iragi.__version__,
        "rules": rules,
        "files": {key: str(path) for key, path in summary["files"].items()},
        "sources": {
            name: {**stats, **after.get(name, {}), "summary_formulas_evaluated": name.endswith(SUMMARY_SHEET)}
            for name, stats in sources.items()
        },
    }
    Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    report = remediate_and_reaudit()
    for name, stats in report["sources"].items():
        kept = "formules évaluées" if stats["summary_formulas_evaluated"] else (
            f"{stats['kept']} lignes conservées, {stats['quarantined']} en quarantaine, {stats['corrections']} corrections")
        print(f"{name}: {kept} → score {stats.get('score_after')}")
    print(f"Copies nettoyées dans {OUTPUT_DIR}/ (originaux inchangés) ; bilan : {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
