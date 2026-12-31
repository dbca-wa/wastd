"""Synthetic regression tests for cross-architecture vulnerability reporting."""
import unittest

from summarise_trivy import render, summarise


def finding(vid="CVE-test", package="example", version="1.0", severity="HIGH", fixed="1.1"):
    return {"VulnerabilityID": vid, "PkgName": package, "InstalledVersion": version,
            "Severity": severity, "FixedVersion": fixed}


def report(arch, os_findings=None, lib_findings=None):
    return {"SchemaVersion": 2, "ArtifactName": "test:synthetic",
            "Metadata": {"ImageConfig": {"architecture": arch}},
            "Results": [
                {"Class": "os-pkgs", "Type": "debian", "Vulnerabilities": os_findings or []},
                {"Class": "lang-pkgs", "Type": "python-pkg", "Vulnerabilities": lib_findings or []},
            ]}


class SummaryTests(unittest.TestCase):
    def test_cross_architecture_and_target_duplicates(self):
        amd = report("amd64", [finding(), finding()])
        arm = report("arm64", [finding(severity="CRITICAL", fixed="")])
        groups = summarise({"amd64": amd, "arm64": arm})
        self.assertEqual(len(groups), 1)
        g = groups[0]
        self.assertEqual(g["severity"], "CRITICAL")
        self.assertEqual(g["occurrences"], 3)
        self.assertEqual(g["fix_status"], "Partial")
        self.assertEqual(g["arches"], {"amd64", "arm64"})
        self.assertIn("| CRITICAL | 1 | 3 | 0 | 1 | 0 |", render(groups))

    def test_different_versions_ecosystems_and_packages_not_merged(self):
        groups = summarise({
            "amd64": report("amd64", [finding(), finding(version="2"), finding(package="other")],
                            [finding()]),
            "arm64": report("arm64", [finding()]),
        })
        self.assertEqual(len(groups), 4)
        self.assertEqual(sum(g["occurrences"] for g in groups), 5)

    def test_fix_states_and_sorting(self):
        groups = summarise({
            "amd64": report("amd64", [finding(vid="none", fixed=""), finding(vid="all"),
                                      finding(vid="partial")]),
            "arm64": report("arm64", [finding(vid="partial", fixed=""), finding(vid="all", fixed="1.2")]),
        })
        self.assertEqual([g["fix_status"] for g in groups], ["All", "Partial", "None"])
        self.assertEqual(groups[0]["fixed_versions"], {"1.1", "1.2"})

    def test_clean_reports(self):
        groups = summarise({arch: report(arch) for arch in ("amd64", "arm64")})
        self.assertEqual(groups, [])
        self.assertIn("0 distinct findings", render(groups))

    def test_candidate_scope_does_not_imply_other_severities_are_clean(self):
        groups = summarise({arch: report(arch) for arch in ("amd64", "arm64")})
        rendered = render(groups, high_critical_only=True)
        self.assertIn("Scope: CRITICAL/HIGH only", rendered)
        self.assertNotIn("| MEDIUM |", rendered)
        self.assertNotIn("| UNKNOWN |", rendered)

    def test_missing_or_wrong_architecture_fails(self):
        with self.assertRaises(ValueError):
            summarise({"amd64": report("amd64")})
        with self.assertRaises(ValueError):
            summarise({"amd64": report("amd64"), "arm64": report("amd64")})

    def test_missing_package_coverage_fails(self):
        arm = report("arm64")
        arm["Results"].pop()
        with self.assertRaises(ValueError):
            summarise({"amd64": report("amd64"), "arm64": arm})

    def test_invalid_finding_fails(self):
        amd = report("amd64", [finding(version="")])
        with self.assertRaises(ValueError):
            summarise({"amd64": amd, "arm64": report("arm64")})

    def test_markdown_escaped_and_limit(self):
        vulns = [finding(vid=f"CVE-{i}", package="<tag>|[link]") for i in range(32)]
        rendered = render(summarise({"amd64": report("amd64", vulns), "arm64": report("arm64")}))
        self.assertNotIn("<tag>|[link]", rendered)
        self.assertIn("&lt;tag&gt;&#124;&#91;link&#93;", rendered)
        self.assertIn("2 additional critical/high findings", rendered)


if __name__ == "__main__":
    unittest.main()
