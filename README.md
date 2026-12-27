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
| Frontend | Django templates, HTML, CSS (minimal JavaScript may be added only when needed) |
| Backend | Python, Django |
| REST API | Django REST Framework |
| Local Database | SQLite |
| Online Database | PostgreSQL is a future deployment/migration stage; current local development uses SQLite |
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

### 7. Assign the initial President role

The default role for a newly created account is **Other Officer**. Django's
`is_superuser` flag does not bypass HOA role permissions. After creating the
initial administrator account, assign the President role once using the
Django shell (replace the username):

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

Keep the initial President account controlled by the HOA. The President can
then create officer accounts and manage individual permission overrides from
Django Administration. Vice Presidents cannot assign or modify the President
role/account.

### 8. Start the development server

```powershell
python manage.py runserver
```

Open http://127.0.0.1:8000/ in your browser.

## Officer Roles and Permissions

The system uses role-based permissions for President, Vice President,
Secretary, Treasurer, and Other Officer accounts. Permissions are enforced
in server-rendered views, REST API endpoints, transaction services, and
administration screens; hiding a link is not treated as security.

- President: full HOA operational access, subject to audit safeguards.
- Vice President: President-level operational permissions except assessment
  creation and deletion; may not manage or promote the President account.
- Secretary: view/add members and view/add lot-list records; cannot assign lots.
- Treasurer: view and record payments and view/generate internal receipts.
  Broad report access is not granted by default because the current report
  permission exposes both financial and operational/member reports. Confirmed
  payments cannot be directly edited or deleted.
- Other Officer: dashboard-only access by default. Additional permissions
  can be granted individually by authorized President/Vice President accounts.

Member records are deactivated rather than physically deleted. Lots with
assignment or financial history cannot be deleted. Confirmed payments are
immutable; corrections use the financial adjustment/refund workflow.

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





