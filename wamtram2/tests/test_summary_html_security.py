from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


class SummaryHtmlSecurityTest(SimpleTestCase):
    def test_summary_fields_are_escaped(self):
        template_path = (
            Path(settings.BASE_DIR)
            / "wamtram2"
            / "templates"
            / "wamtram2"
            / "trtdataentry_form.html"
        )

        template = template_path.read_text(encoding="utf-8")

        # Check that the summary HTML escaping helper exists.
        self.assertIn("const escapeSummaryHtml =", template)

        # Check that both labels and values are escaped.
        escaped_output = (
            "${escapeSummaryHtml(labelText)}:</strong> "
            "${escapeSummaryHtml(inputValue)}"
        )

        self.assertEqual(template.count(escaped_output), 3)
        