# Overview

## Purpose
This repository is a Frappe app that enables UK MTD VAT filing from ERPNext.  
Use this guide when changing behavior, adding features, or generating specs.

## Capability Areas
- Configuration and bootstrapping:
  - HMRC environment selection (sandbox vs production)
  - App installation defaults and required records
- Authentication and authorization:
  - MTD Connector subscription and site signing keys
  - HMRC OAuth via mtd_connector per company VRN
  - Live HMRC connection status on Company MTD Setting
- HMRC integration:
  - VAT API calls via mtd_connector proxy (obligations, submit, and check-vrn implemented; others pending)
  - Connector request/response handling and error translation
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
1. Subscribe the site to mtd_connector and connect each company VRN to HMRC via connector OAuth.
2. Configure company-specific VAT box filters.
3. Sync VAT obligations from mtd_connector into local VAT return records.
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
