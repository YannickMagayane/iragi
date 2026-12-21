"""Build the consolidated French quality report from Iragi's JSON export.

Reads ``rapport_qualite_consolide.json`` (written by the notebook, step 5) and
produces two files:

* ``rapport_qualite_lignes.json`` — one flat row per audited source, the data
  behind the published dashboard (``{"rows": [...], "meta": [...]}``);
* ``rapport_qualite_consolide.html`` — a self-contained HTML report (no CDN,
  no JavaScript) that prints cleanly.

When ``rapport_remediation.json`` (written by ``bin.remediate``) exists, each
row also carries the score of its cleaned copy, its quarantine and correction
counts.

The export's structured ``counts`` are used when present; exports written
before v0.6.5 only carry text issues such as ``"89 nulls"``, which are parsed
as a fallback.

Example:
    $ .venv/bin/python -m bin.build_html_report
"""

from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from bin import ACCEPTANCE_THRESHOLD, __version__

STATUS_ACCEPTED = "Validé"
STATUS_REJECTED = "Rejeté"
STATUS_ERROR = "Erreur"

_SHEET_PATTERN = re.compile(r"^(?P<file>.+?)\s*\[Sheet:\s*(?P<sheet>.+?)\]\s*$")
_LEGACY_COUNT_PATTERN = re.compile(r"(\d+)\s+(nulls|outliers|doublons|duplicates|dates invalides)")
_LEGACY_KINDS = {
    "nulls": "missing_values",
    "outliers": "outliers",
    "doublons": "duplicate_rows",
    "duplicates": "duplicate_rows",
    "dates invalides": "invalid_dates",
}
COUNT_KEYS = ("missing_values", "duplicate_rows", "outliers", "invalid_dates")


def _empty_counts() -> dict[str, int]:
    return dict.fromkeys(COUNT_KEYS, 0)


def entry_counts(entry: dict[str, Any]) -> dict[str, int]:
    """Return an export entry's anomaly counts, structured or parsed from its issues."""
    counts = _empty_counts()
    structured = entry.get("counts")
    if isinstance(structured, dict):
        for key in COUNT_KEYS:
            counts[key] = int(structured.get(key) or 0)
        return counts
    for issue in entry.get("issues") or []:
        for value, kind in _LEGACY_COUNT_PATTERN.findall(issue):
            counts[_LEGACY_KINDS[kind]] += int(value)
    return counts


def entry_status(entry: dict[str, Any], score: float | None) -> str:
    """Decide the French status from the score, so the rule lives in one place."""
    if not entry.get("success", True) or score is None:
        return STATUS_ERROR
    return STATUS_ACCEPTED if score >= ACCEPTANCE_THRESHOLD else STATUS_REJECTED


def recommendations_fr(counts: dict[str, int], error: str | None = None) -> list[str]:
    """Turn anomaly counts into French, actionable recommendations."""
    if error:
        return [f"Audit impossible : {error}. Vérifier le fichier puis relancer l'audit."]
    actions = []
    if counts["missing_values"]:
        actions.append(
            f"Traiter {counts['missing_values']} cellules vides : imputation (moyenne/médiane) "
            "ou suppression des enregistrements incomplets."
        )
    if counts["outliers"]:
        actions.append(
            f"Vérifier {counts['outliers']} valeurs atypiques (au-delà de 1,5 × IQR) "
            "avec le métier avant toute correction."
        )
    if counts["duplicate_rows"]:
        actions.append(f"Dédoublonner {counts['duplicate_rows']} lignes répétées.")
    if counts["invalid_dates"]:
        actions.append(f"Corriger {counts['invalid_dates']} dates invalides.")
    return actions or ["Aucune action de nettoyage requise."]


UNCHANGED = "Inchangé"


def _after_fields(remediation: dict[str, Any] | None, source: str) -> dict[str, Any]:
    """Columns describing the cleaned copy of ``source``, or empty values."""
    stats = (remediation or {}).get("sources", {}).get(source)
    if stats is None:
        return {"score_apres": None, "statut_apres": UNCHANGED if remediation else "", "quarantaine": 0, "corrections": 0}
    score = stats.get("score_after")
    status = STATUS_ERROR if score is None else (STATUS_ACCEPTED if score >= ACCEPTANCE_THRESHOLD else STATUS_REJECTED)
    return {
        "score_apres": score,
        "statut_apres": status,
        "quarantaine": int(stats.get("quarantined") or 0),
        "corrections": int(stats.get("corrections") or 0),
    }


