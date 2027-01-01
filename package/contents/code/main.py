#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Entry script. Prints one JSON document; docs/data.md describes it.

This file must stay readable for old Python versions, so that they can say what is wrong.
"""

import json
import sys

if sys.version_info < (3, 11):
    problem = {
        "source": "backend",
        "code": "python_old",
        "message": "Burnglass needs Python 3.11 or newer.",
    }
    print(json.dumps({"contract": 1, "problems": [problem]}))
    sys.exit(1)

from burnglass.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
