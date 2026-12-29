from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from rest_framework.test import APITestCase
from rest_framework import status

from accounts.models import UserPermissionOverride
from accounts.permission_codes import PRESIDENT_PERMISSIONS, VICE_PRESIDENT_PERMISSIONS
from payments.transaction_services import record_cash_payment
from payments.adjustment_services import approve_financial_adjustment
from properties.services import record_awardee_succession
from accounts.permissions import has_hoa_permission
from members.models import Member
from properties.models import Property, MembershipAssignment
from assessments.models import Assessment, AssessmentCategory


User = get_user_model()


class HOARolePermissionMatrixTests(TestCase):
    def make_user(self, username, role):
        return User.objects.create_user(
            username=username, password='test-password-123', is_staff=True, role=role
        )

    def test_president_has_full_operational_permissions(self):
        president = self.make_user('perm_full_president', 'PRESIDENT')
        for permission in PRESIDENT_PERMISSIONS:
            self.assertTrue(has_hoa_permission(president, permission), permission)
        # Financial source records remain immutable; corrections use adjustments.
        self.assertFalse(has_hoa_permission(president, 'payments.change_payment'))
        self.assertFalse(has_hoa_permission(president, 'payments.delete_payment'))

    def test_secretary_can_add_members_and_lots_but_not_assign_lots(self):
        secretary = self.make_user('perm_secretary', 'SECRETARY')
        self.assertTrue(has_hoa_permission(secretary, 'members.view_member'))
        self.assertTrue(has_hoa_permission(secretary, 'members.add_member'))
        self.assertFalse(has_hoa_permission(secretary, 'members.change_member'))
        self.assertFalse(has_hoa_permission(secretary, 'members.deactivate_member'))
        self.assertTrue(has_hoa_permission(secretary, 'properties.view_property'))
        self.assertTrue(has_hoa_permission(secretary, 'properties.add_property'))
        self.assertFalse(has_hoa_permission(secretary, 'properties.assign_lot'))
        self.assertFalse(has_hoa_permission(secretary, 'assessments.add_assessment'))
        self.assertFalse(has_hoa_permission(secretary, 'payments.record_payment'))

    def test_treasurer_can_record_cash_and_view_receipts_but_not_edit_records(self):
        treasurer = self.make_user('perm_treasurer', 'TREASURER')
        self.assertTrue(has_hoa_permission(treasurer, 'payments.record_payment'))
        self.assertTrue(has_hoa_permission(treasurer, 'receipts.view_receipt'))
        self.assertTrue(has_hoa_permission(treasurer, 'receipts.generate_receipt'))
        self.assertFalse(has_hoa_permission(treasurer, 'members.change_member'))
        self.assertFalse(has_hoa_permission(treasurer, 'assessments.change_assessment'))
        self.assertFalse(has_hoa_permission(treasurer, 'payments.change_payment'))
        self.assertFalse(has_hoa_permission(treasurer, 'payments.delete_payment'))
        self.assertFalse(has_hoa_permission(treasurer, 'members.add_member'))
        self.assertFalse(has_hoa_permission(treasurer, 'properties.add_property'))
        self.assertFalse(has_hoa_permission(treasurer, 'properties.assign_lot'))
        self.assertFalse(has_hoa_permission(treasurer, 'reports.view_reports'))
        self.assertFalse(has_hoa_permission(treasurer, 'reports.verify_financial_report'))

    def test_vice_president_cannot_create_or_delete_assessments(self):
        vice = self.make_user('perm_vice', 'VICE_PRESIDENT')
        self.assertTrue(has_hoa_permission(vice, 'assessments.view_assessment'))
        self.assertTrue(has_hoa_permission(vice, 'assessments.change_assessment'))
        self.assertFalse(has_hoa_permission(vice, 'assessments.add_assessment'))
        self.assertFalse(has_hoa_permission(vice, 'assessments.delete_assessment'))

    def test_other_officer_has_no_elevated_permissions_by_default(self):
        officer = self.make_user('perm_other', 'OFFICER')
        self.assertTrue(has_hoa_permission(officer, 'accounts.access_dashboard'))
        self.assertFalse(has_hoa_permission(officer, 'members.add_member'))
        self.assertFalse(has_hoa_permission(officer, 'properties.add_property'))
        self.assertFalse(has_hoa_permission(officer, 'properties.assign_lot'))

    def test_individual_allow_and_deny_overrides_take_precedence(self):
        officer = self.make_user('perm_override', 'OFFICER')
        president = self.make_user('perm_override_granter', 'PRESIDENT')
        UserPermissionOverride.objects.create(
            user=officer, permission_code='members.add_member', allowed=True,
            reason='Temporary Secretary-level member registration', granted_by=president
        )
        self.assertTrue(has_hoa_permission(officer, 'members.add_member'))

        secretary = self.make_user('perm_deny_secretary', 'SECRETARY')
        UserPermissionOverride.objects.create(
            user=secretary, permission_code='members.add_member', allowed=False,
            reason='Temporary restriction during review', granted_by=president
        )
        self.assertFalse(has_hoa_permission(secretary, 'members.add_member'))

    def test_django_superuser_flag_does_not_bypass_hoa_role_restrictions(self):
        vice = User.objects.create_user(
            username='perm_superuser_vice', password='test-password-123',
            is_staff=True, is_superuser=True, role='VICE_PRESIDENT'
        )
        officer = User.objects.create_user(
            username='perm_superuser_officer', password='test-password-123',
            is_staff=True, is_superuser=True, role='OFFICER'
        )
        self.assertFalse(has_hoa_permission(vice, 'assessments.add_assessment'))
        self.assertFalse(has_hoa_permission(vice, 'assessments.delete_assessment'))
        self.assertFalse(has_hoa_permission(officer, 'members.add_member'))
        self.assertTrue(has_hoa_permission(officer, 'accounts.access_dashboard'))

    def test_inactive_and_non_staff_users_have_no_hoa_permissions(self):
        inactive = User.objects.create_user(
            username='perm_inactive', is_staff=True, is_active=False, role='PRESIDENT'
        )
        regular = User.objects.create_user(username='perm_regular', is_staff=False, role='PRESIDENT')
        self.assertFalse(has_hoa_permission(inactive, 'members.add_member'))
        self.assertFalse(has_hoa_permission(regular, 'members.add_member'))

    def test_vice_president_has_president_permissions_except_assessment_create_and_delete(self):
        self.assertSetEqual(
            set(VICE_PRESIDENT_PERMISSIONS),
            set(PRESIDENT_PERMISSIONS) - {
                'assessments.add_assessment',
                'assessments.add_assessment_category',
                'assessments.delete_assessment',
                'properties.manage_heir',
                'accounts.manage_officers',
                'accounts.manage_officer_permissions',
            },
        )

    def test_secretary_level_override_grants_browse_and_add_only(self):
        officer = self.make_user('perm_secretary_level_override', 'OFFICER')
        president = self.make_user('perm_secretary_level_granter', 'PRESIDENT')
        for code in (
            'members.view_member',
            'members.add_member',
            'properties.view_property',
            'properties.add_property',
        ):
            UserPermissionOverride.objects.create(
                user=officer,
                permission_code=code,
                allowed=True,
                reason='Explicit Secretary-level registration authorization.',
                granted_by=president,
            )
        self.assertTrue(has_hoa_permission(officer, 'members.add_member'))
        self.assertTrue(has_hoa_permission(officer, 'properties.add_property'))
        self.assertFalse(has_hoa_permission(officer, 'properties.assign_lot'))
        self.assertFalse(has_hoa_permission(officer, 'members.change_member'))

    def test_only_authorized_president_or_vice_president_can_grant_overrides(self):
        officer = self.make_user('perm_override_target', 'OFFICER')
        unauthorized_grantor = self.make_user('perm_override_unprivileged_grantor', 'SECRETARY')
        override = UserPermissionOverride(
            user=officer,
            permission_code='members.add_member',
            allowed=True,
            reason='Attempted unauthorized grant.',
            granted_by=unauthorized_grantor,
        )
        with self.assertRaises(ValidationError):
            override.full_clean()

    def test_overrides_cannot_be_assigned_to_non_staff_users(self):
        regular = User.objects.create_user(username='perm_override_regular', is_staff=False)
        president = self.make_user('perm_override_regular_granter', 'PRESIDENT')
        override = UserPermissionOverride(
            user=regular,
            permission_code='members.add_member',
            allowed=True,
            reason='Invalid non-officer grant.',
            granted_by=president,
        )
        with self.assertRaises(ValidationError):
            override.full_clean()

    def test_lot_creation_override_does_not_grant_assignment(self):
        officer = self.make_user('perm_lot_add_only', 'OFFICER')
        president = self.make_user('perm_lot_granter', 'PRESIDENT')
        UserPermissionOverride.objects.create(
            user=officer,
            permission_code='properties.add_property',
            allowed=True,
            reason='Authorized to add lot-list entries only.',
            granted_by=president,
        )
        self.assertTrue(has_hoa_permission(officer, 'properties.add_property'))
        self.assertFalse(has_hoa_permission(officer, 'properties.assign_lot'))

    def test_president_only_assessment_permissions_cannot_be_delegated(self):
        officer = self.make_user('perm_no_assessment_delegate', 'OFFICER')
        president = self.make_user('perm_no_assessment_granter', 'PRESIDENT')
        override = UserPermissionOverride(
            user=officer,
            permission_code='assessments.add_assessment',
            allowed=True,
            reason='Attempted invalid delegation.',
            granted_by=president,
        )
        with self.assertRaises(ValidationError):
            override.full_clean()

    def test_record_payment_permission_alone_is_not_enough_without_receipt_permission(self):
        officer = self.make_user('perm_payment_without_receipt', 'OFFICER')
        president = self.make_user('perm_payment_receipt_granter', 'PRESIDENT')
        UserPermissionOverride.objects.create(
            user=officer,
            permission_code='payments.record_payment',
            allowed=True,
            reason='Temporary payment recording authorization.',
            granted_by=president,
        )
        self.assertTrue(has_hoa_permission(officer, 'payments.record_payment'))
        self.assertFalse(has_hoa_permission(officer, 'receipts.generate_receipt'))
        with self.assertRaises(PermissionDenied):
            record_cash_payment(
                payer=None,
                assessment=None,
                amount=None,
                payment_date=None,
                received_by=officer,
            )

    def test_adjustment_service_rejects_officer_without_adjustment_permission(self):
        officer = self.make_user('perm_adjustment_service_officer', 'OFFICER')
        with self.assertRaises(PermissionDenied):
            approve_financial_adjustment(1, officer)

    def test_succession_service_rejects_officer_without_succession_permission(self):
        officer = self.make_user('perm_succession_service_officer', 'OFFICER')
        with self.assertRaises(PermissionDenied):
            record_awardee_succession(
                previous_assignment_id=1,
                successor_member=None,
                effective_date=date(2026, 12, 1),
                recorded_by=officer,
            )

    def test_direct_payment_service_rejects_officer_without_payment_permission(self):
        officer = self.make_user('perm_service_officer', 'OFFICER')
        with self.assertRaises(PermissionDenied):
            record_cash_payment(
                payer=None,
                assessment=None,
                amount=None,
                payment_date=None,
                received_by=officer,
            )


