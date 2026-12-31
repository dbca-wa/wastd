.. _dev-docs:

***********************
Developer documentation
***********************

This chapter is targetted at developers and those who would like to understand
the underlying data model.

In this chapter, we will discuss:

* the data model - what data can WAStD handle?
* the admin - manual data entry, validation, widgets
* the API - programmatic data retrieval and query
* the custom User app
* remaining modules of the observations app
* design smells


.. _design-smells:

Design smells
=============
Let's start this chapter with early design decisions that could be refactored to be improved.

Unique identifiers
------------------
Fields with unique identifiers are called ``name``. The word ``name`` is overloaded.
The mixin class ``shared.models.CodeLabelDescriptionMixin`` brings three fields:

* code  - a unique, short, URL-safe short code
* label - a human-readable label
* description - a longer, comprehensive, complete description

Smell: inconsistent use of "name", "label", for unique identifiers across the codebase and docstrings.

Legacy sources
--------------
Two competing ways of tracking an upstream point of truth:
``shared.models.LegacySourceMixin`` and per model ChoiceField lookups.
The underlying value is either a SmallInt (quick lookups, but incomrehensive to the user), or a short string.

Smell: refactor to use ``shared.models.LegacySourceMixin``. Mind that R package wastdr and ETL pipelines need to be updated too.

Hard-coded lookups
------------------
Hard-coding lookups prevents data corruption by over-eager admin users.
Since we have much higher code churn than data model churn, these lookups are easy enough to maintain.

Smell: where to define lookup dicts - currently mixed in ``observations.models`` at both top level and model level.

.. _extend-app:

Extending the application
=========================

ObservationGroup
----------------

TFA, TFL, TEC paper forms contain further observation groups, which
are reviewed and evaluated for trustworthiness separately.

Each group becomes a model in TSC, inheriting from ``occurrences.models.ObservationGroup``.
WAStD can add new instances of ``Observation``.

* Model: add model to ``occurrences.models`` inheriting from ObservationGroup.
* Migration: create, run in dev.
* Form: create form for use in admin and views.
* Admin: add Inline and standalone admin.
* Views: CreateView, UpdateView. DetailView is that of related encounter.
* URLs: create and update URLs. Add ``update_url`` to model.
* Templates: card template for obsgroup model, add "create" link to either CAE/TAE detail template where applicable.
* Tests: Create sample instances, view on detail page. Call create and update urls.
* Docs: Migrate legacy docs on how to fill in the obsgroup sections.
* DevOps: git, docker, deploy, migrate.


.. _data-model:

Data model
==========
WAStD is designed to handle biological
observations of any kind which happen during an encounter.

Both Encounters and Observations are polymorphic (database table inheritance)
and share one primary key, while allowing for different fields for child models.

E.g., AnimalEncounters are Encounters (where, when, observed by, recorded by)
with an Animal (species, sex, maturity, health). The combination of Animal
attributes can determine which subsequent Observations are required.

Following this "mix&match" approach, e.g. an AnimalEncounter with a dead turtle
will be a "Turtle Stranding" encounter, requiring TurtleMorphometricObesrvations,
DistinguishingFeatureObservations, TurtleDamageObservations etc.

An AnimalEncounter with a nesting (= female, mature) turle will be a "Turtle
Tagging" encounter, which requires a TurtleNestObservation, plus the above
types of observations.

Both encounters will share MediaAttachments (photos, scanned field data sheet)
and (if appropriate) TagObservations (flipper / PIT / satellite tags, biopsy
samples etc.).

.. image:: datamodel.png
     :alt: WAStD data model

`observations.models` Module
---------------------------------------

Admin
=====
We're using a nicely styled admin to let trained data entry operators and
curators add and update data.

Also, data analysts can search, filter, and export data from here.


`observations.admin` Module
---------------------------------------

API
===
The API is intended for programmatic access to data, mainly to batch-import
and batch-export.

The rest
========
This concludes the documentation of the key features.
The following sections document the remaining modules for completeness' sake.

`users` app
----------------------
WAStD's custom user package, courtesy of pydanny's django project template.

`observations` app
-----------------------------
Remaining modules of the observations package are documented here.

===================================
Project delivery: ticking the boxes
===================================

This chapter closes the development circle by pairing functional requirements with
corresponding functional, unit and view tests.
The tests are documented inline with the requirements they cover; the documentation
is extracted in the build process and shown below.

This chapter should read to business owners as a walk-through of their business processes.
Ideally, all requirements from the detailed requirements analysis find their counterpart in the following section.

Tests are structured into:

* Unit tests: the basics
    * data structure (model X must have field Y),
    * model functions (string representation of model X must include field Y)

