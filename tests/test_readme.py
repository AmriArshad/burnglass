"""The README quotes what the widget says. A reader searches for those words."""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


class Readme(unittest.TestCase):
    def test_quoted_messages_are_on_the_screen(self):
        quotes = re.findall(r'^\*\*"(.+?)"\*\*', (REPO / "README.md").read_text(), re.M)
        self.assertGreater(len(quotes), 3)
        code = "\n".join(p.read_text() for p in (REPO / "package/contents").rglob("*")
                         if p.suffix in (".py", ".qml"))
        for quote in quotes:
            with self.subTest(quote):
                # The whole text, or its beginning up to the end of a sentence
                self.assertRegex(code, '"' + re.escape(quote) + '(?:"| [A-Z])')


if __name__ == "__main__":
    unittest.main()
