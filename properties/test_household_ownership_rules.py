from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from accounts.permissions import has_hoa_permission
from members.models import Member

from .forms import MembershipAssignmentForm, OccupantForm, PropertyForm
from .models import MembershipAssignment, Occupant, Property


class HouseholdAndAwardeeRulesTests(TestCase):
    def setUp(self):
        self.member = Member.objects.create(
            first_name='Alex',
            last_name='Awardee',
            email='alex.awardee@example.test',
            status='ACTIVE',
        )
        self.other_member = Member.objects.create(
            first_name='Taylor',
            last_name='Household',
            email='taylor.household@example.test',
            status='ACTIVE',
        )
        self.property_one = Property.objects.create(
            block_number='A',
            lot_number='001',
            title_status='TITLED',
            title_date=date(2024, 1, 1),
        )
        self.property_two = Property.objects.create(
            block_number='B',
            lot_number='002',
            title_status='TITLED',
            title_date=date(2024, 1, 1),
        )

    def test_awardee_is_owner_and_cannot_own_a_second_lot(self):
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2024, 1, 1),
        )

        second_lot_assignment = MembershipAssignment(
            property=self.property_two,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2025, 1, 1),
        )

        with self.assertRaises(ValidationError):
            second_lot_assignment.full_clean()

    def test_property_form_does_not_create_a_separate_legal_owner(self):
        form = PropertyForm()

        self.assertNotIn('actual_owner', form.fields)
        self.assertNotIn('ownership_effective_date', form.fields)
        self.assertNotIn('ownership_notes', form.fields)

    def test_member_can_be_household_member_elsewhere_without_owning_second_lot(self):
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='HOUSEHOLD',
            start_date=date(2025, 1, 1),
        )

        awardee_assignment = MembershipAssignment(
            property=self.property_two,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2025, 1, 1),
        )

        # Household/resident status at another property is not ownership.
        # The awardee can still own one lot, provided they own no other lot.
        awardee_assignment.full_clean()

    def test_awardee_cannot_own_second_lot_when_first_assignment_has_future_end(self):
        today = date.today()
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=10),
        )
        second_lot = MembershipAssignment(
            property=self.property_two,
            member=self.member,
            relationship='AWARDEE',
            start_date=today,
        )

        with self.assertRaises(ValidationError):
            second_lot.full_clean()

    def test_assignment_form_allows_household_role_on_another_property(self):
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2025, 1, 1),
        )

        form = MembershipAssignmentForm(
            data={
                'member': self.member.pk,
                'relationship': 'HOUSEHOLD',
                'is_primary_contact': False,
                'start_date': date.today().isoformat(),
                'notes': '',
            },
            property_obj=self.property_two,
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_property_cannot_have_a_second_active_awardee(self):
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2025, 1, 1),
        )
        conflicting = MembershipAssignment(
            property=self.property_one,
            member=self.other_member,
            relationship='AWARDEE',
            start_date=date(2025, 1, 1),
        )

        with self.assertRaises(ValidationError):
            conflicting.full_clean()

    def test_assignment_form_does_not_offer_owner_or_authorized_representative(self):
        form = MembershipAssignmentForm(property_obj=self.property_one)
        relationship_values = {value for value, _ in form.fields['relationship'].choices}

        self.assertNotIn('OWNER', relationship_values)
        self.assertNotIn('REPRESENTATIVE', relationship_values)
        self.assertIn('AWARDEE', relationship_values)
        self.assertIn('HOUSEHOLD', relationship_values)

    def test_property_form_uses_date_inputs_and_block_lot_only(self):
        form = PropertyForm()

        self.assertEqual(form.fields['date_first_occupied'].widget.input_type, 'date')
        self.assertEqual(form.fields['date_constructed'].widget.input_type, 'date')
        self.assertIn('block_number', form.fields)
        self.assertIn('lot_number', form.fields)
        self.assertNotIn('address_house_number', form.fields)
        self.assertNotIn('address_street', form.fields)
        self.assertNotIn('year_first_occupied', form.fields)
        self.assertNotIn('year_constructed', form.fields)

    def test_household_member_can_be_current_heir(self):
        assignment = MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2025, 1, 1),
        )
        occupant = Occupant.objects.create(
            assignment=assignment,
            first_name='Taylor',
            last_name='Household',
            is_family_member=True,
            is_current_heir=True,
            start_date=date(2025, 1, 1),
        )

        self.assertTrue(occupant.is_current_heir)
        self.assertTrue(occupant.is_family_member)

    def test_non_family_member_cannot_be_current_heir(self):
        assignment = MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=date(2025, 1, 1),
        )
        occupant = Occupant(
            assignment=assignment,
            first_name='Not',
            last_name='Family',
            is_family_member=False,
            is_current_heir=True,
            start_date=date(2025, 1, 1),
        )

        with self.assertRaises(ValidationError):
            occupant.full_clean()

    def test_president_and_vice_president_can_manage_household_records(self):
        User = get_user_model()
        president = User.objects.create_user(
            username='household_test_president',
            password='test-password-123',
            role='PRESIDENT',
            is_staff=True,
        )
        vice_president = User.objects.create_user(
            username='household_test_vice',
            password='test-password-123',
            role='VICE_PRESIDENT',
            is_staff=True,
        )

        self.assertTrue(has_hoa_permission(president, 'properties.manage_occupants'))
        self.assertTrue(has_hoa_permission(vice_president, 'properties.manage_occupants'))

    def test_household_assignment_elsewhere_does_not_block_single_awardee_lot(self):
        today = date.today()
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='HOUSEHOLD',
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=10),
        )
        awardee_assignment = MembershipAssignment(
            property=self.property_two,
            member=self.member,
            relationship='AWARDEE',
            start_date=today,
        )

        awardee_assignment.full_clean()

    def test_property_cannot_have_overlapping_awardees_when_old_end_is_future(self):
        today = date.today()
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=10),
        )
        conflicting = MembershipAssignment(
            property=self.property_one,
            member=self.other_member,
            relationship='AWARDEE',
            start_date=today,
        )

        with self.assertRaises(ValidationError):
            conflicting.full_clean()

    def test_overlapping_future_primary_contact_is_rejected(self):
        today = date.today()
        MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            is_primary_contact=True,
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=10),
        )
        conflicting = MembershipAssignment(
            property=self.property_one,
            member=self.other_member,
            relationship='CO_OWNER',
            is_primary_contact=True,
            start_date=today,
        )

        with self.assertRaises(ValidationError):
            conflicting.full_clean()

    def test_current_heir_period_cannot_overlap_an_existing_heir_with_future_end(self):
        today = date.today()
        assignment = MembershipAssignment.objects.create(
            property=self.property_one,
            member=self.member,
            relationship='AWARDEE',
            start_date=today - timedelta(days=30),
        )
        Occupant.objects.create(
            assignment=assignment,
            first_name='Existing',
            last_name='Heir',
            is_family_member=True,
            is_current_heir=True,
            start_date=today - timedelta(days=20),
            end_date=today + timedelta(days=10),
        )
        conflicting = Occupant(
            assignment=assignment,
            first_name='New',
            last_name='Heir',
            is_family_member=True,
            is_current_heir=True,
            start_date=today,
        )

        with self.assertRaises(ValidationError):
            conflicting.full_clean()
