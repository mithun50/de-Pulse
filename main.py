#!/usr/bin/env python3
"""de-Pulse entry point: DEPULSE_SECRET=<secret> python main.py --input <dir> --output <dir>"""
import sys

from depulse.cli import main

if __name__ == "__main__":
    sys.exit(main())
