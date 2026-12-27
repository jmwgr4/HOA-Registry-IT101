# Client Validation Improvements

This patch builds on `HOA-Registry-IT101-client-validation-fixes-v2.zip` and preserves the existing Django apps and record relationships.

## Household and member management

- Household occupants remain records attached to a dated awardee assignment; a household/family member is eligible to act as a payment representative.
- The old `REPRESENTATIVE` membership-assignment relationship is not offered. The payment field `paid_by_type=REPRESENTATIVE` remains because it identifies who physically handed over the cash; it is not a separate property-assignment role.
- `Occupant.is_current_heir` identifies the household's current heir. A current heir must also be marked as a family member, and only one current heir is allowed per assignment.
- The Properties household screen supports adding, editing, and ending (removing from the current list) household records. Ending preserves historical occupancy.
- Property and member profiles use date-effective assignment filters so a row with a future end date remains current until that date.

## Property registration and assignment

- New property entry remains Block Number and Lot Number only. Legacy address fields are retained in the model for compatibility but excluded from forms/API/admin and not displayed as identifiers.
- `date_first_occupied` and `date_constructed` are DateFields with date inputs. Old year-only columns remain for historical records; no arbitrary month/day is invented for old years.
- Awardee and owner are the same person under HOA rules. The Awardee assignment identifies the single owner of a lot; there is no separate legal-owner record or PropertyOwnership model.
- Because Awardee and Owner are synonymous, a member cannot have overlapping AWARDEE/owner assignments for two lots. A non-awardee household/resident assignment on another property does not make that person the owner of that property. Duplicate overlapping assignments for the same member/property pair remain prohibited. Household members and the current heir are stored as occupants under the awardee assignment, not as additional owners.
- Model/form validation checks overlapping effective-date ranges for one AWARDEE/owner lot per member, one awardee per lot, duplicate member/property assignments, primary contacts, and current-heir periods. HTML assignment creation calls `full_clean()` before saving. API serializer creation/update also calls `full_clean()`. Property and member screens display the Awardee/Owner from the assignment history.
- Migration `properties.0010_validate_effective_date_overlaps` checks existing assignment and current-heir periods. Migration `properties.0011_awardee_is_the_owner` consolidates legacy `OWNER` assignment rows and `PropertyOwnership` history into `AWARDEE` assignments, then removes the redundant `PropertyOwnership` model. If the former owner and awardee data disagree for overlapping periods, it stops and lists the conflicting records rather than guessing or rewriting financial history.
- Database partial unique constraints still protect the normal open-ended current records. Arbitrary date-range exclusion constraints are not portable to SQLite; all application write workflows therefore also validate the date ranges before saving.

## Outstanding balances

- Confirmed `PaymentAllocation` is the link between a payment and an assessment. A receipt is evidence of a payment document and does not, by itself, settle any assessment.
- Shared balance calculations use confirmed allocations and non-payment ledger adjustments; payment ledger credits are not subtracted twice.
- The Outstanding Balances report includes positive balances and reports quality issues such as confirmed issued receipts without allocations, missing payment ledger postings, and allocation mismatches.
- The report displays the current responsible awardee and Block/Lot. Historic assessment and ledger records are not rewritten.

## Payment representative

- Payment choice remains Awardee or Representative.
- Any current household/family member is a valid representative even when `can_pay_dues` is false. Other occupants must have `can_pay_dues=True`.
- Representative choices are limited to the selected awardee's current household/occupancy assignment where the payment form is bound; backend policy validation still enforces the same relationship and date rules.

## Printable forms

- Property Registration's blank template includes Date First Occupied and Date Constructed as date fields.
- The existing association logo and branded header are retained.
- No `DRAFT TEMPLATE` / `Provisional Document` disclaimer is shown. The accurate internal-record note remains so internal forms are not mistaken for government-issued forms or tax invoices.
- Blank PDF forms were rendered using the current PDF generator and checked with `pypdf`; the five standard blank forms each fit on one A4 page in this verification run.

## Migrations and local verification

Back up the local database before migrating. Run:

```bash
python manage.py migrate
python manage.py makemigrations --check --dry-run
python manage.py check
python manage.py test
```

If `properties.0010_validate_effective_date_overlaps` or `properties.0011_awardee_is_the_owner` reports conflicts, review the listed member/property/record IDs. Confirm the correct Awardee/Owner with the HOA records, then resolve the assignment history without deleting financial history. Do not bypass the migration precheck.

## Validation performed for this package

- Python `compileall`: passed.
- Python AST parsing of source files: passed.
- Blank-form PDF rendering: all five forms verified at one A4 page.
- ZIP integrity check: performed before delivery.
- Django runtime checks, migrations, and database-backed tests were not run in the packaging environment because Django is not installed there. They must be run in the project's configured virtual environment.
