#!/usr/bin/env python3
"""Compatibility command. The generator is scripts/generate_synthetic_acquisition.py.

The committed example README and manifest refer to this path, so it is kept.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_synthetic_acquisition import DESTINATION, generate, main  # noqa: E402,F401

if __name__ == "__main__":
    main()
