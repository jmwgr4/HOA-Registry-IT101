# HOA Management System — Windows / GitHub / Vercel deployment guide

Prepared 17 December 2026 | Export milestone + isolated demo deployment

**Start here:** This handoff is based on the supplied HOA-Registry-IT101-main.zip, not a fresh GitHub clone. No shared repository was pushed or merged. The site has not yet been deployed to Vercel. Follow the instructions in your existing `HOA-management` clone, not the backup `IT101` directory.

## 1. Apply the changes safely to the shared repository

1. Download and extract the handoff ZIP. It contains `HOA-Registry-IT101-main/` (updated source), `HOA_export_vercel.patch` (changes only), and `qa_samples/` (synthetic exports). Keep the ZIP and patch outside the cloned repository.
2. Open PowerShell in your existing cloned project:

   ```powershell
   cd C:\Users\Acer\Desktop\HOA-management
   git status
   ```

3. If there are uncommitted changes, STOP and coordinate with their owner. Do not discard them.
4. When the tree is clean, update main and make a new feature branch.

   ```powershell
   git switch main
   git pull --ff-only origin main
   git switch -c backend/pdf-excel-vercel
   ```

   If the branch exists, use another unique name. Do not create changes directly on main.

5. Set the actual path to the extracted patch (edit the path to match your Downloads folder). Check before applying.

   ```powershell
   $patch = "$env:USERPROFILE\Downloads\HOA_Export_Vercel_Handoff\HOA_export_vercel.patch"
   git apply --check $patch
   ```

   If the check fails, the repository probably has newer changes or line-ending differences. Do not force it and do not replace your entire clone. Compare the updated source with the newest file versions in VS Code and reconcile the conflicting changes with the backend/frontend team. If the check succeeds:

   ```powershell
   git apply $patch
   git status
   git diff --stat
   ```

   For standalone local testing only, you may instead open the updated source folder extracted from the ZIP. It is not the shared Git clone.

## 2. Install and run locally (SQLite)

Python 3.12 is the selected runtime for this handoff. If a suitable virtual environment already exists, reuse it rather than overwriting it.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

If PowerShell blocks activation, use `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned`, then activate again.

If a local `.env` already exists, keep it. Otherwise:

```powershell
Copy-Item .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
notepad .env
```

Paste the generated key after `DJANGO_SECRET_KEY=`. Do not share or commit it. Keep `DJANGO_DEBUG=True`, `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1`, and leave `DATABASE_URL` unset for local SQLite. Ensure your shell has no inherited cloud database settings before testing. Use a disposable local database and synthetic records only; preserve any existing database backup separately.

Run the checks (the tests use a separate test database):

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Expected on the supplied snapshot: 0 system check issues, no changes detected, 53 tests passing. If the live repository has other changes, compare results; do not ignore failures.

For a fresh local demo database (or after taking a backup of your existing database):

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/ and sign in. The existing admin, dashboard, and sidebar are preserved. The sidebar now adds **Reports** and **Forms Library**.

| Local route | Purpose |
| --- | --- |
| /reports/ | Report directory |
| /reports/forms/ | Forms Library |
| /reports/exports/member-lot-payments/print/ | Member/lot/payment register |
| /reports/exports/property-register/print/ | Property register |
| /reports/exports/assessment-register/print/ | Assessment register |
| /reports/exports/outstanding-balances/print/ | Outstanding balances |
| /reports/exports/collection-register/print/ | Collection register |
| /reports/exports/financial-ledger/print/?start_date=2026-02-01&end_date=2026-02-28 | Ledger with required date range |

Each report supports /print/, /pdf/, and /excel/; the print page includes download buttons. Dates on the member register filter payments only, while current member/lot assignments remain unfiltered. The property register is a current snapshot. Assessment/balance date filtering uses due dates; collection filtering uses payment dates; the ledger uses effective dates.

## 3. Commit and open a Pull Request

Review the diff and coordinate changes to settings, templates and routes before committing.

```powershell
git status --short
git add config reports template .gitignore .env.example .python-version .vercelignore vercel.json requirement.txt requirements.txt requirements-dev.txt docs
git diff --cached --stat
git diff --cached --check
git commit -m "Complete HOA report exports and prepare Vercel demo"
git push -u origin backend/pdf-excel-vercel
```

Use your actual branch name if different. Check the staged files before commit; never stage a local .env, database, credentials, virtual environment, output files, or private records. On GitHub select **Compare & pull request**, choose main as the base and your feature branch as the head. Use the PR text in docs/EXPORT_ACCEPTANCE.md. Request team review instead of merging yourself. For testing the feature branch, use a Preview deployment.

## 4. Create an isolated Neon PostgreSQL demo database

**Do not migrate the existing HOA SQLite records.** That remains deferred. Vercel Functions are not a durable SQLite server; a separate PostgreSQL database is needed for persistent demo logins, members, payments and sessions.

