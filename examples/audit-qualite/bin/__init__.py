"""Iragi audit workspace: build, run and report the multi-source data audit.

Shared constants live here so every script and the generated notebook agree on
the deliverable version, the pinned library version and the acceptance rule.
Run the scripts from the project root as modules, e.g.
``python -m bin.build_html_report``.
"""

__version__ = "0.7.2"
"""Version of this audit deliverable (scripts, notebook and reports)."""

IRAGI_VERSION = "0.6.4"
"""Iragi library version the notebook installs and the reports are built with."""

ACCEPTANCE_THRESHOLD = 80.0
"""A source is accepted when its Iragi quality score reaches this value (out of 100)."""
