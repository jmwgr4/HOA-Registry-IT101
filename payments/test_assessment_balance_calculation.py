from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from assessments.models import Assessment, AssessmentCategory
from members.models import Member
from payments.models import AccountLedgerEntry, Payment, PaymentAllocation
from payments.services import get_assessment_balance
from properties.models import MembershipAssignment, Property
from receipts.models import Receipt


class AssessmentBalanceCalculationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.president = User.objects.create_user(
            username='balance_test_president',
            password='test-password-123',
            role='PRESIDENT',
            is_staff=True,
        )
        self.member = Member.objects.create(
            first_name='Balance',
            last_name='Awardee',
            email='balance.awardee@example.test',
            status='ACTIVE',
        )
        self.property = Property.objects.create(
            block_number='BAL',
            lot_number='001',
            title_status='TITLED',
            title_date=date(2024, 1, 1),
        )
        MembershipAssignment.objects.create(
            property=self.property,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2024, 1, 1),
        )
        self.category = AssessmentCategory.objects.create(
            code='monthly-dues',
            name='Monthly Dues',
            default_amount=Decimal('500.00'),
            frequency='MONTHLY',
            is_active=True,
        )
        self.assessment = Assessment.objects.create(
            property=self.property,
            category=self.category,
            amount=Decimal('500.00'),
            description='Balance test assessment',
            due_date=date(2025, 1, 1),
            status='VERIFIED',
            created_by=self.president,
            verified_by=self.president,
        )
        self.charge = AccountLedgerEntry.objects.create(
            awardee=self.member,
            property=self.property,
            category=self.category,
            assessment=self.assessment,
            entry_type='DEBIT',
            source_type='ASSESSMENT',
            amount=Decimal('500.00'),
            effective_date=date(2025, 1, 1),
            source_key=f'ASSESSMENT:{self.assessment.pk}:CHARGE',
            description='Assessment charge',
            recorded_by=self.president,
        )

    def make_payment(self, amount):
        return Payment.objects.create(
            property=self.property,
            payer=self.member,
            amount=amount,
            payment_date=date(2025, 1, 10),
            payment_method='CASH',
            status='CONFIRMED',
            received_by=self.president,
            paid_by_type='AWARDEE',
            paid_by_name=str(self.member),
        )

    def make_receipt(self, payment, number):
        return Receipt.objects.create(
            payment=payment,
            receipt_number=number,
            issue_date=payment.payment_date,
            payer_name=str(self.member),
            property_description=str(self.property),
            amount=payment.amount,
            payment_date=payment.payment_date,
            payment_method=payment.payment_method,
            received_by_name=str(self.president),
            issued_by=self.president,
            issued_by_name=str(self.president),
            status='ISSUED',
        )

    def test_receipt_without_allocation_does_not_settle_assessment(self):
        payment = self.make_payment(Decimal('500.00'))
        self.make_receipt(payment, 'BAL-ORPHAN-001')

        self.assertEqual(
            get_assessment_balance(self.assessment),
            Decimal('500.00'),
        )

    def test_confirmed_allocation_reduces_balance_without_double_counting_ledger_credit(self):
        payment = self.make_payment(Decimal('500.00'))
        allocation = PaymentAllocation.objects.create(
            payment=payment,
            assessment=self.assessment,
            amount=Decimal('500.00'),
        )
        AccountLedgerEntry.objects.create(
            awardee=self.member,
            property=self.property,
            category=self.category,
            assessment=self.assessment,
            payment=payment,
            entry_type='CREDIT',
            source_type='PAYMENT',
            amount=Decimal('500.00'),
            effective_date=payment.payment_date,
            source_key=f'PAYMENT:{payment.pk}:ALLOCATION:{allocation.pk}',
            description='Payment collection',
            recorded_by=self.president,
        )

        self.assertEqual(
            get_assessment_balance(self.assessment),
            Decimal('0.00'),
        )

    def test_allocation_reduces_balance_even_if_legacy_ledger_credit_is_missing(self):
        payment = self.make_payment(Decimal('500.00'))
        PaymentAllocation.objects.create(
            payment=payment,
            assessment=self.assessment,
            amount=Decimal('500.00'),
        )

        self.assertEqual(
            get_assessment_balance(self.assessment),
            Decimal('0.00'),
        )

    def test_succession_transfer_pair_does_not_change_total_assessment_balance(self):
        heir = Member.objects.create(
            first_name='Successor',
            last_name='Heir',
            email='balance.heir@example.test',
            status='ACTIVE',
        )
        for entry_type, awardee, key in (
            ('CREDIT', self.member, 'SUCCESSION:1:ASSESSMENT:1:OUT'),
            ('DEBIT', heir, 'SUCCESSION:1:ASSESSMENT:1:IN'),
        ):
            AccountLedgerEntry.objects.create(
                awardee=awardee,
                property=self.property,
                category=self.category,
                assessment=self.assessment,
                entry_type=entry_type,
                source_type='SUCCESSION_TRANSFER',
                amount=Decimal('500.00'),
                effective_date=date(2025, 2, 1),
                source_key=key,
                description='Inherited balance transfer',
                recorded_by=self.president,
            )

        self.assertEqual(
            get_assessment_balance(self.assessment),
            Decimal('500.00'),
        )

    def test_old_assessment_without_ledger_falls_back_to_confirmed_allocations(self):
        self.charge.delete()
        payment = self.make_payment(Decimal('200.00'))
        PaymentAllocation.objects.create(
            payment=payment,
            assessment=self.assessment,
            amount=Decimal('200.00'),
        )

        self.assertEqual(
            get_assessment_balance(self.assessment),
            Decimal('300.00'),
        )


class HouseholdRepresentativeFormTests(TestCase):
    def test_current_household_member_is_valid_representative_even_without_extra_flag(self):
        from payments.forms import PaymentForm
        from properties.models import Occupant

        User = get_user_model()
        president = User.objects.create_user(
            username='household_rep_form_president',
            password='test-password-123',
            role='PRESIDENT',
            is_staff=True,
        )
        member = Member.objects.create(
            first_name='Household',
            last_name='Representative',
            email='household.rep@example.test',
            status='ACTIVE',
        )
        property_obj = Property.objects.create(
            block_number='REP',
            lot_number='001',
            title_status='TITLED',
            title_date=date(2024, 1, 1),
        )
        today = timezone.localdate()
        assignment = MembershipAssignment.objects.create(
            property=property_obj,
            member=member,
            relationship='AWARDEE',
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=10),
        )
        occupant = Occupant.objects.create(
            assignment=assignment,
            first_name='Jamie',
            last_name='Representative',
            is_family_member=True,
            can_pay_dues=False,
            start_date=today - timedelta(days=10),
            end_date=today + timedelta(days=5),
        )

        form = PaymentForm()
        self.assertTrue(
            form.fields['paid_by_occupant'].queryset.filter(pk=occupant.pk).exists()
        )
        self.assertTrue(
            form.fields['payer'].queryset.filter(pk=member.pk).exists()
        )
