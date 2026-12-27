
from datetime import date

from django.test import TestCase

from members.models import Member
from properties.models import Property, MembershipAssignment

from reports.additional_export_services import get_additional_report


class AdditionalReportServiceAcceptanceTests(TestCase):

    def setUp(self):
        self.start_date = date(2026, 1, 1)
        self.end_date = date(2026, 12, 31)

        self.report_types = [
            'property-register',
            'assessment-register',
            'outstanding-balances',
            'collection-register',
            'financial-ledger',
        ]

    def test_all_additional_reports_generate_valid_structure(self):

        for report_type in self.report_types:

            with self.subTest(report_type=report_type):

                report = get_additional_report(
                    report_type,
                    self.start_date,
                    self.end_date,
                )

                self.assertIsInstance(report, dict)

                self.assertIn('title', report)
                self.assertIn('columns', report)
                self.assertIn('rows', report)
                self.assertIn('summary', report)

                self.assertTrue(report['title'])
                self.assertTrue(report['columns'])

                for column in report['columns']:
                    self.assertIn('label', column)
                    self.assertIn('width', column)

                for row in report['rows']:
                    self.assertIn('cells', row)

                    self.assertEqual(
                        len(row['cells']),
                        len(report['columns']),
                        f'Incorrect column count in {report_type}',
                    )

                for item in report['summary']:
                    self.assertIn('label', item)
                    self.assertIn('value', item)


    def test_property_register_uses_awardee_as_the_owner(self):
        member = Member.objects.create(
            first_name='Primary',
            last_name='Awardee',
            email='primary.awardee@example.test',
            status='ACTIVE',
        )
        property_obj = Property.objects.create(
            block_number='REPORT',
            lot_number='001',
            title_status='TITLED',
        )
        MembershipAssignment.objects.create(
            member=member,
            property=property_obj,
            relationship='AWARDEE',
            start_date=date(2020, 1, 1),
        )

        report = get_additional_report('property-register')
        labels = [column['label'] for column in report['columns']]
        self.assertIn('Awardee / Owner', labels)
        self.assertNotIn('Actual Legal Owner', labels)

        matching_rows = [
            row['cells'] for row in report['rows']
            if row['cells'][0] == 'REPORT' and row['cells'][1] == '001'
        ]
        self.assertEqual(len(matching_rows), 1)
        awardee_column = labels.index('Awardee / Owner')
        self.assertEqual(matching_rows[0][awardee_column], 'Primary Awardee')

    def test_financial_ledger_requires_date_range(self):

        with self.assertRaises(ValueError):
            get_additional_report(
                'financial-ledger',
                None,
                None,
            )

    def test_invalid_report_type_is_rejected(self):

        with self.assertRaises(ValueError):
            get_additional_report(
                'invalid-report',
                self.start_date,
                self.end_date,
            )
