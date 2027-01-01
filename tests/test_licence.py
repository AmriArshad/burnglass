"""The licence text is complete, travels with the widget, and the programs name it."""

import hashlib
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ID = "GPL-3.0-or-later"
# https://www.gnu.org/licenses/gpl-3.0.txt, which nobody may change
OFFICIAL = "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"


class Licence(unittest.TestCase):
    def test_the_text_is_the_official_one(self):
        # Two copies: people look for it at the top, and the installed widget needs its own.
        for path in (REPO / "LICENSE", REPO / "package/LICENSE"):
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), OFFICIAL, path.name)

    def test_the_metadata_names_it(self):
        metadata = json.loads((REPO / "package/metadata.json").read_text())
        self.assertEqual(metadata["KPlugin"]["License"], ID)

    def test_every_program_names_it(self):
        programs = [REPO / "install.sh", REPO / "package/contents/ui/main.qml"]
        for folder in (".githooks", "container", "package", "scripts", "tests"):
            programs += [p for p in (REPO / folder).rglob("*")
                         if p.is_file() and p.read_bytes().startswith(b"#!")]
        self.assertGreater(len(programs), 8)
        for path in programs:
            with self.subTest(path.relative_to(REPO)):
                lines = path.read_text().split("\n")[:2]
                self.assertTrue(any(line.endswith(f"SPDX-License-Identifier: {ID}") for line in lines))


if __name__ == "__main__":
    unittest.main()
