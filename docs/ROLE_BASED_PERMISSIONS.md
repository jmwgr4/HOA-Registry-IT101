# HOA Role-Based Permission Implementation

## Scope

This implementation adds role-based authorization to the existing Django HOA project. It preserves the seven existing Django applications and the current local SQLite configuration. It does not introduce PostgreSQL or change the database engine.

## Role defaults

| Role | Default access |
| --- | --- |
| President | Full HOA operational permission set, including officer administration and permission overrides. Member records are deactivated rather than physically deleted. Confirmed payments are immutable. Lots with assignment/financial history and posted assessments cannot be deleted. |
| Vice President | Same operational permissions as President except `assessments.add_assessment` and `assessments.delete_assessment`. The Vice President cannot view/change the President account or assign the President role. |
| Secretary | View and add members; view and add property/lot-list records. Cannot edit/deactivate members, edit lots, assign/end lot assignments, or manage assessments/payments. |
| Treasurer | View members, lots, assessments and payments as needed for payment recording; record cash payments; view and generate internal receipts. No member, lot, assessment or payment edits/deletes. Broad report access is withheld by default. |
| Other Officer (`OFFICER`) | Dashboard only. Individual additional permissions can be approved by a President or Vice President. |

Existing accounts whose role value is `OFFICER` remain valid after migration and are treated as Other Officers. They do not automatically inherit Secretary or Treasurer access.

## Important interpretation and safeguards

1. **Add a lot and assign a lot are separate permissions.** `properties.add_property` does not grant `properties.assign_lot`.
2. **Assessment creation and deletion are separate.** Only the President receives those permissions by default. The Vice President may edit pending/rejected records, verify/reject, cancel with a reason, and change category rates, subject to the existing workflow.
3. **Member deletion is soft deactivation.** `members.deactivate_member` changes the status and preserves historical assignments, payments, receipts and ledger history. No physical member-delete permission is granted.
4. **Lot deletion is restricted.** The API permits deletion only when the lot has no assignment, assessment, payment, ledger or financial-adjustment history. Direct Admin deletion is disabled.
5. **Confirmed payment records are immutable.** No role is granted `payments.change_payment` or `payments.delete_payment`, and these permissions cannot be delegated. Corrections must use the existing financial-adjustment/refund process. This is an audit-integrity recommendation; the HOA should confirm it as policy.
6. **Payment recording also generates an internal receipt.** Both `payments.record_payment` and `receipts.generate_receipt` are required. The Treasurer receives both by default.
7. **Financial adjustments and refunds:** President and Vice President receive the existing adjustment permission because the requested Vice President matrix says the Vice President has the same permissions as the President except assessment creation/deletion. Refund processing still requires the existing City Government authorization and actual completion references. The system does not send money.
8. **Reports:** President and Vice President receive broad report access. Treasurer report access is not granted by default because the single current report permission exposes operational/member reports as well as financial reports. A President or Vice President may grant `reports.view_reports` to a Treasurer if the HOA approves this broader visibility. A future separate financial-only report permission would be preferable if the client requires it.
9. **Secretary editing:** The request explicitly permits adding members/lots but does not expressly authorize changing existing records. The safe default is view/add only. The HOA can approve `members.change_member` or `properties.change_property` through an individual override if needed.
10. **Occupant management and awardee succession:** President and Vice President retain these permissions. Other roles do not receive them by default.
11. **Django `is_superuser` does not bypass the HOA role map.** A user's HOA permissions come from their role and approved overrides. A technical superuser with role `OFFICER` remains an Other Officer for business actions. The bootstrap President account must be explicitly assigned the President role.

## Individual permission overrides

The `accounts.UserPermissionOverride` model stores one current allow/deny decision for a staff user and permission code, with a reason, latest authorizer, creation timestamp and update timestamp.

Overrides are managed from Django Administration by accounts with `accounts.manage_officer_permissions` (President and Vice President by default). Override targets must be staff accounts and cannot be the President account. The granting/revoking actor must themselves have permission-management authority. To revoke a grant, change `allowed` to false and provide a reason; the Admin interface does not permit hard deletion of override records. This preserves the current deny decision, although it is not a complete immutable history of every edit.

