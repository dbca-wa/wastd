# Security Policy

The Department of Biodiversity, Conservation and Attractions (DBCA) takes the
security of our software products and services seriously, which includes all
source code repositories managed through our GitHub organisation
[dbca-wa](https://github.com/dbca-wa).

This repository takes guidance relating to Secure Software Development from the
[WA Government Cyber Security
Policy](https://www.wa.gov.au/government/publications/2024-wa-government-cyber-security-policy).

If you believe that you have found a security vulnerability in any DBCA-managed
repository, please report it to us as described below.

## Reporting a vulnerability or security issue

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report any security vulnerabilities to
[cyber@dbca.wa.gov.au](mailto:cyber@dbca.wa.gov.au).

You should receive a response within 1-2 business days. If for some reason you
do not, please follow up via email to ensure we received your original message.

Please include the requested information listed below (as much as you can provide)
to help us better understand the nature and scope of the possible issue:

- Type of issue (e.g. buffer overflow, SQL injection, cross-site scripting, etc.)
- Full paths of source file(s) related to the manifestation of the issue
- The location of the affected source code (tag/branch/commit or direct URL)
- Any special configuration required to reproduce the issue
- Step-by-step instructions to reproduce the issue
- Proof-of-concept or exploit code (if possible)
- Impact of the issue, including how an attacker might exploit the issue

This information will help us triage your report more quickly. Please note that
we prefer all communications to be in English.

## Updates related to security issues

Updates and patches to this project which are related to identified security
issues will be undertaken with reference to the "Patch applications" mitigation
strategy as part of the [Essential Eight Maturity
Model](https://www.cyber.gov.au/acsc/view-all-content/publications/essential-eight-maturity-model).
In practice this means that patches, updates or mitigations for security
vulnerabilites will be applied on an ongoing basis during the normal development
cycle. In general we aim to apply mitigations within two weeks of release, or
within 48 hours if an exploit exists.

## Automated monitoring of security issues

This repository makes use of automated scanning to check for known security
issues within software dependencies and built outputs. Where security issues
are identified within project dependencies and/or outputs, updates to mitigate
those issues will be incorporated into our normal development cycle and
mitigated as soon as practical.

### Dependency and container scan operations

- **Pull requests:** OSV-Scanner compares `uv.lock` to the target branch
  (`main` or `develop`), reporting newly introduced known vulnerabilities.
  Existing findings should be triaged separately. A failed comparison or new
  finding fails the dependency scan check; repository rulesets determine
  whether the check is required for merge.
- **Daily:** full lockfile scanning runs on the default branch; the
  multi-architecture image build scans OS and language packages for both
  linux/amd64 and linux/arm64 using the exact image digests. Image scans also
  run after applicable pushes and manual builds. Findings do not by
  themselves fail the image workflow; scanner or reporting failures do.
- **Weekly:** Dependabot proposes Python, GitHub Actions and Docker dependency
  updates. Review update PRs and require appropriate tests before merging.

Use GitHub Security / Code scanning for individual findings and the Actions
run summary for a per-architecture severity and fix-availability overview.
Counts are occurrences per scan target and should not be added across
architectures as unique CVEs. Scanning the newly built images does not prove
that the same image is deployed in production or that all third-party OS
packages are covered.

During triage, check whether the finding affects deployed versions, whether
an exploit or fix exists, and assign an owner and due date in the approved
internal tracking system. Apply the mitigation targets above, record any
approved time-limited exceptions and verify remediation with a fresh scan
and deployment confirmation. Do not create public vulnerability-tracking
issues or publish sensitive diagnostic details.
