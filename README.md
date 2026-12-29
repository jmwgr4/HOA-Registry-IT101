# HOA Management System

A web-based Homeowners Association (HOA) Management System developed using Django for **IT101 – Final Project**.

The system replaces fragmented manual recordkeeping with one centralized, rule-enforced web portal for authorized HOA officers—managing homeowner records, structured property addresses, membership assignments, assessments, cash payments, internal receipts, append-only financial ledger entries, role-based officer permissions, and printable/PDF/Excel administrative reports across both desktop and mobile devices.

---

## Project Objectives

1. **Centralize HOA Records:** Maintain structured, searchable records for members, awardees, titled/untitled properties, structured residential addresses, household occupants, President-verified current heir designations, and ownership succession.
2. **Enforce Billing & Payment Accuracy:** Automate fixed **Registration Fee** (PHP 100.00) and **Monthly Fee** (PHP 200.00) assessments, verification and cancellation workflows, full cash payment validation with actual-payer tracking, and automatic internal receipt generation.
3. **Ensure Financial Governance & Role-Based Security:** Enforce officer roles (President, Vice President, Secretary, Treasurer, and Other Officer) and record all charges, collections, cancellations, approved adjustments, and completed refunds in an append-only financial ledger.
4. **Apply Human-Computer Interaction (HCI) Principles:** Deliver an intuitive, accessible, error-resistant interface usable on both desktop computers and smartphones.
5. **Streamline Administrative Reporting:** Provide Print, PDF, and Excel exports for 6 core reports plus 5 blank and auto-completed printable A4 PDF forms.

---

## Key Features

- **Role-Based Access Control (RBAC):** Server-enforced permissions for President, Vice President, Secretary, Treasurer, and Other Officer accounts, plus per-user permission overrides managed in Django Administration.
- **Member & Property Management:** Member registration with soft deactivation, structured residential address fields, titled property registry with date fields, active assignment creation and editing, synced household occupants, President-verified **Current Heir** designation (single current heir per property), and formal **Awardee Succession** with unpaid balance transfer.
- **Assessments & Verification:** Fixed **Registration Fee** (PHP 100.00) and **Monthly Fee** (PHP 200.00) assessment creation (`Pending` → `Verified` / `Rejected` / `Cancelled`), unposted draft deletion (President-only), and automatic ledger debit posting upon verification.
- **Cash Payments & Internal Receipts:** Policy-validated full cash payments (Registration Fee must be fully paid before Monthly Fee payments are accepted), **Actual Payer** tracking (Awardee, Conjugal Co-Owner, or authorized Household Member), immutable confirmed payments, and automatic internal HOA receipt generation.
- **Instant Search & Multi-Filter Bars:** Search bars paired with auto-submitting dropdown filters, live matching counts, and **Clear** resets across all 5 management lists:
  - **Members:** Lot Assignment (`All Members` / `Has Active Lot` / `No Active Lot`), Membership Status (`Active` / `Inactive`)
  - **Properties:** Occupancy Status (`Occupied` / `Vacant`), Title Status (`Not yet verified`, `Untitled`, `Title processing`, `Titled`)
  - **Assessments:** Category (`Registration Fee`, `Monthly Fee`), Verification Status (`Pending`, `Verified`, `Rejected`, `Cancelled`, `Voided`)
  - **Payments:** Payment Method (`Cash`, `Other`), Status (`Confirmed`, `Voided`)
  - **Receipts:** Status (`Issued`, `Voided`)
- **Financial Ledger & Reporting:** Append-only financial ledger, President-only versioned verification APIs, 6 Print/PDF/Excel reports, and a 5-form PDF Forms Library.
- **Mobile-Friendly & HCI-Driven Interface:**
  - Compact sticky mobile header with an accessible slide-in **☰ Menu** drawer displaying full icons, text labels, user role, and Logout (closes on backdrop tap, `×`, or `Escape`).
  - Ergonomic touch-friendly controls (easy-to-tap buttons, full-width stacked actions on narrow screens, and comfortable mobile form inputs).
  - Color-coded status badges, prominent form validation alerts (field-level and non-field policy errors), mobile card layout for Forms Library, viewport-aware scrollable print reports, and page-specific browser tab icons.