class HOARoleHTMLAccessTests(TestCase):
    def make_user(self, username, role):
        return User.objects.create_user(
            username=username, password='test-password-123', is_staff=True, role=role
        )

    def test_secretary_can_add_member_but_cannot_edit_member(self):
        secretary = self.make_user('html_secretary', 'SECRETARY')
        member = Member.objects.create(first_name='Test', last_name='Member')
        self.client.force_login(secretary)
        self.assertEqual(self.client.get(reverse('members:create')).status_code, 200)
        self.assertEqual(self.client.get(reverse('members:update', args=[member.pk])).status_code, 403)

    def test_secretary_can_add_lot_but_cannot_assign_lot(self):
        secretary = self.make_user('html_secretary_lot', 'SECRETARY')
        property_obj = Property.objects.create(block_number='SEC', lot_number='001')
        self.client.force_login(secretary)
        self.assertEqual(self.client.get(reverse('properties:create')).status_code, 200)
        self.assertEqual(self.client.get(reverse('properties:assign', args=[property_obj.pk])).status_code, 403)

    def test_treasurer_can_record_payment_but_cannot_create_assessment_or_view_broad_reports(self):
        treasurer = self.make_user('html_treasurer', 'TREASURER')
        self.client.force_login(treasurer)
        self.assertEqual(self.client.get(reverse('payments:create')).status_code, 200)
        self.assertEqual(self.client.get(reverse('assessments:create')).status_code, 403)
        self.assertEqual(self.client.get(reverse('reports:index')).status_code, 403)

    def test_vice_president_cannot_open_assessment_create_page(self):
        vice = self.make_user('html_vice', 'VICE_PRESIDENT')
        self.client.force_login(vice)
        self.assertEqual(self.client.get(reverse('assessments:create')).status_code, 403)

    def test_dashboard_hides_modules_without_view_permissions(self):
        officer = self.make_user('html_other_officer', 'OFFICER')
        self.client.force_login(officer)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, reverse('members:list'))
        self.assertNotContains(response, reverse('properties:list'))
        self.assertNotContains(response, reverse('payments:list'))


