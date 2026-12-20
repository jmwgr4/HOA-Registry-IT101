# HOA Management System

A web-based Homeowners Association (HOA) Management System developed using Django for **IT-101 / IS108 – Human-Computer Interaction (Final Project, S.Y. 2025–2026)** at Caraga State University – College of Computing and Information Sciences.

The system replaces fragmented manual recordkeeping with one centralized, rule-enforced web portal for authorized HOA officers—managing homeowner records, property assignments, assessments, cash payments, internal receipts, append-only financial ledger entries, and printable/PDF/Excel administrative reports across both desktop and mobile devices.

---

## Project Objectives

1. **Centralize HOA Records:** Maintain structured, searchable records for members, awardees, titled/untitled properties, occupants, and ownership succession.
2. **Enforce Billing & Payment Accuracy:** Automate Registration Fee and Monthly Dues assessments using active category rates, verification workflows, full cash payment validation, and automatic internal receipt generation.
3. **Ensure Financial Governance & Auditability:** Track all charges, collections, cancellations, President-approved adjustments, and completed government-authorized refunds in an append-only financial ledger with versioned verification snapshots.
4. **Apply Human-Computer Interaction (HCI) Principles:** Deliver an intuitive, accessible, error-resistant interface usable on both desktop computers and smartphones.
5. **Streamline Administrative Reporting:** Provide Print, PDF, and Excel exports for 6 core reports plus 5 blank and auto-completed printable PDF forms.

---

## Key Features

- **User Authentication & Role Controls:** Django session authentication, CSRF protection, active staff enforcement, and HOA President approval gates.
- **Member & Property Management:** Member registration, active/inactive status tracking, titled property registry, awardee assignments, occupants, and succession records.
- **Assessments & Verification:** Category-driven Registration Fee and Monthly Dues creation (`Pending` → `Verified` / `Rejected`) with automatic ledger debit posting upon verification.
- **Cash Payments & Internal Receipts:** Policy-validated full cash payments (registration fees must be fully paid before monthly dues are accepted) and automatic internal HOA receipt generation.
- **Instant Search & Multi-Filter Bars:** Search bars paired with auto-submitting dropdown filters, live `Showing X of Y` match counts, and **Clear** resets across all 5 management lists:
  - **Members:** Status (`Active` / `Inactive`), Property Assignment (`Has Assigned Property` / `No Assigned Property`)
  - **Properties:** Occupancy Status (`Occupied` / `Vacant`), Title Status (`Titled`, `Title processing`, `Untitled`, `Not yet verified`)
  - **Assessments:** Category (`Registration Fee`, `Monthly Dues`, etc.), Verification Status (`Pending`, `Verified`, `Rejected`, `Voided`)
  - **Payments:** Payment Method (`Cash`, `Other`), Status (`Confirmed`, `Voided`)
  - **Receipts:** Status (`Issued`, `Voided`)
- **Financial Ledger & Reporting:** Append-only financial ledger, President-only versioned verification APIs, 6 Print/PDF/Excel reports, and a 5-form PDF Forms Library.
- **Mobile-Friendly & HCI-Driven Interface:**
  - Compact sticky mobile header with an accessible slide-in **☰ Menu** drawer displaying full icons and text labels (closes on backdrop tap, `×`, or `Escape`).
  - Fitts's Law touch ergonomics (`44px+` minimum tap targets, full-width stacked buttons on narrow screens, `16px` mobile inputs to prevent iOS auto-zoom).
  - Color-coded status badges, prominent form validation alerts (field-level and non-field policy errors), mobile card layout for Forms Library, and viewport-aware scrollable print reports.
  - Page-specific browser tab icons.

---

## HCI Principles Applied

