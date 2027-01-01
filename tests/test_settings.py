"""The wiring of the settings and the tooltip in main.qml, which runs only inside Plasma and so has no QML test."""

import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

CONTENTS = Path(__file__).resolve().parent.parent / "package" / "contents"
WIRES = {
    "intervalSeconds": "Plasmoid.configuration.limitMinutes * 60",
    "sampleState": "Plasmoid.configuration.sampleState",
    "wantSession": "Plasmoid.configuration.panelSession",
    "wantWeek": "Plasmoid.configuration.panelWeek",
    "wantTokens": "Plasmoid.configuration.panelTokens",
    "wantHourglass": "Plasmoid.configuration.panelHourglass",
}


class Settings(unittest.TestCase):
    def test_each_setting_reaches_its_own_property(self):
        main = (CONTENTS / "ui/main.qml").read_text(encoding="utf-8")
        found = dict(re.findall(r"^\s*(\w+): (Plasmoid\.configuration\..*?)\s*$", main, re.M))
        self.assertEqual(found, WIRES)

    def test_the_tooltip_has_the_title_and_the_details(self):
        main = (CONTENTS / "ui/main.qml").read_text(encoding="utf-8")
        found = dict(re.findall(r"^\s*(toolTip\w+Text): (.*?)\s*$", main, re.M))
        self.assertEqual(found, {"toolTipMainText": "panelSummary.title", "toolTipSubText": "panelSummary.tooltip"})

    def test_defaults(self):
        space = "{http://www.kde.org/standards/kcfg/1.0}"
        entries = ET.parse(CONTENTS / "config/main.xml").iter(f"{space}entry")
        self.assertEqual({entry.get("name"): entry.findtext(f"{space}default") for entry in entries}, {
            "panelSession": "true", "panelWeek": "true", "panelTokens": "true",
            "panelHourglass": "true", "limitMinutes": "5", "sampleState": ""})
