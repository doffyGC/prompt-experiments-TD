"""Atalho para a CLI da pipeline: `python run.py <subcomando>`."""

import sys

from src.cli import main

if __name__ == "__main__":
    sys.exit(main())