---

## HCI Principles Applied

| HCI Principle / Guideline | Implementation in the HOA Management System |
|---|---|
| **Visibility & Recognition Rather Than Recall** | Persistent desktop sidebar / labeled mobile drawer, prominent search bars with instant dropdown filters, and page-specific tab icons. |
| **Feedback & Visibility of System Status** | Instant filter auto-submit, live record counts, color-coded status badges (green/amber/red), and top status/alert banners. |
| **Constraints & Error Prevention** | Dropdown selectors, date pickers, category-locked assessment rates, titled-property checks, registration-fee-before-dues enforcement, and role-based action guards. |
| **Error Recovery & User Control** | Clear field-level and non-field validation alerts explaining how to fix issues, editable/resubmittable rejected assessments, Clear buttons, and Cancel/Back navigation. |
| **Consistency & Standards** | Uniform headers, card layouts, Primary/Secondary/Danger buttons, and pagination across all management modules. |
| **Ergonomics & Touch Usability** | Large, easy-to-tap buttons, accessible mobile navigation drawer, full-width stacked actions, and comfortable mobile form inputs. |
| **Accessibility & Aesthetic Minimalism** | Semantic HTML, `aria-label` / `aria-expanded` / `role="alert"` attributes, `Escape`-key drawer close, clean high-contrast cards, and uncluttered workflows. |

---

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | Django templates, HTML5, CSS3 (Responsive Desktop & Mobile), minimal vanilla JavaScript |
| Backend | Python 3.12 (Python 3.11 supported locally), Django 5.2.20 LTS |
| REST API | Django REST Framework 3.18.3 |
| Local Database | SQLite |
| Online Database | PostgreSQL is a future deployment/migration stage; current local development uses SQLite |
| PDF Generation | ReportLab 4.4.10 |
| Excel Generation | XlsxWriter 3.3.5 |
| Export QA & Testing | Django Test Runner, `openpyxl`, `pypdf` |
| Hosting | Vercel (`vercel.json`, WhiteNoise) |
| Version Control | Git and GitHub |

---

## Local Installation (Windows / PowerShell)

### 1. Clone the repository

```powershell
git clone https://github.com/jmwgr4/HOA-Registry-IT101.git
cd HOA-Registry-IT101
```

### 2. Create a virtual environment

Python 3.12 is recommended and is the configured deployment runtime. Python 3.11 may also be used locally if dependencies install and the tests pass.

```powershell
python -m venv .venv
```

### 3. Activate the virtual environment

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```powershell
python -m pip install -r requirements-dev.txt
```

### 5. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Generate a Django secret key and set `DJANGO_SECRET_KEY` inside `.env`:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 6. Initialize the database

```powershell
python manage.py migrate
```

This creates the local SQLite database tables and automatically seeds the two fixed assessment categories (**Registration Fee** – PHP 100.00 and **Monthly Fee** – PHP 200.00).

### 7. Create an administrator account

```powershell
python manage.py createsuperuser
```

### 8. Verify or change an account's HOA role (Optional)

Newly created accounts default to the **President** role (`User.role = 'PRESIDENT'`). Note that Django's `is_superuser` flag does not bypass HOA role permissions—access is always controlled by the user's HOA `role` and any `UserPermissionOverride` records.

If you need to verify or update an existing user's role manually via the Django shell (replace `YOUR_USERNAME` and role as needed):

```powershell
python manage.py shell
```

```python
from django.contrib.auth import get_user_model
User = get_user_model()
user = User.objects.get(username='YOUR_USERNAME')
user.role = 'PRESIDENT'  # or 'VICE_PRESIDENT', 'SECRETARY', 'TREASURER', 'OFFICER'
user.is_staff = True
user.save(update_fields=['role', 'is_staff'])
```