1. Go to https://console.neon.tech/ and create or sign in to a Neon account.
2. Create a new project named e.g. `hoa-demo` (not your real production database). Choose a region near the Vercel deployment region if available. Use a fresh database and dedicated credentials.
3. Select **Connect**, select the demo database and branch, then copy the **pooled** PostgreSQL connection URL for the application. It resembles `postgresql://USER:PASSWORD@HOST/DB?sslmode=require`. Keep the full URL, including SSL parameters.
4. Also retain the **direct / non-pooled** connection URL for schema administration. Both URLs must point to the same demo database and branch. Do not post either URL on GitHub or in screenshots.

Alternative: provision Neon via Vercel Marketplace/Storage. If an integration supplies a variable with another name, configure `DATABASE_URL` explicitly. Assign the preview branch an isolated database separate from any real deployment.

## 5. Configure your Vercel project

1. Go to https://vercel.com/ and sign in with GitHub.
2. Choose **Add New → Project**, then import the team's repository (you need appropriate GitHub authorization). If the repository is in an organization, the owner may have to grant access. For a private organization repository, check Vercel plan eligibility; do not make source code public just to deploy.
3. Name the project e.g. `hoa-management-demo`.
4. Root Directory: the directory containing `manage.py`, `requirements.txt`, and `vercel.json` (usually the repository root). Framework Preset: **Django** (automatic detection). Keep the default install/build/output behavior; do not set a frontend-style output folder, and do not add a legacy /api rewrite. `config.wsgi.application` is already the entrypoint.
5. Under **Environment Variables** add the values below. Apply them to the intended Preview branch/environment. For the initial academic demo, use only synthetic data. If connecting main automatically, provision an isolated demo database for its deployment or keep it unconfigured until the coordinator approves; do not expose real records.

