# Client Validation Changes

This package contains the client-requested changes for the Pinamanculan Subdivision Homeowners Association, Inc. HOA Registry.

## Property registration

- The user-facing property registry now identifies each property using **Block Number** and **Lot Number** only.
- House/unit number and street are not shown in the Property form, property detail page, Property API serializer, search fields, or Property Admin form.
- Existing legacy address columns are retained in the database/model for compatibility; they are not used as property identifiers. Do not manually delete old columns or old data without a separate approved data cleanup.

## Assessment identification

- Assessment forms identify the accountable person as **Member / Awardee**, followed by Block and Lot for disambiguation.
- The Assessment still has a foreign key to Property. This is intentional: title eligibility and ledger history belong to the property, while the member is resolved from the dated awardee assignment.
- Assessment lists, details, API display fields, and report exports show the member/awardee name with the property Block/Lot reference.

## Payment made by

- Payment entry provides **Awardee** or **Representative** as the person who physically made the payment.
- The account holder remains the awardee/payer attached to the liability.
- A representative must be an active Occupant linked to the current awardee assignment and have `can_pay_dues=True`. The representative does not have to be a family member if the HOA has authorized that person.
- The payment record stores the account holder, payment type, actual payer/representative name, and relationship.

## Outstanding dues after succession

- On succession, unpaid balances for previously verified assessments are moved to the heir/successor using paired ledger entries: a credit to the previous awardee account and a debit to the successor account.
- The original assessment and original charge remain unchanged. The transfer is traceable through `SUCCESSION_TRANSFER` ledger entries.
- The successor can pay inherited outstanding assessments and future assessments. Future charges are posted to the awardee responsible on the assessment verification date.
- Fully paid or unverified assessments are not transferred as outstanding debts. The system does not change unrelated opening balances or general adjustments automatically.
- For historical succession records already in the database, first run a read-only preview:

  ```bash
  python manage.py transfer_inherited_assessment_balances
  ```

  Inspect the output against verified client records. Only after confirming the preview, apply it with an authorized President account:

  ```bash
  python manage.py transfer_inherited_assessment_balances --apply --recorded-by <president-username>
  ```

  For a chain of multiple historical successions, apply in chronological order. Back up the database first. Do not run the apply command until each transfer amount and successor is verified.

## Downloadable forms

- The blank and completed PDF forms use the supplied HOA logo.
- The PDF header reads **PINAMANCULAN SUBDIVISION / HOMEOWNERS ASSOCIATION, INC.**
- Documents are marked as internal HOA records and not government-issued forms or tax invoices.
- Property Registration templates use Block and Lot only. Assessment and Payment templates show the accountable member and payment-made-by information.

Logo asset: `static/image/pinamanculan_hoa_logo.png`.

## Database migrations

This package includes migrations adding the payment-made-by field and the succession transfer ledger source type, plus the AWARDEE assignment relationship choice. From the project directory, run:

```bash
python manage.py migrate
python manage.py check
python manage.py test
```

Back up the existing database before migration. The migration does not automatically move old unpaid liabilities; historical succession transfers are handled by the preview/apply management command above.

## PostgreSQL

SQLite remains suitable for local development and a controlled demonstration. PostgreSQL is recommended for a live multi-user HOA deployment, especially on cloud/serverless hosting, because the database must be persistent and handle concurrent transactions reliably. The project requirements include the PostgreSQL driver. Use a separate PostgreSQL test database to validate all migrations and workflows before production.

## Validation limitation

The package was statically checked with Python compilation in the preparation environment. Django and its third-party dependencies were not available for running the project's Django checks, migrations, database tests, or rendering the PDFs in this environment. Run the commands above in the project's configured virtual environment before deploying.
