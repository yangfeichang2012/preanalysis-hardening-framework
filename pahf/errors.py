"""Exception types.

The distinction matters for the fail-closed policy in :mod:`pahf.runner`: a
gate that cannot complete is reported as FAIL, never as PASS and never as a
silent omission.
"""

from __future__ import annotations


class PahfError(Exception):
    """Base class for all errors raised by this package."""


class SpecError(PahfError):
    """The gate specification is missing, unreadable or structurally invalid."""


class PackageError(PahfError):
    """The package under test is missing a file, or a file is malformed."""


class MutationNotApplicable(PahfError):
    """A mutation recipe cannot be applied to this package.

    Raised so that an inapplicable case is reported explicitly rather than
    dropped from the denominator.
    """
