from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


class HtmlSecurityTest(SimpleTestCase):
    def test_entry_curation_preview_uses_safe_text(self):
        template_path = (
            Path(settings.BASE_DIR)
            / "wamtram2"
            / "templates"
            / "wamtram2"
            / "entry_curation_list.html"
        )

        template = template_path.read_text(encoding="utf-8")

        # Preview values must be inserted as text, not HTML.
        self.assertIn("const previewRow = $('<tr>');", template)
        self.assertIn("$('<td>').text(entryId).appendTo(previewRow);", template)
        self.assertIn("$('<td>').text(currentValue || '-').appendTo(previewRow);", template)
        self.assertIn("$('<td>').text(newValue).appendTo(previewRow);", template)
        self.assertIn("previewBody.append(previewRow);", template)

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