* View tests: the boring bits
    * Do all pages load?
    * Do named URLs work?
    * Are all required page HTML templates in place?
    * Do all view functions work?

* Functional tests: the meat and potatoes
    * Business logic: following real-world scenarios
    * Permissions: which role can see / do what when?
    * Conditions: what needs to be done and present before a step can be executed?
    * Consequences: what will happen if I hit this button?


Database integration test conventions
=====================================

How to run
----------

* Normally no local database setup is required. Open or update a PR targeting
  main or develop that changes Docker/runtime dependencies, CI scripts,
  WAMTRAM2, marine mammal incidents, users or shared WAStD settings.
  Inspect the Docker PR validation workflow under the PR Checks tab.
  The AMD64 job runs the SQL Server and PostGIS integration tests; the ARM64
  job validates its native runtime and image but skips SQL Server integration.
* To repeat a run, use the existing Actions rerun controls. To run the suite
  on an eligible repository branch outside a PR, use Actions > Docker PR
  validation > Run workflow. A fork PR can trigger checks by updating its
  branch; manual dispatch availability depends on repository permissions.
* For an optional PostGIS-only local check, use Docker and a disposable
  environment. From the repository root, if Docker is available, run::

      docker build --pull --tag wastd:pr-validation .
      bash scripts/ci/run-database-integration.sh postgis

  The script uses fixed temporary container/network names, so do not run it
  concurrently with another instance. SQL Server Developer runs in the
  authorised isolated CI environment; do not enable it on other environments
  without the appropriate licence authorisation.

When to add or update a test
----------------------------

* Add a focused regression test for a bug fix or new/changed business workflow.
  Start with a unit or Django view test; add a database integration scenario
  when it needs actual SQL Server/PostGIS behaviour, relations, persistence,
  GIS operations, or cross-component interactions.
* A routine dependency bump normally reuses the existing scenarios; add a
  targeted test if release changes affect behaviour outside existing coverage.
  Do not copy the entire suite or create a PR-specific test script.
* Keep related scenarios in ``scripts/ci/test-database-integration.py`` for
  now, following ``run_wamtram`` and ``run_incident``. Factor into smaller
  modules only when the suite grows enough to justify it.
* Start from a deterministic synthetic fixture, exercise the actual Django
  URL/view and form or API, assert the HTTP status and relevant user-visible
  response, then reload and verify persisted database or file state. Cover
  failure paths (validation/permissions/CSRF as relevant), not just HTTP 200.
* Use the appropriate database alias; add only necessary model tables to the
  fixture, including required relationships. Never use production data,
  connection strings, user credentials, real personal information or external
  services. Use synthetic users with the intended permissions; use a
  non-superuser for authorisation tests.

Definition of done
------------------

The PR identifies the test scenarios changed (or says existing tests are
sufficient), links the successful CI run, explains any coverage gaps, and
includes a readable assertion that would fail if the expected behaviour
regressed. Keep assertions deterministic, independent and meaningful.
Failures must fail CI, not be bypassed or suppressed. Review the report
before merging; continue to use targeted manual UAT for real-user workflows
and production-specific behaviour not represented by the synthetic fixture.

Phase 3: Automated browser end-to-end testing (planned)
=======================================================

Owner: Liz / WAStD development team. Status: planned, not implemented.
The objective is to replace repeatable manual Docker-based UAT with
a small, maintainable set of browser-to-database regression tests.
Keep exploratory testing and business-owner acceptance for new or
changed workflows. Do not aim for exhaustive UI coverage.

Existing coverage (Phases 1 and 2)
----------------------------------

* Django unit/view tests and native Docker smoke/readiness checks.
* ``scripts/ci/test-browser-regression.mjs``: real headless Chrome, extracted
  JavaScript and synthetic HTML with mocked requests; not a live browser-to-DB
  test.
* ``scripts/ci/run-database-integration.sh`` and
  ``scripts/ci/test-database-integration.py``: real candidate image, PostGIS,
  SQL Server through ODBC, actual Django views and templates via Django's
  test client, and persisted synthetic data.
* ``.github/workflows/docker-validation.yml``: native AMD64/ARM64 validation;
  SQL Server integration on AMD64 only. Dependency and container scanning
  remains separate from functional acceptance.

Implementation backlog
----------------------

The following are suggested implementation order and acceptance criteria.
Use the existing tests as the starting point, not a parallel test framework.

