import json
import unittest
from unittest.mock import Mock

from dependency_risk import POLICY_PATH, apply_risk, classify, eligible

POLICY = json.loads(POLICY_PATH.read_text())
REPO = "dbca-wa/wastd"


class RiskTests(unittest.TestCase):
    def test_current_pr_examples(self):
        cases = [
            ("actions", "step-security/harden-runner", "2.24.0", "2.24.1",
             "github_actions/step-security/harden-runner-2.24.1", "low"),
            ("python", "sentry-sdk[django]", "2.62.0", "3.1.0",
             "uv/sentry-sdk-django--3.1.0", "medium"),
            ("python", "django-filter", "25.2", "26.2", "uv/django-filter-26.2", "medium"),
            ("python", "django-fsm-log", "3.1.0", "6.0.0", "uv/django-fsm-log-6.0.0", "high"),
            ("python", "mssql-django", "1.7.2", "2.0.0", "uv/mssql-django-2.0.0", "high"),
            ("docker", "python", "3.13-slim", "3.15-slim", "docker/python-3.15-slim", "high"),
            ("python", "django", "5.2.19", "5.2.20", "uv/django-5.2.20", "medium"),
            ("python", "django", "5.2.20", "6.0.0", "uv/django-6.0.0", "high"),
            ("python", "unknown", "1.2.3", "1.2.4", "uv/unknown-1.2.4", "medium"),
            ("docker", "python", "3.13.1-slim", "3.13.2-slim", "docker/python-3.13.2-slim", "medium"),
            ("docker", "python", "3.13-slim", "3.13-bookworm", "docker/python-3.13-bookworm", "high"),
        ]
        for ecosystem, name, old, new, branch, expected in cases:
            with self.subTest(name=name, new=new):
                title = f"[{ecosystem}] Bump {name} from {old} to {new}"
                self.assertEqual(classify(title, "dependabot/" + branch, POLICY)[0], expected)

    def test_unrecognised_or_mismatched_metadata_is_high(self):
        for title, branch in [
            ("Bump dependency group", "dependabot/uv/group"),
            ("[python] Bump django from 5.2 to 5.3", "dependabot/uv/another-5.3"),
            ("[python] Bump django from 5.2 to 5.3rc1", "dependabot/uv/django-5.3rc1"),
            ("[actions] Bump checkout from abc123 to def456", "dependabot/github_actions/checkout-def456"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(classify(title, branch, POLICY)[0], "high")

    def test_restrict_to_open_same_repo_dependabot_prs(self):
        valid = {"state": "open", "user": {"login": "dependabot[bot]"}, "base": {"ref": "main"},
                 "head": {"repo": {"full_name": REPO}, "ref": "dependabot/uv/django-6.0.0"}}
        self.assertTrue(eligible(valid, REPO))
        for change in [
            {"state": "closed"}, {"user": {"login": "contributor"}},
            {"base": {"ref": "release"}}, {"head": {"repo": None, "ref": "dependabot/uv/django"}},
        ]:
            self.assertFalse(eligible(valid | change, REPO))

    def test_replace_only_managed_risk_labels(self):
        api = Mock()
        pr = {"number": 981, "title": "[python] Bump sentry-sdk[django] from 2.62.0 to 3.1.0",
              "head": {"ref": "dependabot/uv/sentry-sdk-django--3.1.0"},
              "labels": [{"name": "dependencies"}, {"name": "risk: high"}]}
        apply_risk(api, pr, POLICY)
        api.ensure_label.assert_called_once_with(POLICY["labels"]["medium"])
        self.assertEqual(api.request.call_args_list[0].args,
                         ("POST", "/issues/981/labels", {"labels": ["risk: medium"]}))
        self.assertEqual(api.request.call_args_list[1].args,
                         ("DELETE", "/issues/981/labels/risk%3A%20high"))
        self.assertEqual(api.request.call_count, 2)

    def test_no_write_when_already_correct(self):
        api = Mock()
        pr = {"number": 981, "title": "[python] Bump sentry-sdk[django] from 2.62.0 to 3.1.0",
              "head": {"ref": "dependabot/uv/sentry-sdk-django--3.1.0"},
              "labels": [{"name": "risk: medium"}, {"name": "dependencies"}]}
        apply_risk(api, pr, POLICY)
        api.request.assert_not_called()
        api.ensure_label.assert_not_called()


if __name__ == "__main__":
    unittest.main()
