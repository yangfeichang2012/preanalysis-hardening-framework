"""PAHF: portable gates for machine-checkable pre-analysis protocols.

The package implements six domain-independent gate families, a deterministic
report writer, and a mutation harness that validates the gates themselves.

Runtime dependencies: none. Standard library only.
"""

from __future__ import annotations

__version__ = "0.1.0"

#: Lowest Python version this package is written for. Enforced at parse level
#: by tests/test_python39_syntax_floor.py.
PYTHON_MINIMUM = (3, 9)

__all__ = ["__version__", "PYTHON_MINIMUM"]
