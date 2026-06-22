# Fraud Prevention Headers Spec

## Objective
Ensure HMRC-required fraud prevention headers are generated, validated, and attached consistently for VAT API calls.

## Current Modules
- `making_tax_digital/api/mtd/fraud_prevention/fraud_prevention_header_builder.py`
- `making_tax_digital/api/mtd/fraud_prevention/ip_chain_analyzer.py`
- `making_tax_digital/api/mtd/fraud_prevention/server_public_ip_resolver.py`
- `making_tax_digital/api/mtd/fraud_prevention/mfa_login.py`
- `making_tax_digital/public/js/mtd_utils.js`
- `making_tax_digital/public/js/url_to_ip_resolver.js`

## Functional Requirements
1. Builder must construct all required HMRC fraud headers, including client, vendor, and connection metadata.
2. Browser-sourced values (UA, screen info, timezone, window size) must be passed from frontend and validated server-side where format rules apply.
3. Device ID must be UUID-formatted and persisted client-side (cookie).
4. Client public IP and vendor forwarded hops must derive from request chain analysis with sensible fallback behavior.
5. Multi-factor header value must be built from latest 2FA login metadata and stable unique reference hashing.
6. For sandbox diagnostics, validation-feedback endpoint must be callable without re-sending fraud headers to itself.
7. When the inbound Frappe request includes `Gov-Test-Scenario`, VAT proxy calls to mtd_connector must forward that header verbatim alongside fraud-prevention headers (sandbox test scenarios only).

## Security Considerations
1. Fraud prevention headers are compliance-critical and must be attached to protected HMRC VAT calls by default.
2. Header values containing user-identifying metadata must remain format-compliant and minimally exposed in logs.
3. Failure to resolve optional network attributes should degrade gracefully without exposing internal infrastructure details.

## Non-Goals
- Implementing network-topology-perfect client IP attribution for all proxy/VPN architectures.

## Edge Cases
- Missing client custom headers.
- Missing/invalid device cookie.
- XFF and Forwarded headers both absent or containing private-only chains.
- Third-party resolver outages (`ipify`, DNS-over-HTTPS).

## Acceptance Criteria
1. HMRC VAT API submission path includes fraud headers by default.
2. Invalid display/window header formats fail fast with validation errors.
3. Header generation remains deterministic for stable inputs.
4. Resolver failures degrade gracefully without crashing request handling.
5. Dedicated tests cover positive and key negative cases for:
   - Display header validation
   - IP chain analysis
   - MFA header generation
   - Header builder composition