def build_rows(audit: dict[str, Any], remediation: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Flatten Iragi's consolidated export into one row per source.

    :param remediation: optional content of ``rapport_remediation.json``.
    """
    rows = []
    for entry in audit.get("files", []):
        match = _SHEET_PATTERN.match(entry["file_name"])
        file_name = Path(match["file"] if match else entry["file_name"]).name
        sheet = match["sheet"] if match else ""
        succeeded = entry.get("success", True)
        score = round(float(entry["quality_score"]), 2) if succeeded and entry.get("quality_score") is not None else None
        counts = entry_counts(entry)
        source = f"{file_name} · {sheet}" if sheet else file_name
        rows.append(
            {
                "source": source,
                "fichier": file_name,
                "onglet": sheet,
                "format": str(entry.get("file_type", "")).upper(),
                "score": score,
                "statut": entry_status(entry, score),
                "manquants": counts["missing_values"],
                "atypiques": counts["outliers"],
                "doublons": counts["duplicate_rows"],
                "dates_invalides": counts["invalid_dates"],
                "recommandations": " ".join(recommendations_fr(counts, None if succeeded else entry.get("error"))),
                **_after_fields(remediation, source),
            }
        )
    return rows


def _fmt_int(value: int) -> str:
    return f"{value:,}".replace(",", "\u202f")


def _fmt_score(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else f"{value:.{digits}f}".replace(".", ",")


def _row_html(row: dict[str, Any]) -> str:
    css = {STATUS_ACCEPTED: "ok", STATUS_REJECTED: "bad"}.get(row["statut"], "warn")
    mark = {"ok": "✓", "bad": "✕", "warn": "!"}[css]
    width = 0.0 if row["score"] is None else max(0.0, min(row["score"], 100.0))
    return (
        "<tr>"
        f"<td>{html.escape(row['source'])}</td>"
        f"<td>{html.escape(row['format'])}</td>"
        f'<td class="num"><span class="bar" aria-hidden="true"><span class="{css}" style="width:{width:.1f}%"></span></span>'
        f"{_fmt_score(row['score'])}</td>"
        f'<td><span class="pill {css}">{mark} {html.escape(row["statut"])}</span></td>'
        f'<td class="num">{_fmt_int(row["manquants"])}</td>'
        f'<td class="num">{_fmt_int(row["atypiques"])}</td>'
        f'<td class="num">{_fmt_int(row["doublons"])}</td>'
        f'<td class="num">{_fmt_score(row["score_apres"]) if row["score_apres"] is not None else html.escape(row["statut_apres"] or "—")}</td>'
        f'<td class="num">{_fmt_int(row["quarantaine"])}</td>'
        f"<td>{html.escape(row['recommandations'])}</td>"
        "</tr>"
    )


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute the headline figures shown above the table."""
    scored = [r["score"] for r in rows if r["score"] is not None]
    after = [r["score_apres"] if r["score_apres"] is not None else r["score"] for r in rows if r["score"] is not None]
    remediated = any(r["statut_apres"] for r in rows)
    return {
        "remediated": remediated,
        "mean_after": sum(after) / len(after) if after and remediated else None,
        "accepted_after": sum((r["score_apres"] if r["score_apres"] is not None else (r["score"] or 0)) >= ACCEPTANCE_THRESHOLD
                              for r in rows),
        "perfect_after": sum(r["score_apres"] == 100 for r in rows),
        "quarantined": sum(r["quarantaine"] for r in rows),
        "accepted": sum(r["statut"] == STATUS_ACCEPTED for r in rows),
        "total": len(rows),
        "mean_score": sum(scored) / len(scored) if scored else None,
        "missing": sum(r["manquants"] for r in rows),
        "outliers": sum(r["atypiques"] for r in rows),
        "to_review": [r["source"] for r in rows if r["statut"] != STATUS_ACCEPTED],
    }


_CSS = """
  :root { --ink:#172A25; --muted:#5d6b65; --line:#D7DED8; --bg:#F2F4F0; --ok:#187A5A; --bad:#C65345; --warn:#A86F12; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 system-ui, sans-serif; }
  main { max-width:1100px; margin:0 auto; padding:32px 20px; }
  .eyebrow { color:var(--ok); font-weight:700; font-size:12px; letter-spacing:.08em; }
  h1 { font-family:Georgia, serif; font-weight:400; font-size:32px; margin:4px 0 8px; }
  .lead { color:var(--muted); margin:0 0 24px; max-width:75ch; }
  .kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:24px; }
  .kpi, .card { background:#fff; border:1px solid var(--line); border-radius:10px; padding:16px; }
  .label { color:var(--muted); font-size:12px; font-weight:600; text-transform:uppercase; letter-spacing:.05em; }
  .value { font-family:Georgia, serif; font-size:28px; font-variant-numeric:tabular-nums; }
  .card { overflow-x:auto; }
  table { width:100%; border-collapse:collapse; font-size:14px; }
  th, td { text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { color:var(--muted); font-size:12px; font-weight:600; }
  .num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
  .bar { display:inline-block; width:60px; height:6px; background:var(--line); border-radius:3px; margin-right:8px; vertical-align:middle; }
  .bar span { display:block; height:100%; border-radius:3px; }
  .bar .ok { background:var(--ok); } .bar .bad { background:var(--bad); } .bar .warn { background:var(--warn); }
  .pill { font-size:12px; font-weight:600; white-space:nowrap; }
  .pill.ok { color:var(--ok); } .pill.bad { color:var(--bad); } .pill.warn { color:var(--warn); }
  footer { color:var(--muted); font-size:12px; margin-top:16px; }
  @media print { body { background:#fff; } .kpi, .card { border-color:#bbb; } }
"""


def build_html(rows: list[dict[str, Any]], audit: dict[str, Any]) -> str:
    """Render a self-contained, printable French HTML report."""
    s = summarize(rows)
    lead = f"{s['accepted']} sources sur {s['total']} atteignent le seuil d'acceptation de {ACCEPTANCE_THRESHOLD:.0f}/100"
    lead += f" ; à reprendre : {', '.join(s['to_review'])}." if s["to_review"] else "."
    if s["remediated"]:
        lead += (f" Après remédiation par règles métier, {s['accepted_after']}/{s['total']} sont validées et "
                 f"{s['perfect_after']} atteignent 100/100 ; {_fmt_int(s['quarantined'])} lignes irréparables "
                 "sont isolées en quarantaine.")
    stamp = str(audit.get("audit_timestamp", ""))[:19].replace("T", " ")
    kpis = [
        ("Sources validées", f"{s['accepted']}/{s['total']}"),
        ("Score moyen", _fmt_score(s["mean_score"], 1)),
        ("Cellules vides", _fmt_int(s["missing"])),
        ("Valeurs atypiques", _fmt_int(s["outliers"])),
    ]
    if s["remediated"]:
        kpis.append(("Score moyen après remédiation", _fmt_score(s["mean_after"], 1)))
    kpi_html = "".join(
        f'<div class="kpi"><div class="label">{html.escape(k)}</div><div class="value">{html.escape(v)}</div></div>'
        for k, v in kpis
    )
    body_rows = "".join(_row_html(r) for r in rows)
    engine = html.escape(str(audit.get("iragi_version", "?")))
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rapport d'audit qualité — Iragi (livrable v{__version__})</title>
<style>{_CSS}</style>
</head>
<body>
<main>
  <div class="eyebrow">IRAGI · RAPPORT D'AUDIT</div>
  <h1>État de santé des données</h1>
  <p class="lead">{html.escape(lead)}</p>
  <section class="kpis">{kpi_html}</section>
  <section class="card">
    <table>
      <thead><tr><th>Source / onglet</th><th>Format</th><th class="num">Score /100</th><th>Statut</th>
      <th class="num">Vides</th><th class="num">Atypiques</th><th class="num">Doublons</th>
      <th class="num">Après remédiation</th><th class="num">Quarantaine</th><th>Recommandations</th></tr></thead>
      <tbody>{body_rows}</tbody>
    </table>
  </section>
  <footer>Livrable v{__version__} · moteur Iragi {engine} · audit du {html.escape(stamp)} ·
  seuil d'acceptation {ACCEPTANCE_THRESHOLD:.0f}/100 · les valeurs atypiques sont des candidates à vérifier,
  pas des erreurs certaines.</footer>
</main>
</body>
</html>
"""


def build_reports(
    source: str | Path = "rapport_qualite_consolide.json",
    rows_path: str | Path = "rapport_qualite_lignes.json",
    html_path: str | Path = "rapport_qualite_consolide.html",
    remediation_path: str | Path | None = "rapport_remediation.json",
) -> list[dict[str, Any]]:
    """Read the Iragi export and write the rows JSON and the HTML report.

    :raises FileNotFoundError: when the export does not exist.
    :return: the rows written.
    """
    source_path = Path(source)
    audit = json.loads(source_path.read_text(encoding="utf-8"))
    remediation_file = Path(remediation_path) if remediation_path else None
    remediation = (
        json.loads(remediation_file.read_text(encoding="utf-8"))
        if remediation_file is not None and remediation_file.is_file()
        else None
    )
    rows = build_rows(audit, remediation)
    meta = [
        {"label": "Généré par", "value": f"bin/build_html_report.py v{__version__}"},
        {"label": "Entrée", "value": source_path.name},
        {"label": "Remédiation", "value": remediation_file.name if remediation else "non exécutée"},
        {"label": "Moteur", "value": f"Iragi {audit.get('iragi_version', '?')}"},
        {"label": "Audit du", "value": str(audit.get("audit_timestamp", ""))},
        {"label": "Construit le", "value": datetime.now().isoformat(timespec="seconds")},
    ]
    Path(rows_path).write_text(json.dumps({"rows": rows, "meta": meta}, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(html_path).write_text(build_html(rows, audit), encoding="utf-8")
    return rows


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point: ``python -m bin.build_html_report [source] [rows] [html] [remediation]``."""
    args = sys.argv[1:5] if argv is None else argv[:4]
    try:
        rows = build_reports(*args)
    except FileNotFoundError as exc:
        print(f"Erreur : export introuvable ({exc.filename})", file=sys.stderr)
        return 1
    except (json.JSONDecodeError, KeyError) as exc:
        print(f"Erreur : export illisible ({exc})", file=sys.stderr)
        return 1
    print(f"Rapport v{__version__} : {len(rows)} sources écrites (lignes JSON + HTML).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
