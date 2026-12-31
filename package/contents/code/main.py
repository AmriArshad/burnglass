#!/usr/bin/env python3
"""Entry script. Prints one JSON document; docs/data.md describes it."""

import sys

if sys.version_info < (3, 11):
    sys.exit("Burnglass needs Python 3.11 or newer")

from burnglass.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