class HOARoleAPIAccessTests(APITestCase):
    def make_user(self, username, role):
        return User.objects.create_user(
            username=username, password='test-password-123', is_staff=True, role=role
        )

    def test_secretary_can_add_member_through_api_but_cannot_edit(self):
        secretary = self.make_user('api_secretary', 'SECRETARY')
        member = Member.objects.create(first_name='Original', last_name='Member')
        self.client.force_authenticate(secretary)
        response = self.client.post('/api/members/', {'first_name': 'New', 'last_name': 'Member'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.client.patch(f'/api/members/{member.pk}/', {'first_name': 'Changed'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_secretary_can_add_lot_through_api(self):
        secretary = self.make_user('api_secretary_add_lot', 'SECRETARY')
        self.client.force_authenticate(secretary)
        response = self.client.post(
            '/api/properties/',
            {'block_number': 'SEC-API', 'lot_number': '001'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_vice_president_cannot_create_assessment_through_api(self):
        vice = self.make_user('api_vice_no_assessment_create', 'VICE_PRESIDENT')
        self.client.force_authenticate(vice)
        response = self.client.post('/api/assessments/', {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_vice_president_cannot_delete_assessment_through_api(self):
        from datetime import date
        vice = self.make_user('api_vice_no_assessment_delete', 'VICE_PRESIDENT')
        property_obj = Property.objects.create(block_number='VP-API', lot_number='001')
        category = AssessmentCategory.objects.create(
            code='vp-test-assessment', name='VP Test Assessment'
        )
        assessment = Assessment.objects.create(
            property=property_obj, category=category, amount='100.00',
            description='Permission test only', due_date=date(2026, 12, 1),
            status='PENDING',
        )
        self.client.force_authenticate(vice)
        response = self.client.delete(f'/api/assessments/{assessment.pk}/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Assessment.objects.filter(pk=assessment.pk).exists())

    def test_vice_president_can_edit_pending_assessment_through_api(self):
        from datetime import date
        vice = self.make_user('api_vice_can_edit_assessment', 'VICE_PRESIDENT')
        property_obj = Property.objects.create(block_number='VP-EDIT', lot_number='001', title_status='TITLED')
        category, _ = AssessmentCategory.objects.get_or_create(
            code='registration-fee',
            defaults={'name': 'Registration Fee'},
        )
        assessment = Assessment.objects.create(
            property=property_obj, category=category, amount='100.00',
            description='Original description', due_date=date(2026, 12, 1),
            status='PENDING',
        )
        self.client.force_authenticate(vice)
        response = self.client.patch(
            f'/api/assessments/{assessment.pk}/',
            {'description': 'Updated by Vice President'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        assessment.refresh_from_db()
        self.assertEqual(assessment.description, 'Updated by Vice President')

    def test_payment_api_requires_receipt_permission_as_well_as_record_permission(self):
        officer = self.make_user('api_payment_no_receipt_permission', 'OFFICER')
        president = self.make_user('api_payment_permission_granter', 'PRESIDENT')
        UserPermissionOverride.objects.create(
            user=officer,
            permission_code='payments.record_payment',
            allowed=True,
            reason='Test grant: payment recording only.',
            granted_by=president,
        )
        self.client.force_authenticate(officer)
        response = self.client.post('/api/payments/', {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_secretary_cannot_assign_lot_through_api(self):
        secretary = self.make_user('api_secretary_assignment', 'SECRETARY')
        member = Member.objects.create(first_name='Test', last_name='Member')
        property_obj = Property.objects.create(block_number='API', lot_number='001')
        self.client.force_authenticate(secretary)
        response = self.client.post('/api/membership-assignments/', {
            'member': member.pk, 'property': property_obj.pk, 'relationship': 'OWNER'
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class HOAAdminPermissionTests(TestCase):
    def make_user(self, username, role):
        return User.objects.create_user(
            username=username, password='test-password-123', is_staff=True, role=role
        )

    def test_assessment_admin_cannot_bypass_assessment_workflow(self):
        president = self.make_user('admin_guard_president', 'PRESIDENT')
        self.client.force_login(president)
        response = self.client.get(reverse('admin:assessments_assessment_add'))
        self.assertEqual(response.status_code, 403)

    def test_payment_admin_is_read_only_even_for_president(self):
        from payments.models import Payment
        from members.models import Member
        from properties.models import Property
        president = self.make_user('admin_guard_payment_president', 'PRESIDENT')
        member = Member.objects.create(first_name='Admin', last_name='Test')
        property_obj = Property.objects.create(block_number='ADM', lot_number='001')
        payment = Payment.objects.create(
            payer=member, property=property_obj, amount='1.00',
            payment_date=date(2026, 12, 1), received_by=president,
        )
        self.client.force_login(president)
        response = self.client.get(reverse('admin:payments_payment_change', args=[payment.pk]))
        # Read-only admin detail is allowed, but editing is not.
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            reverse('admin:payments_payment_change', args=[payment.pk]),
            {'notes': 'tampered', '_save': 'Save'},
        )
        self.assertEqual(response.status_code, 403)

    def test_vice_president_cannot_promote_user_to_president(self):
        vice = self.make_user('admin_guard_vice', 'VICE_PRESIDENT')
        self.client.force_login(vice)
        response = self.client.get(reverse('admin:accounts_user_add'))
        self.assertIn(response.status_code, (302, 403))
