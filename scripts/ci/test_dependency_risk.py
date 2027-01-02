import json
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

from dependency_risk import GitHub, POLICY_PATH, apply_risk, classify, eligible, vulnerability_severity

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
        api.advisories.side_effect = [{"GHSA-test-1": "high"}, {}]
        pr = {"number": 981, "title": "[python] Bump sentry-sdk[django] from 2.62.0 to 3.1.0",
              "head": {"ref": "dependabot/uv/sentry-sdk-django--3.1.0"},
              "labels": [{"name": "dependencies"}, {"name": "risk: high"},
                         {"name": "merge-risk: low"}, {"name": "vuln: medium"}]}
        apply_risk(api, pr, POLICY)
        self.assertEqual(api.ensure_label.call_args_list[0].args,
                         (POLICY["labels"]["medium"],))
        self.assertEqual(api.ensure_label.call_args_list[1].args,
                         (POLICY["vulnerability_labels"]["high"],))
        self.assertEqual(api.request.call_args_list[0].args,
                         ("POST", "/issues/981/labels", {"labels": ["merge-risk: medium", "vuln: high"]}))
        self.assertEqual([call.args for call in api.request.call_args_list[1:]], [
            ("DELETE", "/issues/981/labels/merge-risk%3A%20low"),
            ("DELETE", "/issues/981/labels/risk%3A%20high"),
            ("DELETE", "/issues/981/labels/vuln%3A%20medium"),
        ])

    def test_no_write_when_already_correct(self):
        api = Mock()
        api.advisories.side_effect = [{}, {}]
        pr = {"number": 981, "title": "[python] Bump sentry-sdk[django] from 2.62.0 to 3.1.0",
              "head": {"ref": "dependabot/uv/sentry-sdk-django--3.1.0"},
              "labels": [{"name": "merge-risk: medium"}, {"name": "vuln: unverified"},
                         {"name": "dependencies"}]}
        apply_risk(api, pr, POLICY)
        api.request.assert_not_called()
        api.ensure_label.assert_not_called()

    def test_highest_fixed_severity_excludes_still_affected_and_new(self):
        api = Mock()
        api.advisories.side_effect = [
            {"GHSA-fixed-low": "low", "GHSA-fixed-high": "high", "GHSA-retained": "critical"},
            {"GHSA-retained": "critical", "GHSA-new": "critical"},
        ]
        result = vulnerability_severity(api, "[python] Bump sentry-sdk[django] from 2.62.0 to 3.1.0",
                                       "dependabot/uv/sentry-sdk-django--3.1.0")
        self.assertEqual(result, ("high", "GHSA-fixed-high, GHSA-fixed-low"))
        self.assertEqual([call.args for call in api.advisories.call_args_list],
                         [("pip", "sentry-sdk", "2.62.0"), ("pip", "sentry-sdk", "3.1.0")])

    def test_critical_and_unknown_severity(self):
        for before, expected in [
            ({"GHSA-unknown": "unknown", "GHSA-critical": "critical"}, "critical"),
            ({"GHSA-unknown": "unknown", "GHSA-high": "high"}, "unverified"),
            ({"GHSA-medium": "medium"}, "medium"),
            ({"GHSA-low": "low"}, "low"),
        ]:
            api = Mock()
            api.advisories.side_effect = [before, {}]
            result = vulnerability_severity(api, "[actions] Bump step-security/harden-runner from 2.24.0 to 2.24.1",
                                           "dependabot/github_actions/step-security/harden-runner-2.24.1")
            self.assertEqual(result[0], expected)

    def test_no_fixed_advisory_or_failed_lookup_is_unverified(self):
        for responses in [[{}, {}],
                          [{"GHSA-retained": "high"}, {"GHSA-retained": "high"}],
                          [URLError("unavailable")],
                          [{"GHSA-fixed": "high"}, HTTPError("https://api.github.com/advisories", 403, "", {}, None)],
                          [ValueError("Incomplete advisory lookup")]]:
            api = Mock()
            api.advisories.side_effect = responses
            result = vulnerability_severity(api, "[python] Bump django from 5.2.19 to 5.2.20",
                                           "dependabot/uv/django-5.2.20")
            self.assertEqual(result[0], "unverified")

    def test_docker_grouped_or_mismatched_never_calls_advisory(self):
        for title, branch in [
            ("[docker] Bump python from 3.13-slim to 3.15-slim", "dependabot/docker/python-3.15-slim"),
            ("Bump dependency group", "dependabot/uv/group"),
            ("[python] Bump django from 5.2 to 5.3", "dependabot/uv/another-5.3"),
        ]:
            api = Mock()
            self.assertEqual(vulnerability_severity(api, title, branch)[0], "unverified")
            api.advisories.assert_not_called()

    def test_advisory_api_uses_global_reviewed_exact_package_version(self):
        api = GitHub(REPO, "mock-token")
        api.request = Mock(return_value=[{"ghsa_id": "GHSA-test", "severity": "HIGH"}])
        self.assertEqual(api.advisories("actions", "step-security/harden-runner", "2.24.0"), {"GHSA-test": "high"})
        api.request.assert_called_once_with(
            "GET", "/advisories?ecosystem=actions&affects=step-security%2Fharden-runner%402.24.0"
            "&type=reviewed&is_withdrawn=false&per_page=100", global_api=True,
        )
        for incomplete in [[{"ghsa_id": "GHSA-test"}] * 100, {}, [{"severity": "high"}]]:
            api.request.return_value = incomplete
            with self.assertRaises(ValueError):
                api.advisories("pip", "django", "5.2.19")


if __name__ == "__main__":
    unittest.main()
