"""Shared constants for standalone examples.

Why: Avoid magic numbers/strings sprinkled across scripts and libraries.
"""

from __future__ import annotations

# Minimum length for showing partial secret values (mask otherwise)
MIN_LENGTH_FOR_PARTIAL_SECRET_DISPLAY = 8

# Default envelope version for example scripts
ENVELOPE_VERSION = "v1"

# Default output directory name under examples/python-scripts
DEFAULT_OUTPUT_DIR_NAME = "output"
