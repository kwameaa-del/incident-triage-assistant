"""Confirms the package is installed and importable.

This is the simplest possible test: if the packaging (pyproject.toml,
src layout) is set up correctly, this passes. If it fails, something is
wrong with the project setup itself, before we've even written any real
logic yet.
"""

import incident_triage


def test_package_importable():
    assert incident_triage is not None


def test_package_has_version():
    assert incident_triage.__version__ == "1.0.0"
