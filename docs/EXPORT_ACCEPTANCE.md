# Backend milestone: export acceptance and Vercel preparation

## Baseline inspected
Source: supplied HOA-Registry-IT101-main.zip (not the live GitHub working tree). Baseline on Python 3.12 / Django 5.2.20: 41 tests passed, 14 model default field warnings and migration drift (AutoField versus original BigAutoField). Explicit DEFAULT_AUTO_FIELD is now BigAutoField, matching existing migrations; no model or migration files changed.

## Audit findings and corrections
| Area | Baseline | Changes/validation |
| --- | --- | --- |
| Member/lot/payment PDF | Duplicate member-row loop; implicit column widths; no confirmed/void amount totals | Render records once using the service results, fixed widths, repeated headings, PHP summary, payment IDs and date scope. |
| Additional reports | Financial ledger slug was commented out; filters could raise ValueError for impossible dates | Re-enable ledger; require valid inclusive dates; display effective report scope, summary, and historical-reconciliation notice. |
| Excel | User text implicitly interpreted as formulas or links; missing payment/period summary | Disable automatic interpretation, explicitly write strings, typed dates and amounts, separate Summary worksheet, filters/frozen headers and empty message. |
| Print views | Filter controls hidden in print, but period could disappear and navigation missing | Add period and summary, legal-landscape print styling and accessible report directory/sidebar links. |
| Forms | Existing five provisional types; IDs could raise conversion errors for Unicode or huge values; long text/layout susceptible to overflow | Keep exact form types and mappings; validate record IDs; retain internal/provisional and not-tax-invoice label; improve page layout/signature group, retain optional values. |
| Access | Mixed staff decorators | Consistent active staff-only report/forms access, GET only, no-store caching for sensitive downloads. |
| Deployment | Local SQLite only; singular requirement.txt; no STATIC_ROOT; DEBUG default True | Add Vercel-ready settings, canonical dependency manifest, Python 3.12, external PostgreSQL when DATABASE_URL set, exact trusted hosts/CSRF/HTTPS, static collection; local SQLite unchanged. |

## Verified report inventory
Under /reports/exports/SLUG/{print,pdf,excel}/ — all 18 routes return valid output for authorized staff with synthetic records and empty data.
| Slug | Print | PDF | Excel |
| --- | --- | --- | --- |
| member-lot-payments | PASS | PASS | PASS |
| property-register | PASS | PASS | PASS |
| assessment-register | PASS | PASS | PASS |
| outstanding-balances | PASS | PASS | PASS |
| collection-register | PASS | PASS | PASS |
| financial-ledger (both dates required) | PASS | PASS | PASS |

Under /reports/forms/SLUG/{blank,completed}.pdf — all tested; completed requires record_id.
All five form types passed PDF parsing and label/mapping validation: member-registration, property-registration, membership-assignment, assessment-request, payment-record. All ten representative outputs fit one A4 page.

## Regression evidence
- Original tests: 41 passed. New tests: 12 (nine export/form and three isolated deployment settings tests). Final test suite: 53 passed.
- manage.py check: 0 issues.
- manage.py makemigrations --check --dry-run: No changes detected.
- collectstatic: 156 static files. Simulated Vercel settings with a dummy database URL passed configuration import and static collection. check --deploy: only HSTS subdomains/preload advisories (not enabled without domain review).
- Parsed all six XLSX workbooks with openpyxl; checked every data row and summary against existing services, numeric amounts, typed payment/assessment dates, sheet names, widths, filters, frozen headings, and no formula/hyperlink evaluation. Explicit tests include '=1+1', '{=1+1}', and 'https://example.test/not-a-link'.
- Opened all six generated report PDFs and all ten form PDFs with pypdf/PyMuPDF, rendered pages, and visually reviewed representative synthetic outputs. Long-text and multi-page stress reports rendered (10-page member register, 3-page assessment register) with repeated headings and row splitting. Reviewed six HTML print pages rendered to PDF with WeasyPrint; system Chromium executable was unavailable, so actual browser print preview is a remaining acceptance step.
- Sample expected synthetic totals: confirmed collections PHP 100.50, voided payments PHP 12.00, outstanding assessments PHP 75.25, ledger ending PHP 80.25 (opening 10.00 + charges 175.75 - collections 100.50 - adjustment credit 5.00). These are test fixtures, not client records.
- Guest access redirects; authenticated non-staff access rejected; inactive staff cannot access; POST rejected; invalid date ranges and record IDs handled, missing record returns 404. No production data used.
- To regenerate sample exports using only test fixtures:
  `$env:HOA_QA_OUTPUT = "$PWD\qa-output"; python manage.py test reports.test_export_files; Remove-Item Env:HOA_QA_OUTPUT`

## Deferred/remaining
- No changes to financial calculation/services, old entries, awardee policies, succession, refund, registration/dues rules, or payment rules. No ledger backfill or reconciliation. Financial ledger can be exported but should NOT be treated as reconciled or formally verified.
- No migration of existing SQLite data; fresh Neon demo schema only when explicitly initialized. Actual PostgreSQL/Vercel deployment and end-to-end demo require authorized accounts and team review; no GitHub push or PR was made from this workspace. The supplied patch must be checked against current main.
- Test on Microsoft Excel and actual browser print preview; openpyxl successfully opened files, but no desktop MS Excel was available. Very long Excel text is subject to spreadsheet row/cell limits; broad Unicode glyph coverage and large datasets/response limits require additional real-world validation.
- Forms are provisional internal records, not approved City Housing/DHSUD/BIR templates. Ask client for approved layouts. BIR-specific reporting must remain financial-only.
- No claim of security certification. Hosting eligibility, privacy, user access, backups, and domain HSTS configuration require review.

## Suggested PR description
**Summary:** Complete the six report exports and five Forms Library types; fix duplicate PDF rows, unblock financial ledger, secure Excel text, add report navigation and strict inputs. Add Vercel-compatible configuration for an isolated demo database while preserving local SQLite.

**Testing:** Baseline 41/41; final 53/53 (Python 3.12, Django 5.2.20), check clean, no pending migrations. Validated generated PDF/XLSX data using synthetic fixtures and print rendering. Actual Vercel/Neon smoke test and desktop Excel/browser print review pending.

**Review requests:** Check shared settings/templates/urls against latest main, verify form formats with client, review access rules, authorize separate preview demo, and do not merge until team approval.
