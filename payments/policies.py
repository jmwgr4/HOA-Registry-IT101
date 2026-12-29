from decimal import Decimal

from django.core.exceptions import ValidationError

from assessments.models import Assessment
from properties.models import MembershipAssignment

from .services import get_assessment_balance

from .models import AccountLedgerEntry


ALLOWED_CATEGORIES = {
    'registration-fee',
    'monthly-fee',
}


def normalize_category_code(code):
    normalized = code.strip().lower().replace('_', '-')
    if normalized == 'monthly-dues':
        return 'monthly-fee'
    return normalized


def get_current_awardee_assignment(payer, property_obj):

    assignments = MembershipAssignment.objects.filter(
        member=payer,
        property=property_obj,
        relationship__in=['AWARDEE', 'OWNER'],
        end_date__isnull=True
    )

    if assignments.count() != 1:
        raise ValidationError(
            'The property must have exactly one current awardee assignment.'
        )

    return assignments.first()


def validate_cash_payment(
    payer,
    assessment,
    amount,
    actual_payer=None,
    paid_by_occupant=None,
):

    # 1. Validate the awardee.
    if payer.status != 'ACTIVE':
        raise ValidationError('The awardee must have an active member record.')

    # 2. Validate the assessment.
    if assessment.status != 'VERIFIED':
        raise ValidationError('Only verified assessments can receive payments.')

    # 3. Validate property title.
    if assessment.property.title_status != 'TITLED':
        raise ValidationError('Only titled properties are eligible for payment.')

    # 4. Verify that payer is the current responsible awardee/account holder.
    assignment = get_current_awardee_assignment( payer, assessment.property)

    # 5. Validate the actual person paying.
    actual_payer = actual_payer or payer

    if actual_payer.status != 'ACTIVE':
        raise ValidationError(
            'The actual payer must have an active member record.'
        )

    actual_assignment = MembershipAssignment.objects.filter(
        member=actual_payer,
        property=assessment.property,
        end_date__isnull=True,
    ).select_related('member').first()

    if actual_assignment is None:
        raise ValidationError(
            'The actual payer must have an active assignment to this property.'
        )

    if paid_by_occupant:

        if paid_by_occupant.assignment_id != actual_assignment.pk:
            raise ValidationError(
                'The selected occupant must belong to the actual payer assignment.'
            )

        if not paid_by_occupant.is_current:
            raise ValidationError(
                'The selected family member is no longer active.'
            )

    # 6. Validate assessment category.
    code = normalize_category_code(assessment.category.code)

    if code not in ALLOWED_CATEGORIES:
        raise ValidationError(
            'Only Registration Fee and Monthly Fee can be paid.'
        )

    # 7. Determine the outstanding balance.
    balance = get_assessment_balance(assessment)

    if balance <= Decimal('0.00'):
        raise ValidationError(
            'This assessment has already been fully paid.'
        )

    # 8. Require complete payment.
    if amount != balance:
        raise ValidationError(
            f'Full payment is required. '
            f'Outstanding amount: PHP {balance:,.2f}.'
        )

    # 9. Registration Fee must be settled first.
    if code == 'monthly-fee':

        registration_assessments = Assessment.objects.filter(
            property=assessment.property,
            status='VERIFIED'
        ).select_related('category')

        registrations = [
            item
            for item in registration_assessments
            if normalize_category_code(item.category.code)
            == 'registration-fee'
        ]

        if not registrations:
            raise ValidationError(
                'A verified Registration Fee assessment must exist first.'
            )

        for registration in registrations:

            registration_balance = get_assessment_balance(
                registration
            )

            if registration_balance > Decimal('0.00'):
                raise ValidationError(
                    'The Registration Fee must be fully paid before '
                    'Monthly Fee can be paid.'
                )

    # Verify that the original assessment charge exists.
    original_charge = AccountLedgerEntry.objects.filter(source_key=f'ASSESSMENT:{assessment.pk}:CHARGE').first()

    if not original_charge:
        raise ValidationError(
            'The original assessment charge is missing from the ledger. '
            'Payment cannot proceed until the ledger is reconciled.')

    if (
        original_charge.assessment_id != assessment.pk
        or original_charge.property_id != assessment.property_id
        or original_charge.category_id != assessment.category_id
        or original_charge.entry_type != 'DEBIT'
        or original_charge.source_type != 'ASSESSMENT'
        or original_charge.amount != assessment.amount):

        raise ValidationError(
            'The original assessment ledger entry is inconsistent. '
            'Payment requires manual review.')

    return assignment