"""Summarise Trivy image findings without suppressing SARIF alerts."""
import argparse
import html
import json
from pathlib import Path

SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
ARCHES = ("amd64", "arm64")
CLASSES = {"os-pkgs", "lang-pkgs"}


def required_string(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid {key}")
    return value


def summarise(reports):
    if set(reports) != set(ARCHES):
        raise ValueError("Reports for both amd64 and arm64 are required")
    groups = {}
    for arch in ARCHES:
        report = reports[arch]
        if (
            report.get("SchemaVersion") is None
            or not report.get("ArtifactName")
            or report.get("Metadata", {}).get("ImageConfig", {}).get("architecture") != arch
            or not isinstance(report.get("Results"), list)
        ):
            raise ValueError(f"Invalid Trivy report or incorrect architecture: {arch}")
        results = report["Results"]
        if not CLASSES.issubset({result.get("Class") for result in results}):
            raise ValueError(f"Missing OS or application package coverage: {arch}")
        for target in results:
            for vuln in target.get("Vulnerabilities") or []:
                key = (
                    required_string(target, "Class"),
                    required_string(target, "Type"),
                    required_string(vuln, "VulnerabilityID"),
                    required_string(vuln, "PkgName"),
                    required_string(vuln, "InstalledVersion"),
                )
                severity = required_string(vuln, "Severity")
                if severity not in SEVERITIES:
                    raise ValueError(f"Unrecognised severity: {severity}")
                fixed = vuln.get("FixedVersion") or ""
                if not isinstance(fixed, str):
                    raise ValueError("Invalid FixedVersion")
                group = groups.setdefault(key, {
                    "key": key, "severity": severity, "arches": set(),
                    "occurrences": 0, "fix_occurrences": 0, "fixed_versions": set(),
                })
                group["occurrences"] += 1
                group["arches"].add(arch)
                if SEVERITIES.index(severity) < SEVERITIES.index(group["severity"]):
                    group["severity"] = severity
                if fixed.strip():
                    group["fix_occurrences"] += 1
                    group["fixed_versions"].add(fixed.strip())
    for group in groups.values():
        fixed = group["fix_occurrences"]
        group["fix_status"] = (
            "None" if not fixed else "All" if fixed == group["occurrences"] else "Partial"
        )
    return sorted(
        groups.values(),
        key=lambda group: (
            SEVERITIES.index(group["severity"]),
            ("All", "Partial", "None").index(group["fix_status"]),
            group["key"],
        ),
    )


def cell(value):
    # Escape table delimiters, HTML and Markdown formatting in scanner-controlled data.
    return (
        html.escape(str(value), quote=False)
        .replace("|", "&#124;").replace("\\", "&#92;").replace("`", "&#96;")
        .replace("*", "&#42;").replace("_", "&#95;").replace("[", "&#91;")
        .replace("]", "&#93;").replace("!", "&#33;")
        .replace("\r", " ").replace("\n", " ")
    )


def render(groups, high_critical_only=False):
    lines = [
        "## Combined container vulnerability report (AMD64 + ARM64)",
        "Scope: CRITICAL/HIGH only (candidate image)." if high_critical_only else "Scope: all reported severities.",
        "",
        f"**{len(groups)} distinct findings** across "
        f"**{sum(group['occurrences'] for group in groups)} raw occurrences**.",
        "",
        "Grouped by package class, ecosystem, vulnerability ID, package and installed version. "
        "The highest reported severity is retained; SARIF alerts remain unchanged.",
        "",
        "| Severity | Distinct | Raw occurrences | Fix reported for all | Partial | None reported |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for severity in SEVERITIES[:2] if high_critical_only else SEVERITIES:
        rows = [group for group in groups if group["severity"] == severity]
        counts = [sum(group["fix_status"] == status for group in rows)
                  for status in ("All", "Partial", "None")]
        lines.append(f"| {severity} | {len(rows)} | "
                     f"{sum(group['occurrences'] for group in rows)} | "
                     f"{counts[0]} | {counts[1]} | {counts[2]} |")
    priority = [group for group in groups if group["severity"] in ("CRITICAL", "HIGH")]
    lines.extend([
        "", "### Critical and high findings (first 30, fix reported first within severity)", "",
        "| Severity | Vulnerability | Package (ecosystem) | Installed | Architectures | Fix coverage | Reported fixed versions |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for group in priority[:30]:
        _, ecosystem, vuln, package, installed = group["key"]
        values = (group["severity"], vuln, f"{package} ({ecosystem})", installed,
                  ", ".join(sorted(group["arches"])), group["fix_status"],
                  "; ".join(sorted(group["fixed_versions"])) or "—")
        lines.append("| " + " | ".join(map(cell, values)) + " |")
    if not priority:
        lines.extend(["", "No critical or high findings reported."])
    if len(priority) > 30:
        lines.extend(["", f"{len(priority) - 30} additional critical/high findings: see raw JSON artifacts."])
    lines.extend([
        "", "Fix coverage means a fixed version was reported for all, some or none of the "
        "observed occurrences; it does not establish that the upgrade is available or safe.",
        "These are build-image findings, not a production inventory. Review the original "
        "per-architecture Security alerts and raw JSON artifacts for complete details.", "",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arch in ARCHES:
        parser.add_argument(f"--{arch}", required=True, type=Path)
    parser.add_argument('--high-critical-only', action='store_true')
    args = parser.parse_args()
    try:
        reports = {arch: json.loads(getattr(args, arch).read_text()) for arch in ARCHES}
        groups = summarise(reports)
        if args.high_critical_only and any(g['severity'] not in SEVERITIES[:2] for g in groups):
            raise ValueError('Candidate report contains findings outside CRITICAL/HIGH scope')
        print(render(groups, high_critical_only=args.high_critical_only))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        parser.exit(1, f"Incomplete or invalid Trivy reports: {exc}\n")


if __name__ == "__main__":
    main()
