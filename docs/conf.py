# Copyright 2026 Slophunter contributors.
"""Configure public API documentation from source docstrings."""

# Sphinx requires these exact lowercase configuration names.
project = "Slophunter"  # pylint: disable=invalid-name
extensions = ["sphinx.ext.autodoc"]
autodoc_typehints = "description"  # pylint: disable=invalid-name
html_theme = "alabaster"  # pylint: disable=invalid-name
