# Overview

## Purpose
This repository is a Frappe app that enables UK MTD VAT filing from ERPNext.  
Use this guide when changing behavior, adding features, or generating specs.

## Capability Areas
- Configuration and bootstrapping:
  - HMRC environment selection (sandbox vs production)
  - App installation defaults and required records
- Authentication and authorization:
  - Connected App OAuth initiation
  - Company-level MTD connection mapping
  - Access-token retrieval and validity checks
- HMRC integration:
  - VAT API endpoint calls
  - Request/response handling and error translation
- Fraud prevention compliance:
  - Client/vendor header construction
  - IP-chain/public-IP resolution
  - MFA-derived header metadata
- Box filter configuration:
  - Company-specific filter setup per HMRC VAT box
  - Saved filters are the source of truth for box-wise data selection during return preparation
- VAT return domain:
  - Obligation sync into return records
  - Return preparation, submission, and receipt persistence
- Reporting and traceability:
  - Hierarchical VAT report generation
  - Box/account/entry/item-level evidence
- Frontend behavior:
  - Form/list/report actions for sync, prepare, submit, and review flows

## Core Business Flow
1. Connect company to HMRC using Frappe Connected App.
2. Configure company-specific VAT box filters.
3. Sync VAT obligations from HMRC into local VAT return records.
4. Prepare return:
   - Resolve company box filters and apply them box-by-box.
   - Pull GL/invoice data per box.
   - Persist evidence rows.
   - Compute and round box totals.
5. Submit to HMRC:
   - Include fraud prevention headers.
   - Submit finalised payload.
   - Persist receipt metadata.
6. Later sync can move records to `Fulfilled` based on HMRC status.

## Cross-Spec Navigation
- Auth and token lifecycle: `specs/hmrc-auth.md`
- Fraud headers and network metadata: `specs/fraud-prevention-headers.md`
- Company box filter configuration: `specs/company-box-filter-settings.md`
- Obligation synchronization: `specs/obligation-sync.md`
- Return preparation and box logic: `specs/vat-return-preparation.md`
- Submission and receipt persistence: `specs/vat-return-submission.md`
- Test policy: `specs/test-policy.md`
- Known functional/test gaps: `specs/known-gaps.md`
