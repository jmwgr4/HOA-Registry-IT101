# HOA Management System

A web-based Homeowners Association Management System developed
using Django for IT101 – Final Project.

The system centralizes homeowner information, property assignments,
assessments, cash payments, internal receipts, financial records,
and administrative reporting.

## Features

- User authentication and account management
- Member registration and management
- Property registration and membership assignment
- Registration fee and monthly dues assessments
- Assessment verification
- Cash payment recording
- Automatic internal receipt generation
- Financial ledger and outstanding balance monitoring
- PDF and Excel report exports
- Printable reports
- Forms Library
- Responsive desktop and mobile navigation
- Page-specific browser tab icons

## Technology Stack

| Component | Technology |
|-----------|------------|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Django |
| REST API | Django REST Framework |
| Local Database | SQLite |
| Online Database | PostgreSQL (Neon) |
| PDF Generation | ReportLab |
| Excel Generation | XlsxWriter |
| Hosting | Vercel |
| Version Control | Git and GitHub |

## Local Installation

### 1. Create a virtual environment

Python 3.12 is recommended and is the configured deployment
runtime. Python 3.11 may also be used locally if dependencies
install and the tests pass.

```powershell
python -m venv .venv
```

### 2. Activate the virtual environment

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements-dev.txt
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Generate a Django secret key:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```


### 5. Initialize the database

```powershell
python manage.py migrate
```

### 6. Create an administrator account

```powershell
python manage.py createsuperuser
```

### 7. Start the development server

```powershell
python manage.py runserver
```

Open http://127.0.0.1:8000/ in your browser.

## System Modules

| Module | URL |
|--------|-----|
| Login | / |
| Dashboard | /dashboard/ |
| Members | /members/ |
| Properties | /properties/ |
| Assessments | /assessments/ |
| Payments | /payments/ |
| Receipts | /receipts/ |
| Reports | /reports/ |
| Forms Library | /reports/forms/ |
| Administration | /admin/ |

## Transaction Workflow

1. Register an active HOA member.
2. Register a titled property.
3. Assign the recognized owner or awardee to the property.
4. Create an assessment.
5. Verify the assessment.
6. Record the full cash payment.
7. Generate the internal HOA receipt automatically.
8. Review the financial records and reports.

Registration fees must be fully paid before monthly dues
payments are accepted.

## Reports

The application supports print views, PDF exports, and
Excel exports for the following reports:

- Member, Property and Payment Register
- Property Register
- Assessment Register
- Outstanding Balances
- Collection Register
- Financial Ledger

## Forms Library

Available provisional forms:

- Member Registration Form
- Property Registration Form
- Membership Assignment Form
- Assessment Request and Record
- Payment Collection Record

The system supports blank PDF forms and completed PDF
forms generated from existing records.

## Automated Testing

Run the following commands before committing changes:


python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test


The export milestone was validated with 53 passing
automated tests on Python 3.12.

## Deployment

The project is configured for deployment using Vercel
and Neon PostgreSQL.

Required deployment environment variables:

| Variable | Purpose |
|----------|---------|
| DJANGO_SECRET_KEY | Django security key |
| DJANGO_DEBUG | Set to False |
| DATABASE_URL | PostgreSQL connection string |
| DJANGO_REQUIRE_POSTGRES | Set to True |
| DJANGO_ALLOWED_HOSTS | Authorized deployment hostnames |
| DJANGO_CSRF_TRUSTED_ORIGINS | Trusted HTTPS origins |

SQLite is used for local development, while PostgreSQL
provides persistent database storage for online deployment.

## Project Status

Academic project prototype prepared for deployment,
demonstration, testing, and further development.
