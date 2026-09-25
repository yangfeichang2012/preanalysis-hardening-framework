"""Test suite for PAHF.

The suite is written against :mod:`unittest` rather than against ``pytest``,
for the same reason the gate specification is JSON rather than YAML: the
package claims no third-party runtime dependency, and a test suite that needs
one would make that claim unverifiable with a bare interpreter.

Run it either way::

    python3 -m unittest discover -s tests -t .
    python3 -m pytest tests

Both invocations collect the same cases.
"""
