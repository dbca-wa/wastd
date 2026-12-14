from pathlib import Path
import re

from django.conf import settings
from django.test import SimpleTestCase


class EncounterCoordinatesPrecisionTest(SimpleTestCase):
    def test_leaflet_precision_preserves_more_than_six_decimals(self):
        js_path = (
            Path(settings.BASE_DIR)
            / "wastd"
            / "static"
            / "js"
            / "encounter_coordinates.js"
        )
        javascript = js_path.read_text(encoding="utf-8")

        match = re.search(
            r"field\.store\.options\.precision\s*=\s*(\d+)",
            javascript,
        )

        self.assertIsNotNone(
            match,
            "Encounter GPS precision must be explicitly configured.",
        )

        precision = int(match.group(1))
        self.assertGreaterEqual(
            precision,
            9,
            "Encounter GPS precision must preserve coordinates "
            "with more than six decimal places.",
        )
        