Keep the initial President account controlled by the HOA. The President can then create officer accounts and manage individual permission overrides from Django Administration. Vice Presidents cannot assign or modify the President role/account.

### 9. Start the development server

```powershell
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser.

### Run system checks and automated tests

```powershell
python manage.py check
python manage.py test
```

### Preview on a phone / mobile viewport

- **Browser DevTools:** Open http://127.0.0.1:8000/, press `F12`, and toggle Device Toolbar (`Ctrl+Shift+M`).
- **Physical phone on the same Wi-Fi:** Add your PC's local IP to `DJANGO_ALLOWED_HOSTS` in `.env`, then run `python manage.py runserver 0.0.0.0:8000` and open `http://<YOUR_PC_IP>:8000/` on your phone.

---

## Officer Roles and Permissions

The system uses role-based permissions for President, Vice President, Secretary, Treasurer, and Other Officer accounts. Permissions are enforced in server-rendered views, REST API endpoints, transaction services, and administration screens; hiding a link is not treated as security.

- **President:** Full HOA operational access (including President-verified current heir designation and awardee succession), subject to audit safeguards.
- **Vice President:** President-level operational permissions except assessment creation/category creation/deletion, officer/permission administration, and heir designation (unless explicitly granted via permission override); may not manage or promote the President account.
- **Secretary:** View/add members and view/add lot-list records; cannot assign lots.
- **Treasurer:** View and record payments and view/generate internal receipts. Broad report access is not granted by default because the current report permission exposes both financial and operational/member reports. Confirmed payments cannot be directly edited or deleted.
- **Other Officer:** Dashboard-only access by default. Additional permissions can be granted individually by authorized President/Vice President accounts.

Member records are deactivated rather than physically deleted. Lots with assignment or financial history cannot be deleted. Confirmed payments are immutable; corrections use the financial adjustment/refund workflow.

---

## System Modules

| Module | URL |
|---|---|
| Login | `/` |
| Dashboard | `/dashboard/` |
| Members | `/members/` |
| Properties | `/properties/` |
| Assessments | `/assessments/` |
| Payments | `/payments/` |
| Receipts | `/receipts/` |
| Reports | `/reports/` |
| Forms Library | `/reports/forms/` |
| Administration | `/admin/` |

## Transaction Workflow

1. Register an active HOA member.
2. Register a titled property.
3. Assign the recognized owner or awardee to the property.
4. Create an assessment.
5. Verify the assessment.
6. Record the full cash payment.
7. Generate the internal HOA receipt automatically.
8. Review the financial records and reports.

Registration fees must be fully paid before Monthly Fee payments are accepted.

---

## Reports & Forms Library

### Reports (Print, PDF, and Excel Exports)

- Member, Property and Payment Register
- Property Register
- Assessment Register
- Outstanding Balances
- Collection Register
- Financial Ledger *(requires start and end dates)*

### Forms Library (Blank & Completed A4 PDF Forms)

- Member Registration Form
- Property Registration Form
- Membership Assignment Form
- Assessment Request and Record
- Payment Collection Record

---

## Group Members and Contributions

| Name | Role / Contributions |
|---|---|
| **Pres Fael Espelita** | **Front End** — UI/UX design, responsive desktop & mobile navigation drawer, search-bar filters, forms/tables styling, and HCI compliance |
| **Stargie Oranda** | **Back End** — Django backend architecture, models, role-based permissions, financial ledger, assessment/payment workflows, and REST APIs |
| **Jun Mc Win Rollorata** | **Documentation and Back End** — Backend services/exports, project documentation, QA/acceptance guides, and deployment preparation |

---

## Additional Documentation

- [Role-Based Permissions Guide](docs/ROLE_BASED_PERMISSIONS.md)
- [Export Acceptance & QA Report](docs/EXPORT_ACCEPTANCE.md)
- [Vercel & Neon PostgreSQL Deployment Guide](docs/VERCEL_DEPLOYMENT_GUIDE.md)
