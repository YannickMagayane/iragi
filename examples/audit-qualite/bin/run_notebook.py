"""Notebook execution and validation module for Iragi data audits.

This module provides a programmatic runner to execute Jupyter notebooks
using nbconvert and verify execution integrity across all code cells.

Example:
    >>> from bin.run_notebook import execute_notebook
    >>> success = execute_notebook("notebook_iragi_audit.ipynb")
    >>> print(f"Notebook executed: {success}")
"""

import sys
from pathlib import Path
import nbformat
from nbconvert.preprocessors import ExecutePreprocessor, CellExecutionError


def execute_notebook(notebook_path: str, timeout: int = 600) -> bool:
    """Execute a Jupyter notebook from end to end and save execution outputs.

    :param notebook_path: Path to the target .ipynb file.
    :type notebook_path: str
    :param timeout: Maximum execution time per cell in seconds.
    :type timeout: int
    :return: True if execution succeeded without unhandled errors, False otherwise.
    :rtype: bool

    Example:
        >>> # Run notebook validation
        >>> res = execute_notebook("notebook_iragi_audit.ipynb")
        >>> assert res in (True, False)
    """
    path = Path(notebook_path)
    if not path.is_file():
        print(f"Error: Notebook not found at {path}", file=sys.stderr)
        return False

    print(f"Loading notebook: {path}")
    with open(path, "r", encoding="utf-8") as f:
        nb = nbformat.read(f, as_version=4)

    ep = ExecutePreprocessor(timeout=timeout, kernel_name="python3")

    try:
        print(f"Executing cells for {path}...")
        ep.preprocess(nb, {"metadata": {"path": str(path.parent.resolve())}})
        print("Execution completed successfully.")
        
        with open(path, "w", encoding="utf-8") as f:
            nbformat.write(nb, f)
        print(f"Saved executed notebook to {path}")
        return True
    except CellExecutionError as exc:
        print(f"Cell execution failed in {path}:\n{exc}", file=sys.stderr)
        return False
    except Exception as exc:
        print(f"Unexpected error running notebook {path}: {exc}", file=sys.stderr)
        return False


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "notebook_iragi_audit.ipynb"
    success = execute_notebook(target)
    sys.exit(0 if success else 1)