Certain permissions are non-delegable:

- `accounts.manage_officers`
- `accounts.manage_officer_permissions`
- `assessments.add_assessment`
- `assessments.delete_assessment`
- `payments.change_payment`
- `payments.delete_payment`

For an Other Officer to receive Secretary-level member/lot registration access, grant all four related permissions because the pages also need the corresponding view permissions:

- `members.view_member`
- `members.add_member`
- `properties.view_property`
- `properties.add_property`

This does **not** grant lot assignment. `properties.assign_lot` must be separately approved. A permission override stores the current decision and most recent authorizer; it is not an immutable event-history ledger. If the HOA requires a permanent audit trail of every change to permission grants, add a dedicated append-only permission-audit model in a later security enhancement.

## Enforcement locations

- `accounts/permission_codes.py`: central permission catalog and role defaults.
- `accounts/permissions.py`: effective permissions, HTML view decorator, DRF permission class, and report permission checks.
- `accounts/models.py`: expanded officer role choices and individual override model validation.
- `accounts/admin.py`, `accounts/admin_site.py`, `accounts/admin_config.py`: officer administration and custom AdminSite access.
- `accounts/context_processors.py`: exposes effective permissions to Django templates.
- HTML views in `members`, `properties`, `assessments`, `payments`, `receipts`, and `reports`: named server-side permission checks.
- DRF viewsets in the same apps: per-action permission maps.
- Sensitive transaction services: payment recording, receipt generation, financial adjustment/refund, and awardee succession also check permissions.
- ModelAdmin classes: block direct Admin write paths that would bypass validated services.
- Templates: hide links/buttons when the user lacks the corresponding permission. This is presentation only; server-side enforcement remains authoritative.

## Database migration and setup

The migration `accounts/migrations/0003_role_permissions_and_overrides.py` expands the `User.role` choices and creates `UserPermissionOverride`. It does not change the database engine or migrate data to PostgreSQL.

Back up the existing SQLite database before applying changes. From the project root:

```powershell
python manage.py showmigrations accounts
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py check
python manage.py test accounts.test_role_permissions
```

Then run the full test suite:

```powershell
python manage.py test
```

For an initial administrator account created with `createsuperuser`, the default role is `OFFICER`. Assign the President role once using the Django shell (replace the username):

```powershell
python manage.py shell
```

```python
from django.contrib.auth import get_user_model
User = get_user_model()
user = User.objects.get(username='YOUR_USERNAME')
user.role = 'PRESIDENT'
user.is_staff = True
user.save(update_fields=['role', 'is_staff'])
```

Do not set all officer accounts to superuser. Superuser status does not grant HOA business permissions.

## Test coverage added/updated

`accounts/test_role_permissions.py` adds tests for:

- President and Vice President permission sets.
- Secretary and Treasurer restrictions.
- Other Officer default-deny behavior.
- Allow/deny overrides and non-delegable permissions.
- Inactive/non-staff account denial.
- Django superuser flag not bypassing the HOA role.
- HTML direct-view authorization.
- API create/edit/assignment authorization.
- Payment-service, adjustment-service and succession-service authorization.
- Django Admin write-path restrictions and President-account protection.

Existing adjustment and awardee-succession permission tests now expect `PermissionDenied` for unauthorized actions rather than treating an authorization failure as ordinary business validation.

## Known existing issues outside this permission change

The current assessment API rejection action appears to call `post_assessment_charge()` after changing the assessment to `REJECTED`. That ledger posting service should be reviewed because rejected assessments should not be charged. There is also a status-choice mismatch to review: the assessment model's choices list includes `VOID`, while cancellation workflows/report checks refer to `CANCELLED`. These were not changed as part of the permission implementation to avoid mixing unrelated workflow changes into the RBAC work.

The test suite must be run in the project's supported Python/Django environment before merging. Syntax compilation alone is not an acceptance test.
