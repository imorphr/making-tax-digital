# Making Tax Digital Agent Guide

## Purpose
This repository is a Frappe app that enables UK MTD VAT filing from ERPNext.

## Session Start Rule
- At the beginning of every new session, review specs under `specs/` before implementing changes.
- Use `specs/index.md` to find the right spec, then read `specs/01_overview.md` first, followed by topic-specific spec files in sequence order.

## Specs

### Location
- All specs live in the `specs/` directory at the repository root.

### Naming
- Each spec file name starts with a two-digit sequence number, followed by an underscore and a snake_case topic slug.
- Example: `01_overview.md`, `02_mtd_connector_subscription.md`.

### Index
- Maintain `specs/index.md` as the catalogue of all specs.
- Every spec file in `specs/` must have a corresponding entry in `specs/index.md`.
- When adding, renaming, or removing a spec file, update `specs/index.md` in the same change.

### Content
- Do not include a **Module Map** section in spec files. Specs describe behaviour and requirements, not file-to-responsibility mappings.

## Tasks

### Location
- All implementation tasks live in the `specs/tasks/` directory.

### Naming
- Each task file name starts with a two-digit sequence number, followed by a hyphen and a kebab-case topic slug.
- Example: `01-mtd-connector-subscription.md`, `02-mtd-connector-persisted-subscribe-setup.md`.

### Index
- Maintain `specs/tasks/index.md` as the catalogue of all tasks.
- Every task file in `specs/tasks/` must have a corresponding entry in `specs/tasks/index.md`.
- When adding, renaming, or removing a task file, update `specs/tasks/index.md` in the same change.

## Docs

### Location
- All supplementary documentation lives in the `docs/` directory at the repository root.

### Naming
- Each doc file name starts with a two-digit sequence number, followed by an underscore and a snake_case topic slug.
- Example: `01_getting_started.md`, `02_deployment.md`.

### Index
- Maintain `docs/index.md` as the catalogue of all docs.
- Every doc file in `docs/` must have a corresponding entry in `docs/index.md`.
- When adding, renaming, or removing a doc file, update `docs/index.md` in the same change.

### User documentation

#### Location
- End-user documentation lives in the `docs/user_docs/` directory.

#### Naming
- Use the same naming convention as other docs: a two-digit sequence number, followed by an underscore and a snake_case topic slug.
- Example: `01_user_guide.md`.

#### Index
- Maintain `docs/user_docs/index.md` as the catalogue of all user docs.
- Every doc file in `docs/user_docs/` must have a corresponding entry in `docs/user_docs/index.md`.
- When adding, renaming, or removing a user doc file, update `docs/user_docs/index.md` in the same change.

#### Images
- Images referenced in user documentation live in `docs/user_docs/images/`.

## Technology
- This app uses Frappe framework and it is dependent on ERPNext app
- For any changes try to do it in frappe native way (idiomatic way). 
- Frappe has Backend language as Python.
- Frappe has Frontend language as JavaScript.

## Code style
- Use spaces for indentation, not tabs.

## HMRC References
- When implementing or validating HMRC-facing behavior, consult official HMRC documentation and API documentation as needed.
- HMRC Developer Hub: `https://developer.service.hmrc.gov.uk/`
- HMRC API Documentation Index: `https://developer.service.hmrc.gov.uk/api-documentation/docs/api`
- HMRC VAT MTD API: `https://developer.service.hmrc.gov.uk/api-documentation/docs/api/service/vat-api/1.0`
- HMRC VAT MTD end-to-end service guide: `https://developer.service.hmrc.gov.uk/guides/vat-mtd-end-to-end-service-guide/`

## Unit Testing

### Testing Scope
- It is always good practice to write unit tests for changes. And always we should try to cover 100% python code by unit tests.

### Test Type Constraints
- Write **only Python unit tests**.
- Ignore JavaScript unit tests.

### Python Test Standards
- Use `FrappeTestCase` as the base class for test cases unless explicitly told to use different base class.
- Use assertion methods provided by `FrappeTestCase` (for example: `self.assertEqual`, `self.assertTrue`, `self.assertIn`, etc.).

### Naming and Location Conventions
- Place DocType tests in the same DocType folder. That is how frappe creates the test files for DocType.
- Test file names must start with `test_` and use snake_case.
- Test classes should use `Test<ClassOrFeatureName>` naming and inherit from `FrappeTestCase` as mentioned earlier.
- Test methods should use `test_when_<behavior_or_scenario>_then_<result_or_error>` naming.

### Default Behavior
- When asked to add tests for change, follow the above rules by default unless explicitly overridden in the request.

### How To Run Python Unit Tests (This Project)
- Environment: run tests inside the Frappe dev Docker container.
- Required runtime inputs:
  - Docker container ID (or container name)
  - Frappe site name
- If container ID or site name is not provided in the request, ask for them before running tests.
- Enable tests on the site (if needed):
  - `docker exec -i <container_id_or_name> bash -lc 'cd /workspace/development/frappe-bench && bench --site <site_name> set-config allow_tests true'`
- Run all Python tests for app:
  - `docker exec -i <container_id_or_name> bash -lc 'cd /workspace/development/frappe-bench && bench --site <site_name> run-tests --app making_tax_digital`
- Run a specific Python test module:
  - `docker exec -i <container_id_or_name> bash -lc 'cd /workspace/development/frappe-bench && bench --site <site_name> run-tests --app making_tax_digital --module <module_file_path>'`
- Prefer running targeted modules while developing tests for faster feedback. At the end, run all tests for the app.

## Commit Messages
- Follow the Conventional Commits guideline when creating commit messages.
- Reference: `https://www.conventionalcommits.org/`
