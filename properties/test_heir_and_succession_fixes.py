from datetime import date, datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Sum
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserPermissionOverride
from assessments.models import Assessment, AssessmentCategory
from members.models import Member
from payments.ledger_services import (
    post_assessment_charge,
    transfer_succession_assessment_balances,
)
from payments.models import AccountLedgerEntry, Payment
from payments.services import get_assessment_balance
from payments.transaction_services import record_cash_payment
from properties.forms import MembershipAssignmentForm
from properties.models import (
    AwardeeSuccession,
    MembershipAssignment,
    Occupant,
    Property,
)
from properties.services import (
    complete_heir_succession,
    designate_current_heir,
    end_membership_assignment,
    remove_current_heir,
    sync_household_occupant,
    update_membership_assignment,
)


User = get_user_model()


class HeirDesignationAndSuccessionAcceptanceTests(TestCase):
    """Acceptance Tests A through H from FIX_READ_ME.txt."""

    def setUp(self):
        self.president = User.objects.create_user(
            username='fix_president',
            password='test-password-123',
            is_staff=True,
            role='PRESIDENT',
        )
        self.vice_president = User.objects.create_user(
            username='fix_vp',
            password='test-password-123',
            is_staff=True,
            role='VICE_PRESIDENT',
        )
        self.secretary = User.objects.create_user(
            username='fix_secretary',
            password='test-password-123',
            is_staff=True,
            role='SECRETARY',
        )
        self.treasurer = User.objects.create_user(
            username='fix_treasurer',
            password='test-password-123',
            is_staff=True,
            role='TREASURER',
        )
        self.officer = User.objects.create_user(
            username='fix_officer',
            password='test-password-123',
            is_staff=True,
            role='OFFICER',
        )

        self.parent_a = Member.objects.create(
            first_name='Parent',
            last_name='Alpha',
            email='parent.alpha@example.com',
            status='ACTIVE',
        )
        self.parent_b = Member.objects.create(
            first_name='Parent',
            last_name='Beta',
            email='parent.beta@example.com',
            status='ACTIVE',
        )
        self.child_a = Member.objects.create(
            first_name='Child',
            last_name='Alpha',
            email='child.alpha@example.com',
            status='ACTIVE',
        )
        self.child_b = Member.objects.create(
            first_name='Child',
            last_name='Beta',
            email='child.beta@example.com',
            status='ACTIVE',
        )

        self.property = Property.objects.create(
            block_number='10',
            lot_number='12',
            occupancy_status='OCCUPIED',
            title_status='TITLED',
        )

        self.awardee_assignment = MembershipAssignment.objects.create(
            member=self.parent_a,
            property=self.property,
            relationship='AWARDEE',
            is_primary_contact=True,
            start_date=date(2020, 1, 1),
        )
        self.co_owner_assignment = MembershipAssignment.objects.create(
            member=self.parent_b,
            property=self.property,
            relationship='CO_OWNER',
            is_primary_contact=False,
            start_date=date(2020, 1, 1),
        )
        self.child_a_assignment = MembershipAssignment.objects.create(
            member=self.child_a,
            property=self.property,
            relationship='HOUSEHOLD',
            is_primary_contact=False,
            start_date=date(2020, 1, 1),
        )
        self.child_b_assignment = MembershipAssignment.objects.create(
            member=self.child_b,
            property=self.property,
            relationship='HOUSEHOLD',
            is_primary_contact=False,
            start_date=date(2020, 1, 1),
        )

        self.child_a_occupant = Occupant.objects.create(
            assignment=self.child_a_assignment,
            first_name='Child',
            last_name='Alpha',
            relationship_to_awardee='Daughter',
            is_actual_occupant=True,
            is_family_member=True,
            can_pay_dues=True,
            is_current_heir=False,
            start_date=date(2020, 1, 1),
        )
        self.child_b_occupant = Occupant.objects.create(
            assignment=self.child_b_assignment,
            first_name='Child',
            last_name='Beta',
            relationship_to_awardee='Son',
            is_actual_occupant=True,
            is_family_member=True,
            can_pay_dues=True,
            is_current_heir=False,
            start_date=date(2020, 1, 1),
        )

    def _end_existing_ownership(self, end_date=date(2026, 6, 1)):
        end_membership_assignment(
            self.awardee_assignment.pk,
            self.president,
            end_date=end_date,
        )
        end_membership_assignment(
            self.co_owner_assignment.pk,
            self.president,
            end_date=end_date,
        )

    # ------------------------------------------------------------------
    # Architectural check: HEIR is NOT a MembershipAssignment choice
    # ------------------------------------------------------------------
    def test_assignment_form_does_not_include_heir_relationship(self):
        form = MembershipAssignmentForm(property_obj=self.property)
        choice_codes = [code for code, _ in form.fields['relationship'].choices]
        self.assertEqual(choice_codes, ['AWARDEE', 'CO_OWNER', 'HOUSEHOLD', 'TENANT'])
        self.assertNotIn('HEIR', choice_codes)

    def test_household_assignment_automatically_links_member_identity(self):
        member = Member.objects.create(
            first_name='Linked',
            middle_name='M',
            last_name='Member',
            suffix='Jr.',
            contact_number='09171234567',
            email='linked.member@example.com',
            status='ACTIVE',
        )
        assignment = MembershipAssignment.objects.create(
            member=member,
            property=self.property,
            relationship='HOUSEHOLD',
            start_date=date(2026, 7, 1),
        )

        occupant = sync_household_occupant(assignment)

        self.assertEqual(occupant.assignment, assignment)
        self.assertEqual(occupant.first_name, member.first_name)
        self.assertEqual(occupant.middle_name, member.middle_name)
        self.assertEqual(occupant.last_name, member.last_name)
        self.assertEqual(occupant.suffix, member.suffix)
        self.assertEqual(occupant.contact_number, member.contact_number)

    # ------------------------------------------------------------------
    # Test A — Designate an Heir
    # ------------------------------------------------------------------
    def test_a_designate_eligible_household_member_as_current_heir(self):
        # Cannot designate while Awardee or Co-Owner is still active.
        with self.assertRaises(ValidationError):
            designate_current_heir(
                self.property,
                self.child_a_occupant.pk,
                self.president,
            )

        # End Awardee only -> still blocked because Conjugal Co-Owner is active.
        end_membership_assignment(
            self.awardee_assignment.pk,
            self.president,
            end_date=date(2026, 6, 1),
        )
        with self.assertRaises(ValidationError):
            designate_current_heir(
                self.property,
                self.child_a_occupant.pk,
                self.president,
            )

        # End Co-Owner -> now designation is allowed via confirmation view.
        end_membership_assignment(
            self.co_owner_assignment.pk,
            self.president,
            end_date=date(2026, 6, 1),
        )

        self.client.force_login(self.president)
        detail_url = reverse('properties:detail', args=[self.property.pk])
        confirm_url = reverse(
            'properties:designate_heir',
            args=[self.property.pk, self.child_a_occupant.pk],
        )

        # GET shows confirmation page with administrative disclaimer.
        get_resp = self.client.get(confirm_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'does not transfer legal ownership or property title')

        # POST designates the occupant as current heir.
        post_resp = self.client.post(confirm_url)
        self.assertRedirects(post_resp, detail_url)

        self.child_a_occupant.refresh_from_db()
        self.child_a_assignment.refresh_from_db()
        self.assertTrue(self.child_a_occupant.is_current_heir)
        self.assertEqual(self.child_a_occupant.heir_verified_by, self.president)
        self.assertIsNotNone(self.child_a_occupant.heir_verified_at)
        # Heir remains a Household Member until formal succession.
        self.assertEqual(self.child_a_assignment.relationship, 'HOUSEHOLD')

        # Property detail page clearly displays Current Heir.
        detail_resp = self.client.get(detail_url)
        self.assertContains(detail_resp, 'Current Heir')
        self.assertContains(detail_resp, 'Child Alpha')

    # ------------------------------------------------------------------
    # Test B — Only One Current Heir
    # ------------------------------------------------------------------
    def test_b_only_one_current_heir_per_property(self):
        self._end_existing_ownership()
        designate_current_heir(self.property, self.child_a_occupant.pk, self.president)

        with self.assertRaises(ValidationError) as ctx:
            designate_current_heir(
                self.property,
                self.child_b_occupant.pk,
                self.president,
            )

        self.assertIn(
            'Another current heir is already designated for this property. '
            'Remove the existing heir designation before assigning a new one.',
            ' '.join(ctx.exception.messages),
        )

        self.child_b_occupant.refresh_from_db()
        self.assertFalse(self.child_b_occupant.is_current_heir)

    # ------------------------------------------------------------------
    # Test C — Remove the Current Heir and Replace
    # ------------------------------------------------------------------
    def test_c_remove_current_heir_and_designate_replacement(self):
        self._end_existing_ownership()
        designate_current_heir(self.property, self.child_a_occupant.pk, self.president)

        self.client.force_login(self.president)
        remove_url = reverse(
            'properties:remove_heir',
            args=[self.property.pk, self.child_a_occupant.pk],
        )

        # GET shows removal confirmation text.
        get_resp = self.client.get(remove_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'remain recorded as a Household Member')

        # POST removes heir flag without deleting occupant or assignment.
        post_resp = self.client.post(remove_url)
        self.assertRedirects(post_resp, reverse('properties:detail', args=[self.property.pk]))

        self.child_a_occupant.refresh_from_db()
        self.child_a_assignment.refresh_from_db()
        self.assertFalse(self.child_a_occupant.is_current_heir)
        self.assertIsNone(self.child_a_occupant.end_date)
        self.assertEqual(self.child_a_assignment.relationship, 'HOUSEHOLD')
        self.assertIsNone(self.child_a_assignment.end_date)

        # Now Child B can be designated as replacement heir.
        designate_current_heir(self.property, self.child_b_occupant.pk, self.president)
        self.child_b_occupant.refresh_from_db()
        self.assertTrue(self.child_b_occupant.is_current_heir)

    # ------------------------------------------------------------------
    # Test D — Unauthorized Designation (URL & Service)
    # ------------------------------------------------------------------
    def test_d_unauthorized_users_denied_even_on_direct_url_access(self):
        self._end_existing_ownership()
        designate_url = reverse(
            'properties:designate_heir',
            args=[self.property.pk, self.child_a_occupant.pk],
        )
        remove_url = reverse(
            'properties:remove_heir',
            args=[self.property.pk, self.child_a_occupant.pk],
        )
        edit_url = reverse(
            'properties:edit_assignment',
            args=[self.child_a_assignment.pk],
        )
        succession_url = reverse('properties:record_succession', args=[self.property.pk])

        for user in (self.secretary, self.treasurer, self.officer, self.vice_president):
            self.client.force_login(user)
            self.assertEqual(self.client.get(designate_url).status_code, 403, user.role)
            self.assertEqual(self.client.post(designate_url).status_code, 403, user.role)
            self.assertEqual(self.client.post(remove_url).status_code, 403, user.role)
            with self.assertRaises(PermissionDenied):
                designate_current_heir(self.property, self.child_a_occupant.pk, user)

        # Secretary, Treasurer, Officer also cannot edit assignments or complete succession.
        for user in (self.secretary, self.treasurer, self.officer):
            self.client.force_login(user)
            self.assertEqual(self.client.get(edit_url).status_code, 403, user.role)
            self.assertEqual(self.client.get(succession_url).status_code, 403, user.role)

        # An individual override cannot make a Vice President the verifying President.
        UserPermissionOverride.objects.create(
            user=self.vice_president,
            permission_code='properties.manage_heir',
            allowed=True,
            reason='Authorized by President to manage heir designations.',
            granted_by=self.president,
        )
        self.client.force_login(self.vice_president)
        resp = self.client.post(designate_url)
        self.assertEqual(resp.status_code, 403)
        self.child_a_occupant.refresh_from_db()
        self.assertFalse(self.child_a_occupant.is_current_heir)

    # ------------------------------------------------------------------
    # Test E — Edit Active Assignment & Safeguards
    # ------------------------------------------------------------------
    def test_e_edit_active_assignment_and_enforce_restrictions(self):
        self.client.force_login(self.president)
        edit_url = reverse('properties:edit_assignment', args=[self.child_b_assignment.pk])

        # Valid edit: Household Member -> Tenant
        resp = self.client.post(
            edit_url,
            data={
                'relationship': 'TENANT',
                'is_primary_contact': False,
                'start_date': '2020-01-01',
                'notes': 'Updated to tenant.',
            },
        )
        self.assertRedirects(resp, reverse('properties:detail', args=[self.property.pk]))
        self.child_b_assignment.refresh_from_db()
        self.assertEqual(self.child_b_assignment.relationship, 'TENANT')

        # Invalid: cannot assign HEIR as relationship.
        resp_heir = self.client.post(
            edit_url,
            data={
                'relationship': 'HEIR',
                'is_primary_contact': False,
                'start_date': '2020-01-01',
            },
        )
        self.assertEqual(resp_heir.status_code, 200)
        self.assertTrue(resp_heir.context['form'].errors)

        # Invalid: cannot create a second active Awardee on the same property.
        with self.assertRaises(ValidationError):
            update_membership_assignment(
                self.child_b_assignment.pk,
                relationship='AWARDEE',
                acted_by=self.president,
            )

        # Invalid: cannot edit an ended/historical assignment.
        end_membership_assignment(
            self.co_owner_assignment.pk,
            self.president,
            end_date=date(2026, 6, 1),
        )
        with self.assertRaises(ValidationError):
            update_membership_assignment(
                self.co_owner_assignment.pk,
                relationship='TENANT',
                acted_by=self.president,
            )

        # Invalid: cannot change Household assignment off HOUSEHOLD while it holds current heir.
        end_membership_assignment(
            self.awardee_assignment.pk,
            self.president,
            end_date=date(2026, 6, 1),
        )
        designate_current_heir(self.property, self.child_a_occupant.pk, self.president)
        with self.assertRaises(ValidationError):
            update_membership_assignment(
                self.child_a_assignment.pk,
                relationship='TENANT',
                acted_by=self.president,
            )

    # ------------------------------------------------------------------
    # Test F — Heir Becomes Awardee (Succession)
    # ------------------------------------------------------------------
    def test_f_heir_becomes_awardee_via_succession_without_duplicates(self):
        self._end_existing_ownership(end_date=date(2026, 6, 1))
        designate_current_heir(self.property, self.child_a_occupant.pk, self.president)

        self.client.force_login(self.president)
        succession_url = reverse('properties:record_succession', args=[self.property.pk])

        # GET pre-selects the designated heir's member.
        get_resp = self.client.get(succession_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(
            get_resp.context['form'].fields['successor_member'].initial,
            self.child_a,
        )

        # POST completes formal succession without a document reference.
        post_resp = self.client.post(
            succession_url,
            data={
                'successor_member': self.child_a.pk,
                'effective_date': '2026-06-15',
                'notes': 'Approved by HOA Board after deed submission.',
            },
        )
        self.assertRedirects(post_resp, reverse('properties:detail', args=[self.property.pk]))

        self.assertEqual(AwardeeSuccession.objects.filter(property=self.property).count(), 1)
        succession = AwardeeSuccession.objects.get(property=self.property)
        self.assertEqual(succession.document_reference, '')
        self.assertEqual(succession.approved_by, self.president)

        # New Awardee assignment created for Child A.
        new_awardee = succession.successor_assignment
        self.assertEqual(new_awardee.member, self.child_a)
        self.assertEqual(new_awardee.relationship, 'AWARDEE')
        self.assertIsNone(new_awardee.end_date)

        # Previous Awardee & Co-Owner remain preserved in history.
        self.awardee_assignment.refresh_from_db()
        self.co_owner_assignment.refresh_from_db()
        self.assertEqual(self.awardee_assignment.end_date, date(2026, 6, 1))
        self.assertEqual(self.co_owner_assignment.end_date, date(2026, 6, 1))

        # Child A's prior HOUSEHOLD assignment is ended and heir designation cleared.
        self.child_a_assignment.refresh_from_db()
        self.child_a_occupant.refresh_from_db()
        self.assertIsNotNone(self.child_a_assignment.end_date)
        self.assertFalse(self.child_a_occupant.is_current_heir)
        self.assertEqual(
            Occupant.objects.filter(
                assignment__property=self.property,
                is_current_heir=True,
            ).count(),
            0,
        )

        # Remaining household occupant (Child B) stays active and is NOT duplicated.
        self.child_b_assignment.refresh_from_db()
        self.child_b_occupant.refresh_from_db()
        self.assertIsNone(self.child_b_assignment.end_date)
        self.assertIsNone(self.child_b_occupant.end_date)
        self.assertEqual(
            Occupant.objects.filter(
                assignment__property=self.property,
                first_name='Child',
                last_name='Beta',
                end_date__isnull=True,
            ).count(),
            1,
        )

        # New Awardee is NOT duplicated as an active Household occupant.
        self.assertEqual(
            Occupant.objects.filter(
                assignment__property=self.property,
                first_name='Child',
                last_name='Alpha',
                end_date__isnull=True,
            ).count(),
            0,
        )

    # ------------------------------------------------------------------
    # Test G — Financial Ledger Integrity During Succession
    # ------------------------------------------------------------------
    def _member_ledger_balance(self, member):
        entries = AccountLedgerEntry.objects.filter(
            property=self.property,
            awardee=member,
        )
        debits = entries.filter(entry_type='DEBIT').aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00')
        credits = entries.filter(entry_type='CREDIT').aggregate(
            total=Sum('amount')
        )['total'] or Decimal('0.00')
        return debits - credits

    def test_g_financial_ledger_integrity_and_idempotent_balance_transfer(self):
        reg_category = AssessmentCategory.objects.get(code='registration-fee')
        reg_category.default_amount = Decimal('100.00')
        reg_category.save(update_fields=['default_amount'])
        dues_category = AssessmentCategory.objects.get(code='monthly-fee')
        dues_category.default_amount = Decimal('200.00')
        dues_category.save(update_fields=['default_amount'])
        verified_dt = timezone.make_aware(datetime(2026, 5, 10, 9, 0))

        # 1. Paid Registration Fee (100.00) -> settled before succession, should NOT transfer.
        paid_assessment = Assessment.objects.create(
            property=self.property,
            category=reg_category,
            description='HOA Registration Fee',
            amount=Decimal('100.00'),
            due_date=date(2026, 4, 30),
            status='VERIFIED',
            created_by=self.president,
            verified_by=self.president,
            verified_at=verified_dt,
        )
        post_assessment_charge(paid_assessment, recorded_by=self.president)
        payment = record_cash_payment(
            payer=self.parent_a,
            assessment=paid_assessment,
            amount=Decimal('100.00'),
            payment_date=date(2026, 5, 12),
            received_by=self.treasurer,
        )

        # 2. Unpaid verified Monthly Fee (200.00) -> outstanding balance to transfer.
        unpaid_assessment = Assessment.objects.create(
            property=self.property,
            category=dues_category,
            description='May 2026 Dues',
            amount=Decimal('200.00'),
            due_date=date(2026, 5, 31),
            period_start=date(2026, 5, 1),
            period_end=date(2026, 5, 31),
            status='VERIFIED',
            created_by=self.president,
            verified_by=self.president,
            verified_at=verified_dt,
        )
        post_assessment_charge(unpaid_assessment, recorded_by=self.president)

        original_assessment_count = Assessment.objects.count()
        original_payment_count = Payment.objects.count()
        original_charge_entries = AccountLedgerEntry.objects.filter(
            property=self.property,
            source_type='ASSESSMENT',
        ).count()
        original_payment_entries = AccountLedgerEntry.objects.filter(
            property=self.property,
            source_type='PAYMENT',
        ).count()

        self.assertEqual(self._member_ledger_balance(self.parent_a), Decimal('200.00'))
        self.assertEqual(self._member_ledger_balance(self.child_a), Decimal('0.00'))

        # End ownership, designate Child A as heir, and complete succession.
        self._end_existing_ownership(end_date=date(2026, 6, 1))
        designate_current_heir(self.property, self.child_a_occupant.pk, self.president)
        succession = complete_heir_succession(
            self.property,
            successor_member=self.child_a,
            effective_date=date(2026, 6, 15),
            recorded_by=self.president,
            document_reference='BOARD-RES-2026-099',
        )

        # Original assessments, payment, and prior ledger entries remain intact.
        self.assertEqual(Assessment.objects.count(), original_assessment_count)
        self.assertEqual(Payment.objects.count(), original_payment_count)
        self.assertEqual(
            AccountLedgerEntry.objects.filter(
                property=self.property,
                source_type='ASSESSMENT',
            ).count(),
            original_charge_entries,
        )
        self.assertEqual(
            AccountLedgerEntry.objects.filter(
                property=self.property,
                source_type='PAYMENT',
            ).count(),
            original_payment_entries,
        )
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'CONFIRMED')

        # Paid assessment was NOT transferred; unpaid assessment WAS transferred.
        self.assertFalse(
            AccountLedgerEntry.objects.filter(
                source_key=f'SUCCESSION:{succession.pk}:ASSESSMENT:{paid_assessment.pk}:OUT'
            ).exists()
        )
        out_entry = AccountLedgerEntry.objects.get(
            source_key=f'SUCCESSION:{succession.pk}:ASSESSMENT:{unpaid_assessment.pk}:OUT'
        )
        in_entry = AccountLedgerEntry.objects.get(
            source_key=f'SUCCESSION:{succession.pk}:ASSESSMENT:{unpaid_assessment.pk}:IN'
        )
        self.assertEqual(out_entry.awardee, self.parent_a)
        self.assertEqual(out_entry.entry_type, 'CREDIT')
        self.assertEqual(out_entry.amount, Decimal('200.00'))

        self.assertEqual(in_entry.awardee, self.child_a)
        self.assertEqual(in_entry.entry_type, 'DEBIT')
        self.assertEqual(in_entry.amount, Decimal('200.00'))

        # Net ledger balance moved cleanly from Parent A (0.00) to Child A (200.00).
        self.assertEqual(self._member_ledger_balance(self.parent_a), Decimal('0.00'))
        self.assertEqual(self._member_ledger_balance(self.child_a), Decimal('200.00'))

        # Calling the transfer service a second time is idempotent (no duplicate entries).
        transfer_count_before = AccountLedgerEntry.objects.filter(
            source_type='ADJUSTMENT',
            assessment=unpaid_assessment,
        ).count()
        second_run = transfer_succession_assessment_balances(
            succession,
            recorded_by=self.president,
            apply=True,
        )
        self.assertEqual(len(second_run), 0)
        self.assertEqual(
            AccountLedgerEntry.objects.filter(
                source_type='ADJUSTMENT',
                assessment=unpaid_assessment,
            ).count(),
            transfer_count_before,
        )

        payment = record_cash_payment(
            payer=self.child_a,
            actual_payer=self.child_a,
            assessment=unpaid_assessment,
            amount=Decimal('200.00'),
            payment_date=date(2026, 6, 16),
            received_by=self.treasurer,
        )
        self.assertEqual(payment.payer, self.child_a)
        self.assertEqual(payment.actual_payer, self.child_a)
        self.assertEqual(
            get_assessment_balance(unpaid_assessment),
            Decimal('0.00'),
        )
        self.assertEqual(
            self._member_ledger_balance(self.child_a),
            Decimal('0.00'),
        )

    # ------------------------------------------------------------------
    # Test H — Historical Occupants Cannot Be Designated as Current Heir
    # ------------------------------------------------------------------
    def test_h_ending_assignment_archives_occupants_and_blocks_heir_designation(self):
        self._end_existing_ownership(end_date=date(2026, 6, 1))

        # Property remains OCCUPIED because active household occupants still exist.
        self.property.refresh_from_db()
        self.assertEqual(self.property.occupancy_status, 'OCCUPIED')

        # End Child A's household assignment -> Child A's occupant becomes historical.
        end_membership_assignment(
            self.child_a_assignment.pk,
            self.president,
            end_date=date(2026, 6, 5),
        )

        self.child_a_occupant.refresh_from_db()
        self.assertEqual(self.child_a_occupant.end_date, date(2026, 6, 5))
        self.assertFalse(self.child_a_occupant.is_current_heir)

        # Historical occupant still exists in DB and appears in historical_occupants on detail page.
        self.client.force_login(self.president)
        detail_resp = self.client.get(reverse('properties:detail', args=[self.property.pk]))
        self.assertIn(self.child_a_occupant, list(detail_resp.context['historical_occupants']))
        self.assertNotIn(self.child_a_occupant, detail_resp.context['current_occupants'])
        child_a_history = [
            row
            for row in detail_resp.context['property_history']
            if row['person'] == self.child_a
        ]
        self.assertEqual(len(child_a_history), 1)
        self.assertEqual(child_a_history[0]['record_type'], 'Assignment')

        # Attempting to designate the historical occupant as current heir is rejected.
        with self.assertRaises(ValidationError):
            designate_current_heir(
                self.property,
                self.child_a_occupant.pk,
                self.president,
            )

        self.child_a_occupant.refresh_from_db()
        self.assertFalse(self.child_a_occupant.is_current_heir)
