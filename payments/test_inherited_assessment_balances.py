from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from assessments.models import Assessment, AssessmentCategory
from members.models import Member
from payments.ledger_services import (
    post_assessment_charge,
    transfer_succession_assessment_balances,
)
from payments.models import AccountLedgerEntry, Payment
from payments.transaction_services import record_cash_payment
from properties.models import MembershipAssignment, Occupant, Property
from properties.services import record_awardee_succession


class InheritedAssessmentBalanceTests(TestCase):

    def setUp(self):
        User = get_user_model()
        self.president = User.objects.create_user(
            username='inheritance_test_president',
            password='test-password-123',
            is_staff=True,
            role='PRESIDENT',
        )

        self.today = timezone.localdate()
        self.old_date = self.today - timedelta(days=5)

        self.previous_awardee = Member.objects.create(
            first_name='Previous',
            last_name='Awardee',
            email='previous.awardee@example.test',
            status='ACTIVE',
        )
        self.heir = Member.objects.create(
            first_name='New',
            last_name='Heir',
            email='new.heir@example.test',
            status='ACTIVE',
        )

        self.property = Property.objects.create(
            block_number='INHERITANCE-TEST',
            lot_number='001',
            occupancy_status='OCCUPIED',
            title_status='TITLED',
            title_date=self.old_date,
        )

        self.previous_assignment = MembershipAssignment.objects.create(
            member=self.previous_awardee,
            property=self.property,
            relationship='AWARDEE',
            is_primary_contact=True,
            start_date=self.old_date - timedelta(days=300),
        )

        self.representative = Occupant.objects.create(
            assignment=self.previous_assignment,
            first_name='Authorized',
            last_name='Representative',
            relationship_to_awardee='Representative',
            classification='Representative',
            is_actual_occupant=False,
            is_family_member=False,
            can_pay_dues=True,
            start_date=self.previous_assignment.start_date,
        )

        self.category = AssessmentCategory.objects.create(
            code='registration-fee',
            name='Registration Fee',
            description='One-time registration fee',
            default_amount=Decimal('1000.00'),
            frequency='ONE_TIME',
            is_active=True,
        )

        self.assessment = Assessment.objects.create(
            property=self.property,
            category=self.category,
            amount=Decimal('1000.00'),
            description='Unpaid registration fee before succession',
            due_date=self.old_date,
            status='VERIFIED',
            created_by=self.president,
            verified_by=self.president,
            verified_at=timezone.now() - timedelta(days=3),
        )
        post_assessment_charge(self.assessment, self.president)

    def record_succession(self):
        return record_awardee_succession(
            previous_assignment_id=self.previous_assignment.pk,
            successor_member=self.heir,
            effective_date=self.today,
            recorded_by=self.president,
            document_reference='TEST-INHERITANCE-TRANSFER',
            notes='Synthetic test succession.',
        )

    def test_unpaid_old_assessment_moves_to_heir_and_can_be_paid(self):
        succession = self.record_succession()

        outgoing = AccountLedgerEntry.objects.get(
            source_key=(
                f'SUCCESSION:{succession.pk}:'
                f'ASSESSMENT:{self.assessment.pk}:OUT'
            )
        )
        incoming = AccountLedgerEntry.objects.get(
            source_key=(
                f'SUCCESSION:{succession.pk}:'
                f'ASSESSMENT:{self.assessment.pk}:IN'
            )
        )

        self.assertEqual(outgoing.awardee_id, self.previous_awardee.pk)
        self.assertEqual(outgoing.entry_type, 'CREDIT')
        self.assertEqual(incoming.awardee_id, self.heir.pk)
        self.assertEqual(incoming.entry_type, 'DEBIT')
        self.assertEqual(outgoing.amount, Decimal('1000.00'))
        self.assertEqual(incoming.amount, Decimal('1000.00'))

        payment = record_cash_payment(
            payer=self.heir,
            assessment=self.assessment,
            amount=Decimal('1000.00'),
            payment_date=self.today,
            received_by=self.president,
            paid_by_type='AWARDEE',
        )

        self.assertEqual(payment.paid_by_type, 'AWARDEE')
        self.assertEqual(payment.paid_by_name, 'New Heir')
        self.assertTrue(
            AccountLedgerEntry.objects.filter(
                payment=payment,
                awardee=self.heir,
                entry_type='CREDIT',
            ).exists()
        )

    def test_authorized_non_family_representative_can_pay_inherited_bill(self):
        succession = self.record_succession()
        successor_assignment = succession.successor_assignment
        representative = Occupant.objects.get(
            assignment=successor_assignment,
            first_name='Authorized',
        )

        self.assertFalse(representative.is_family_member)
        self.assertTrue(representative.can_pay_dues)

        payment = record_cash_payment(
            payer=self.heir,
            assessment=self.assessment,
            amount=Decimal('1000.00'),
            payment_date=self.today,
            received_by=self.president,
            paid_by_type='REPRESENTATIVE',
            paid_by_occupant=representative,
        )

        self.assertEqual(payment.paid_by_type, 'REPRESENTATIVE')
        self.assertEqual(payment.paid_by_occupant_id, representative.pk)
        self.assertEqual(payment.paid_by_name, 'Household Member')
        self.assertEqual(payment.paid_by_relationship, 'Representative')

    def test_repeating_succession_transfer_does_not_duplicate_entries(self):
        succession = self.record_succession()
        before = AccountLedgerEntry.objects.filter(
            source_type='SUCCESSION_TRANSFER',
            assessment=self.assessment,
        ).count()

        results = transfer_succession_assessment_balances(
            succession,
            recorded_by=self.president,
            apply=True,
        )

        after = AccountLedgerEntry.objects.filter(
            source_type='SUCCESSION_TRANSFER',
            assessment=self.assessment,
        ).count()

        self.assertEqual(before, 2)
        self.assertEqual(after, 2)
        self.assertEqual(results[0]['status'], 'already transferred')

    def test_future_assessment_is_charged_to_the_heir(self):
        self.record_succession()

        monthly_category = AssessmentCategory.objects.create(
            code='monthly-dues',
            name='Monthly Dues',
            description='Monthly HOA dues',
            default_amount=Decimal('500.00'),
            frequency='MONTHLY',
            is_active=True,
        )
        future_assessment = Assessment.objects.create(
            property=self.property,
            category=monthly_category,
            amount=Decimal('500.00'),
            description='Assessment created after succession',
            period_start=self.today,
            period_end=self.today,
            due_date=self.today,
            status='VERIFIED',
            created_by=self.president,
            verified_by=self.president,
            verified_at=timezone.now(),
        )
        charge = post_assessment_charge(future_assessment, self.president)

        self.assertEqual(charge.awardee_id, self.heir.pk)
        self.assertEqual(charge.entry_type, 'DEBIT')

    def test_inherited_unpaid_balance_can_pass_through_second_succession(self):
        first_succession = self.record_succession()
        third_awardee = Member.objects.create(
            first_name='Third',
            last_name='Awardee',
            email='third.awardee@example.test',
            status='ACTIVE',
        )

        second_succession_date = self.today + timedelta(days=2)
        second_succession = record_awardee_succession(
            previous_assignment_id=first_succession.successor_assignment_id,
            successor_member=third_awardee,
            effective_date=second_succession_date,
            recorded_by=self.president,
            document_reference='TEST-SECOND-SUCCESSION',
            notes='Synthetic second succession.',
        )

        outgoing = AccountLedgerEntry.objects.get(
            source_key=(
                f'SUCCESSION:{second_succession.pk}:'
                f'ASSESSMENT:{self.assessment.pk}:OUT'
            )
        )
        incoming = AccountLedgerEntry.objects.get(
            source_key=(
                f'SUCCESSION:{second_succession.pk}:'
                f'ASSESSMENT:{self.assessment.pk}:IN'
            )
        )

        self.assertEqual(outgoing.awardee_id, self.heir.pk)
        self.assertEqual(outgoing.entry_type, 'CREDIT')
        self.assertEqual(incoming.awardee_id, third_awardee.pk)
        self.assertEqual(incoming.entry_type, 'DEBIT')
        self.assertEqual(incoming.amount, Decimal('1000.00'))