| HCI Principle / Guideline | Implementation in the HOA Management System |
|---|---|
| **Visibility & Recognition Rather Than Recall** | Persistent desktop sidebar / labeled mobile drawer, prominent search bars with instant dropdown filters, and page-specific tab icons. |
| **Feedback & Visibility of System Status** | Instant filter auto-submit, live `Showing X of Y` record counts, color-coded status badges (green/amber/red), and top confirmation banners. |
| **Constraints & Error Prevention** | Dropdown selectors, date pickers, category-locked assessment rates, titled-property checks, and registration-fee-before-dues enforcement. |
| **Error Recovery & User Control** | Clear field-level and non-field validation alerts explaining how to fix issues, editable/resubmittable rejected assessments, Clear buttons, and Cancel/Back navigation. |
| **Consistency & Standards** | Uniform headers, card layouts, Primary/Secondary/Danger buttons, and pagination across all management modules. |
| **Fitts's Law & Motor Control** | `44px+` minimum touch targets on mobile, edge-anchored navigation drawer, full-width stacked action buttons, and `16px` mobile form inputs. |
| **Accessibility & Aesthetic Minimalism** | Semantic HTML, `aria-label` / `aria-expanded` / `role="alert"` attributes, `Escape`-key drawer close, clean high-contrast cards, and uncluttered workflows. |

---

## Technologies and Tools Used

| Component | Technology |
|---|---|
| Frontend | HTML5, CSS3 (Responsive Desktop & Mobile), Vanilla JavaScript |
| Backend | Python 3.12 (Python 3.11 supported locally), Django 5.2.20 LTS |
| REST API | Django REST Framework 3.18.3 |
| Local Database | SQLite |
| Online Database | PostgreSQL (Neon) via `dj-database-url` & `psycopg` |
| Static Files & Hosting | WhiteNoise 6.12.0, Vercel (`vercel.json`) |
| PDF Generation | ReportLab 4.4.10 |
| Excel Generation | XlsxWriter 3.3.5 |
| Export QA & Testing | Django Test Runner (53 automated tests), `openpyxl`, `pypdf` |
| Version Control | Git and GitHub |

---

## Installation and Setup Instructions (Windows / PowerShell)

### 1. Clone the repository

```powershell
git clone https://github.com/jmwgr4/HOA-Registry-IT101.git
cd HOA-Registry-IT101
```

*(If testing this feature branch directly:)*

```powershell
git checkout feat/mobile-ui-and-list-filters
```

### 2. Create a virtual environment

Python 3.12 is recommended (and configured in `.python-version` for Vercel deployment). Python 3.11 is also supported locally.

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

### 7. Create an administrator account

```powershell
python manage.py createsuperuser
```

*(Note: After creating a superuser, assign its HOA role to `PRESIDENT` in Django Admin if testing President-only financial actions.)*

---

## How to Run and Use the Application

### Start the local development server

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

### System Modules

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

### Standard Transaction Workflow

1. Log in as an authorized HOA officer (`/`).
2. Register an active HOA member (`/members/add/`).
3. Register a titled property (`/properties/add/`).
4. Assign the recognized owner or awardee to the property (`/properties/<id>/assign/`).
5. Create an assessment (`/assessments/add/`).
6. Verify the assessment to post the charge to the financial ledger (`/assessments/<id>/`).
7. Record the full cash payment (`/payments/add/`) — registration fees must be fully paid before monthly dues payments are accepted.
8. View the automatically generated internal HOA receipt (`/receipts/`).
9. Review, print, or export financial records and forms (`/reports/` and `/reports/forms/`).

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

*(Update with your group's complete names and specific roles before final submission.)*

| Name | Role / Contributions |
|---|---|
| **[Member 1 Name]** | Backend Architecture, Django Models, Financial Ledger, Assessment/Payment Services & Reports |
| **[Member 2 Name]** | Frontend UI/UX Design, Responsive Mobile Navigation, Search-Bar Filters & HCI Compliance |
| **[Member 3 Name]** | Testing, Export QA Validation, Documentation, Video Presentation & Transcription |
| **[Member 4 Name]** | Requirements Analysis, Wireframing, System Demonstration & Deployment Preparation |

---

## Additional Documentation

- [Export Acceptance & QA Report](docs/EXPORT_ACCEPTANCE.md)
- [Vercel & Neon PostgreSQL Deployment Guide](docs/VERCEL_DEPLOYMENT_GUIDE.md)