.. list-table::
   :header-rows: 1
   :widths: 12 38 50

   * - Priority
     - User journey
     - Acceptance criteria
   * - P0
     - Isolated test environment and real browser login
     - Start the PR candidate image, seed deterministic synthetic fixtures,
       log in through the real login form, reach an authenticated page, and
       demonstrate clean teardown on success and failure.
   * - P0
     - WAMTRAM2 observation samples
     - Open an existing observation, add/edit/delete samples using the UI,
       save, reload the page and verify changes in the synthetic SQL database.
       Exercise literal text rendering and CSRF protection.
   * - P0
     - WAMTRAM2 batch creation and entry deletion
     - Verify preview dates and codes, create two batches, check persisted
       dates and organisation assignments, then confirm deletion through the
       UI and verify that the entry is removed. An incorrect confirmation
       must not delete the record.
   * - P0
     - Marine mammal incident
     - Create an incident with a GIS point, upload a small synthetic file,
       edit/remove an attachment, reload, and verify database/file persistence
       and CSV export contents.
   * - P1
     - Role and organisation permissions
     - Use synthetic users in different organisations; validate allowed and
       denied view/edit/export operations through real UI and server responses.
       Do not rely on a superuser for permission tests.
   * - P1
     - High-value search and filtering
     - Test representative list/search filters and an invalid or empty result;
       verify that expected records are returned and unexpected records are not.
   * - P2
     - Additional business workflows
     - Add a small test for each recurring regression or frequently repeated
       manual UAT case. Prioritise with the business owner; do not automate
       every page merely for coverage.

Development and CI approach
---------------------------

1. Reuse the existing isolated database setup, candidate image, ORM fixtures
   and synthetic file storage. Extract reusable seed/cleanup helpers only
   where needed. Seed independent data for each scenario and ensure tests
   can run in any order. The current WAMTRAM2 fixture represents selected
   Django-model tables, not the full legacy schema or stored procedures.
2. Run the real application with the same image and runtime dependencies
   that the PR validates. Expose the application to the browser only on an
   isolated CI network or runner loopback; never publish database ports.
   Exercise actual navigation, forms, JavaScript and HTTP responses, not
   intercepted/mock API responses.
3. Reuse existing headless Chromium/browser tooling where practical.
   If reliable live UI automation requires a browser framework such as
   Playwright, propose a small pinned implementation for review first;
   do not add one merely to duplicate existing tests.
4. Use stable accessible names/labels or small explicit test IDs, not
   coordinates or fragile layout selectors. Wait for actual response/UI
   state instead of arbitrary sleeps. Assert both visible user results
   and durable state (reload plus database/file verification where relevant).
5. Integrate a single initial AMD64 E2E job with the existing Docker PR
   validation, using the already-built candidate image if possible.
   Trigger for covered app/settings/dependency/runtime paths and manual
   workflow dispatch; retain faster unit tests and smoke tests for other
   changes. Add broader browser/architecture coverage only when justified.
6. Capture concise failing-step output and screenshots/browser trace or
   console output as CI artifacts, ideally only on failure. Use synthetic
   fixtures and scrub credentials; use bounded timeouts and short artifact
   retention. A missing, timed-out or failed required test must not be
   reported as a successful run.

Safety and scope boundaries
---------------------------

* Use only disposable synthetic CI databases and data, with fresh runtime
  credentials. Never copy production records, use production credentials,
  connect to real WAStD/WAMTRAM servers or trigger deployments.
* SQL Server Developer Edition is for isolated non-production CI testing
  only, subject to the existing explicit EULA gate.
* No external identity provider, email, cloud storage, or production
  service integration is required for the initial suite.
* Do not change code-scanning thresholds, auto-merge policy or branch
  protection as part of this test development plan.
* A green E2E suite does not prove complete production compatibility.
  Legacy SQL Server versions/schema, triggers and stored procedures,
  production TLS/networking and operational UAT need separate validation.

Definition of done (initial Phase 3 milestone)
----------------------------------------------

* All four P0 journeys pass in a clean AMD64 PR CI run without real data
  or manual Docker setup; the same suite can be started manually in CI.
* Subsequent reruns produce reproducible results; an intentionally broken
  assertion fails the job and yields a useful diagnostic artifact.
* Existing unit, DOM, browser regression, database integration and Docker
  checks remain intact and passing. The initial suite should be small;
  target under five additional minutes once runtime/fixtures are ready,
  measure actual duration and record any exception.
* The team can add one new scenario using documented seed, run and
  cleanup conventions; test names describe the user's expected outcome.
* Publish the initial E2E implementation in a separate PR for review,
  with the CI link, covered journeys, observed runtime and known gaps.
  Do not merge solely because the new tests pass.

Maintenance: add regression scenarios alongside fixes or new high-value
features. Review failures for actual regressions rather than masking
flaky tests with automatic retries. Keep manual UAT for nuanced user
experience, business acceptance and production-specific behaviours.

WA Strandings and WA Sea Turtles
================================

Observations
------------
`observations.tests` Module

Users
-----
`users.tests` Module
