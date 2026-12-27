"""Acceptance: parse real XLSX/PDF files, compare with services, and check access."""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import os
import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from openpyxl import load_workbook
from pypdf import PdfReader

from assessments.models import Assessment, AssessmentCategory
from members.models import Member
from payments.models import Payment, PaymentAllocation, AccountLedgerEntry
from properties.models import Property, MembershipAssignment
from receipts.services import issue_receipt
from .additional_export_services import get_additional_report
from .export_services import get_member_lot_payment_report
from .export_config import MEMBER_REPORT_COLUMNS, PAYMENT_REPORT_COLUMNS
from .forms_library import FORM_DEFINITIONS, format_record_value, get_completed_record_sections

SLUGS = ('member-lot-payments', 'property-register', 'assessment-register',
         'outstanding-balances', 'collection-register', 'financial-ledger')
START, END = date(2026, 2, 1), date(2026, 2, 28)
FILTER = {'start_date': START.isoformat(), 'end_date': END.isoformat()}


def pdf_text(response):
    reader = PdfReader(BytesIO(response.content))
    return reader, '\n'.join(page.extract_text() for page in reader.pages)


def normalize(text):
    return ' '.join(str(text).split())


def save_sample(response, filename):
    # Opt-in only; fixtures are synthetic, not production records.
    directory = os.getenv('HOA_QA_OUTPUT')
    if directory:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        (path / filename).write_bytes(response.content)


class ExportFileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_user(username='demo_officer', is_staff=True, role='PRESIDENT')
        cls.regular = User.objects.create_user(username='demo_regular')
        cls.inactive = User.objects.create_user(username='demo_inactive', is_staff=True, is_active=False, role='PRESIDENT')
        cls.member = Member.objects.create(first_name='Synthetic', last_name='Awardee',
                                           contact_number='09123456789', email='demo@example.test')
        cls.unrelated = Member.objects.create(first_name='Unrelated', last_name='Person')
        cls.prop = Property.objects.create(block_number='001', lot_number='009',
                                           address_street='https://example.test/not-a-link',
                                           title_status='TITLED')
        cls.assignment = MembershipAssignment.objects.create(member=cls.member, property=cls.prop,
                                                              is_primary_contact=True)
        cls.category = AssessmentCategory.objects.create(code='registration-fee', name='Registration Fee')
        cls.assessment = Assessment.objects.create(property=cls.prop, category=cls.category,
                                                    description='=1+1', amount=Decimal('100.50'),
                                                    due_date=START, status='VERIFIED')
        cls.outstanding = Assessment.objects.create(property=cls.prop, category=cls.category,
                                                     description='Outstanding synthetic charge',
                                                     amount=Decimal('75.25'), due_date=END, status='VERIFIED')
        cls.old = Assessment.objects.create(property=cls.prop, category=cls.category,
                                             description='Out-of-period charge', amount=Decimal('10'),
                                             due_date=date(2026, 1, 1), status='VERIFIED')
        cls.payment = Payment.objects.create(property=cls.prop, payer=cls.member, amount=Decimal('100.50'),
                                             payment_date=START, received_by=cls.staff, reference_number='{=1+1}')
        PaymentAllocation.objects.create(payment=cls.payment, assessment=cls.assessment, amount=cls.payment.amount)
        cls.receipt = issue_receipt(cls.payment, issued_by=cls.staff)
        Payment.objects.create(property=cls.prop, payer=cls.member, amount=Decimal('12.00'),
                               payment_date=END, received_by=cls.staff, status='VOID')
        Payment.objects.create(property=cls.prop, payer=cls.member, amount=Decimal('10.00'),
                               payment_date=date(2026, 1, 1), received_by=cls.staff)
        for key, day, kind, source, amount in [
            ('opening', date(2026, 1, 1), 'DEBIT', 'OPENING_BALANCE', '10.00'),
            ('charge', START, 'DEBIT', 'ASSESSMENT', '175.75'),
            ('payment', END, 'CREDIT', 'PAYMENT', '100.50'),
            ('adjustment', END, 'CREDIT', 'ADJUSTMENT', '5.00'),
            ('future', date(2026, 3, 1), 'DEBIT', 'ASSESSMENT', '1000'),
        ]:
            AccountLedgerEntry.objects.create(awardee=cls.member, property=cls.prop, category=cls.category,
                                               source_key=f'SYNTHETIC:{key}', effective_date=day,
                                               entry_type=kind, source_type=source, amount=Decimal(amount),
                                               description='Synthetic ledger test', recorded_by=cls.staff)

    def setUp(self):
        self.client.force_login(self.staff)

    def request_report(self, slug, kind, params=FILTER):
        return self.client.get(f'/reports/exports/{slug}/{kind}/', params)

    def assert_rows(self, sheet, expected):
        actual = list(sheet.iter_rows(min_row=5, max_row=4+len(expected), values_only=True)) if expected else []
        self.assertEqual(len(actual), len(expected))
        self.assertEqual(sheet.freeze_panes, 'A5')
        self.assertTrue(sheet.auto_filter.ref)
        for row, wanted in zip(actual, expected):
            self.assertEqual(len(row), len(wanted))
            for value, target in zip(row, wanted):
                if isinstance(target, Decimal):
                    self.assertIsInstance(value, (int, float))
                    self.assertEqual(Decimal(str(value)), target)
                elif isinstance(target, date):
                    self.assertIsInstance(value, datetime)
                    self.assertEqual(value.date(), target)
                else:
                    self.assertEqual(value, None if target in (None, '') else target)
        if expected:
            self.assertEqual(sheet.max_row, 4+len(expected))
        else:
            self.assertEqual(sheet['A5'].value, 'No records found.')
        for row in sheet.iter_rows():
            for cell in row:
                self.assertNotEqual(cell.data_type, 'f')
                self.assertIsNone(cell.hyperlink)

    def test_all_additional_exports_match_services(self):
        for slug in SLUGS[1:]:
            with self.subTest(slug=slug):
                service = get_additional_report(slug, START, END)
                response = self.request_report(slug, 'excel')
                self.assertEqual(response.status_code, 200)
                self.assertIn('attachment', response['Content-Disposition'])
                self.assertIn('no-store', response['Cache-Control'])
                book = load_workbook(BytesIO(response.content))
                self.assertEqual(book.sheetnames, ['Report', 'Summary'])
                self.assertEqual(book['Report']['A1'].value, service['title'])
                self.assert_rows(book['Report'], [row['cells'] for row in service['rows']])
                self.assert_rows(book['Summary'], [(item['label'], item['value']) for item in service['summary']])
                if service['date_filter']:
                    self.assertIn(str(START), book['Report']['A2'].value)
                save_sample(response, f'{slug}.xlsx')

                response = self.request_report(slug, 'pdf')
                self.assertEqual(response.status_code, 200)
                reader, text = pdf_text(response)
                self.assertTrue(reader.pages)
                self.assertIn(service['title'], normalize(text))
                for item in service['summary']:
                    self.assertIn(item['label'], normalize(text))
                    if isinstance(item['value'], Decimal):
                        self.assertIn(f"{item['value']:,.2f}", text)
                if service['date_filter']:
                    self.assertIn(str(START), text)
                save_sample(response, f'{slug}.pdf')

                response = self.request_report(slug, 'print')
                self.assertContains(response, service['title'])
                self.assertEqual(response.context['report']['rows'], service['rows'])
                self.assertEqual(response.context['report']['summary'], service['summary'])
                save_sample(response, f'{slug}.html')

    def test_member_register_no_duplicate_and_typed_workbook(self):
        service = get_member_lot_payment_report(START, END)
        response = self.request_report(SLUGS[0], 'excel')
        book = load_workbook(BytesIO(response.content))
        for name, columns, rows in [
            ('Members and Lots', MEMBER_REPORT_COLUMNS, service['member_rows']),
            ('Payment History', PAYMENT_REPORT_COLUMNS, service['payment_rows']),
        ]:
            self.assert_rows(book[name], [[record[key] for key, _, _ in columns] for record in rows])
        self.assertEqual(book['Summary']['B8'].value, 100.5)
        self.assertEqual(book['Summary']['B9'].value, 12)
        save_sample(response, 'member-lot-payments.xlsx')
        response = self.request_report(SLUGS[0], 'pdf')
        _, text = pdf_text(response)
        # One member row plus one row per in-period payment.
        self.assertEqual(normalize(text).count('Synthetic Awardee'), 3)
        self.assertEqual(normalize(text).count('Unrelated Person'), 1)
        self.assertEqual(text.count(self.receipt.receipt_number), 1)
        self.assertIn('100.50', text)
        save_sample(response, 'member-lot-payments.pdf')
        response = self.request_report(SLUGS[0], 'print')
        self.assertEqual(response.context['report']['payment_rows'], service['payment_rows'])
        save_sample(response, 'member-lot-payments.html')

    def test_known_totals(self):
        summary = lambda slug: {item['label']: item['value'] for item in get_additional_report(slug, START, END)['summary']}
        self.assertEqual(summary('outstanding-balances')['Total outstanding (PHP)'], Decimal('75.25'))
        outstanding_labels = {item['label'] for item in get_additional_report('outstanding-balances', START, END)['summary']}
        self.assertIn('Confirmed allocations missing payment ledger postings', outstanding_labels)
        self.assertIn('Assessments with multiple or excessive allocations', outstanding_labels)
        self.assertEqual(summary('collection-register')['Confirmed collections (PHP)'], Decimal('100.50'))
        self.assertEqual(summary('financial-ledger')['Ending Balance (PHP)'], Decimal('80.25'))

    def test_all_form_types(self):
        records = {'member': self.member, 'property': self.prop, 'assignment': self.assignment,
                   'assessment': self.assessment, 'payment': self.payment}
        self.assertContains(self.client.get('/reports/forms/'), 'Forms Library')
        for slug, form in FORM_DEFINITIONS.items():
            with self.subTest(form=slug):
                blank = self.client.get(f'/reports/forms/{slug}/blank.pdf')
                self.assertEqual(blank.status_code, 200)
                _, text = pdf_text(blank)
                self.assertIn(form['title'], normalize(text))
                self.assertNotIn('DRAFT TEMPLATE', text)
                self.assertNotIn('Provisional Document', text)
                for _, labels in form['sections']:
                    for label in labels:
                        self.assertIn(label, normalize(text))
                save_sample(blank, f'{slug}-blank.pdf')
                record = records[form['model_key']]
                completed = self.client.get(f'/reports/forms/{slug}/completed.pdf', {'record_id': record.pk})
                self.assertEqual(completed.status_code, 200)
                _, text = pdf_text(completed)
                self.assertIn(form['title'], normalize(text))
                self.assertIn('not a government-issued form or tax invoice', normalize(text))
                self.assertNotIn('Unrelated Person', text)
                for _, fields in get_completed_record_sections(form['model_key'], record):
                    for label, value in fields:
                        self.assertIn(label, normalize(text))
                        self.assertIn(normalize(format_record_value(value)), normalize(text))
                save_sample(completed, f'{slug}-completed.pdf')

    def test_form_invalid_ids(self):
        for value in ('', '-1', '0', '²', '9'*100, '9223372036854775808', 'abc'):
            self.assertEqual(self.client.get('/reports/forms/member-registration/completed.pdf',
                                             {'record_id': value}).status_code, 400)
        self.assertEqual(self.client.get('/reports/forms/member-registration/completed.pdf',
                                         {'record_id': 99999}).status_code, 404)
        self.assertEqual(self.client.get('/reports/forms/unknown/blank.pdf').status_code, 400)

    def test_invalid_dates_and_report_types(self):
        for slug in SLUGS:
            for kind in ('print', 'pdf', 'excel'):
                for params in ({'start_date': '2026-02-30'}, {'start_date': 'nope'},
                               {'start_date': '2026-03-01', 'end_date': '2026-02-01'}):
                    self.assertEqual(self.request_report(slug, kind, params).status_code, 400)
        for kind in ('print', 'pdf', 'excel'):
            self.assertEqual(self.request_report('financial-ledger', kind, {}).status_code, 400)
            self.assertEqual(self.request_report('unknown', kind).status_code, 400)

    def test_access_and_methods(self):
        routes = [f'/reports/exports/{slug}/{kind}/' for slug in SLUGS for kind in ('print', 'pdf', 'excel')]
        routes += ['/reports/', '/reports/forms/'] + [
            f'/reports/forms/{slug}/{kind}.pdf' for slug in FORM_DEFINITIONS for kind in ('blank','completed')]
        for route in routes:
            self.assertEqual(self.client.post(route).status_code, 405)
        self.client.logout()
        for route in routes:
            self.assertEqual(self.client.get(route, FILTER).status_code, 302)
        self.client.force_login(self.regular)
        for route in routes:
            self.assertEqual(self.client.get(route, FILTER).status_code, 403)
        self.client.force_login(self.inactive)
        for route in routes:
            self.assertIn(self.client.get(route, FILTER).status_code, (302,403))

    def test_multipage_long_text(self):
        Member.objects.bulk_create([Member(first_name='Synthetic'+str(i).zfill(3),
                                           last_name='LongName'*10, email=f'member{i}@example.test')
                                    for i in range(95)])
        self.outstanding.description = 'Very long text ' * 300
        self.outstanding.save(update_fields=['description'])
        for slug in ('member-lot-payments', 'assessment-register'):
            response = self.request_report(slug, 'pdf')
            self.assertEqual(response.status_code, 200)
            reader, text = pdf_text(response)
            self.assertGreater(len(reader.pages), 1)
            header = 'Member ID' if slug == SLUGS[0] else 'Assessment ID'
            # Header text may wrap across lines in a narrow column.
            self.assertGreater(normalize(text).count(header), 1)
            save_sample(response, f'{slug}-long.pdf')


class EmptyReportTests(TestCase):
    def test_empty_exports(self):
        staff = get_user_model().objects.create_user(username='empty_staff', is_staff=True, role='PRESIDENT')
        self.client.force_login(staff)
        for slug in SLUGS:
            for kind in ('print', 'pdf', 'excel'):
                with self.subTest(slug=slug, kind=kind):
                    response = self.client.get(f'/reports/exports/{slug}/{kind}/', FILTER)
                    self.assertEqual(response.status_code, 200)
                    if kind == 'pdf':
                        _, text = pdf_text(response)
                        self.assertIn('No records found.', text)
                    elif kind == 'excel':
                        book = load_workbook(BytesIO(response.content))
                        self.assertEqual(book.worksheets[0]['A5'].value, 'No records found.')
                    else:
                        self.assertContains(response, 'No')