| Name | Value |
| --- | --- |
| DJANGO_SECRET_KEY | Generate a NEW long, random secret using the Django command in Step 2 |
| DJANGO_DEBUG | False |
| DATABASE_URL | Neon pooled URL for the isolated demo database |
| DJANGO_REQUIRE_POSTGRES | True |
| DJANGO_ALLOWED_HOSTS | Exact stable hostname, e.g. hoa-management-demo.vercel.app (no https://) |
| DJANGO_CSRF_TRUSTED_ORIGINS | Exact HTTPS origin, e.g. https://hoa-management-demo.vercel.app |

Vercel system environment variables must be exposed to the application; the code recognizes `VERCEL=1` and automatically trusts the exact assigned `VERCEL_URL`, `VERCEL_BRANCH_URL`, and `VERCEL_PROJECT_PRODUCTION_URL` values when present. Do not use '*'. Update the exact hostname/origin after checking the actual deployment's URLs. Environment changes take effect on a new deployment.

On Vercel, DEBUG is forced off, HTTPS redirect and secure cookies are enabled, and DATABASE_URL is mandatory; the app will fail rather than silently use a temporary SQLite file. `STATIC_ROOT` enables automatic static collection by Vercel, and WhiteNoise supports local production-style testing.

Vercel can build before database initialization, but the login/dashboard will not work fully until migrations complete.

## 6. Initialize only the fresh cloud demo database

**This is schema creation, not data transfer/backfill.** Use the direct Neon URL and verify the target branch in the Neon dashboard first. In your activated local PowerShell environment:

```powershell
$env:DATABASE_URL = [System.Net.NetworkCredential]::new('', (Read-Host "Paste DIRECT demo PostgreSQL URL" -AsSecureString)).Password
$env:DJANGO_REQUIRE_POSTGRES = "True"
python manage.py shell -c "from django.db import connection; print(connection.vendor, connection.settings_dict['HOST'], connection.settings_dict['NAME'])"
```

Confirm that the displayed vendor is postgresql and the host/database match the disposable Neon demo project. Do not continue if it is your real HOA database or an unexpected branch.

```powershell
python manage.py migrate --plan
python manage.py migrate
python manage.py createsuperuser
```

Choose a unique demo username and strong password interactively. The default role is **Other Officer**. Django's `is_superuser` flag does not bypass HOA role permissions. For the initial demo President only, assign the President role once through the Django shell (replace the username):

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

After that, the President can create other officer accounts and manage individual permission overrides. A Vice President cannot assign or modify the President role/account. Do not grant superuser permissions to all officers.

**After initialization, clear the environment variables before local SQLite testing:**

```powershell
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:DJANGO_REQUIRE_POSTGRES -ErrorAction SilentlyContinue
```

Make sure your local .env still points only to SQLite. This handoff purposely does not run database migrations automatically on every build or request. On later releases, coordinate schema updates separately and take backups where appropriate.

## 7. Deploy the GitHub feature branch

In Vercel, select the actual feature branch for Preview and start a deployment (push a new commit or create a deployment from the branch in the project dashboard). If the site URL is different from the configured stable URL, update the environment entries to match and redeploy. Check build logs — Django is expected, and static collection should run automatically.

Optional CLI route (Node.js/npm required, only on your own authorized Vercel account):

```powershell
npm install -g vercel
vercel --version
vercel login
vercel link
vercel deploy
```

Use Vercel CLI 50.38.0 or later for Django. Link the correct existing demo project. This command deploys a preview; do not use `vercel --prod` or merge to main until approval. The dashboard will display a real URL after successful deployment; no live URL is provided with this ZIP.

## 8. Smoke-test deployment before demo

1. Visit the preview URL. If Vercel deployment protection is enabled, sign in with your authorized Vercel account first; then sign in to Django.
2. Confirm CSS/logo and Django Admin styling load. Confirm login, logout and HTTPS work.
3. In Admin, configure only approved demo assessment categories: Registration Fee (`registration-fee`, ONE_TIME) and Monthly Dues (`monthly-dues`, MONTHLY). Example synthetic rates: PHP 1,000 and PHP 500 (not official client rates).
4. Use the existing modules to create a synthetic member, titled property, active member assignment, registration assessment and President verification. Record a full CASH payment, retrieve its internal receipt, then repeat for monthly dues; check invalid payment attempts are rejected. If the frontend does not expose a workflow yet, document it for the coordinator rather than changing business rules; use the existing authorized API/admin workflow only as agreed.
5. Open Reports. For each report, apply the appropriate date filter, download PDF and Excel, and use the browser's print preview. Financial ledger requires both dates. Compare amounts and counts to displayed records; ledger is based only on existing posted entries and is not historical reconciliation or official verification.
6. Open Forms Library and test the five blank and five completed forms against synthetic IDs. Check no unrelated records or official BIR labels appear.
7. Sign out, open the direct export URLs, and confirm they redirect to login. A non-staff user cannot retrieve reports. Avoid sharing demo credentials publicly.
8. Create a new demo member, sign out, reload and sign in again. Redeploy and verify it still exists — this demonstrates persistent database storage. Confirm both Preview and future Production deployments use separate, intended databases.

**Acceptance requires this live verification.** The code was tested locally against SQLite and production configuration was simulated without a real database connection. The supplied samples were rendered/parsed locally. The actual PostgreSQL connection, Vercel build, browser-specific print preview and Microsoft Excel UI remain to be tested on your account.

## 9. Troubleshooting

| Symptom | What to check |
| --- | --- |
| Build cannot find Django | Root directory contains manage.py; requirements.txt is committed; framework preset is Django. |
| ImproperlyConfigured: DJANGO_SECRET_KEY | Add a nonempty secret for the deployment environment; redeploy. |
| DATABASE_URL is required | Configure the pooled Neon URL under the exact name DATABASE_URL; redeploy. |
| Database connection/SSL failure | Verify copied Neon URL/credentials, selected database/branch, and SSL options. Use pooled URL in Vercel, direct URL for migration. |
| relation does not exist / no such table | Migrate the intended fresh demo database using the direct URL in Step 6. |
| 400 DisallowedHost | Add the actual hostname (without https://) to allowed hosts, check Vercel system variables. |
| 403 CSRF origin check | Add the exact HTTPS origin; redeploy and sign in again. |
| Static CSS/images missing | See build output for collectstatic, keep STATIC_URL and STATIC_ROOT; check the selected root. |
| Ledger says both dates required | Open via Reports and submit start and end dates. |
| XLSX/PDF delivery fails on very large reports | Limit date range/records, inspect Vercel Function limits/logs. For large all-member reports, plan external storage/download flow rather than silently dropping rows. |
| Vercel Git access or plan restriction | Ask the repo owner to authorize the integration and choose an eligible plan. Do not expose the private repository or commit secrets. |

## 10. Production decision

Vercel Hobby is for eligible personal/non-commercial projects. Confirm eligibility and plan/usage limits; real HOA operations may require a paid plan and additional security/privacy controls. Vercel functions also have request/response and execution limits; this system generates exports in memory, so large datasets need separate load testing (documented size restrictions). Do not upload existing SQLite records to the serverless filesystem.

Before production, complete the original TODO's full end-to-end walkthrough, client form approval, historical ledger reconciliation, final security/business-rule review, backup and migration plan, and applicable Philippine privacy obligations (verify with the responsible team). Production data transfer is explicitly outside this milestone. Two deployment-check advisories remain for HSTS subdomains and preloading; enable these only after confirming domain ownership and permanent HTTPS.

### Official deployment references

- [Django on Vercel](https://vercel.com/docs/frameworks/full-stack/django)
- [Vercel Django Notes example](https://vercel.com/templates/python/django-notes)
- [Vercel environment variables](https://vercel.com/docs/environment-variables)
- [Vercel Functions limitations](https://vercel.com/docs/functions/limitations)
- [Vercel Hobby plan](https://vercel.com/docs/plans/hobby)
- [Neon console](https://console.neon.tech/)
