#!/usr/bin/env python3
"""Runs inside the terminal that the "Sign in" button opens. See burnglass/signin.py."""

import sys

from burnglass.signin import window

if __name__ == "__main__":
    sys.exit(window(sys.argv[1]))
