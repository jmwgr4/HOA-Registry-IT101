from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from assessments.models import Assessment
from properties.models import MembershipAssignment

from .models import AccountLedgerEntry, Payment
from .services import get_assessment_balance


ALLOWED_CATEGORIES = {
    'registration-fee',
    'monthly-dues',
}


def normalize_category_code(code):
    return (code or '').strip().lower().replace('_', '-')


def member_full_name(member):
    return ' '.join(
        part.strip()
        for part in (
            member.first_name,
            member.middle_name,
            member.last_name,
            member.suffix,
        )
        if part and part.strip()
    )


def get_current_awardee_assignment(payer, property_obj, effective_date=None):
    """Resolve the single awardee responsible for a property on a date."""
    effective_date = effective_date or timezone.localdate()

    assignments = MembershipAssignment.objects.filter(
        property=property_obj,
        relationship='AWARDEE',
        start_date__lte=effective_date,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=effective_date)
    ).select_related('member')

    if assignments.count() != 1:
        raise ValidationError(
            'The property must have exactly one recognized awardee '
            'on the payment date.'
        )

    assignment = assignments.first()

    if assignment.member_id != payer.pk:
        raise ValidationError(
            'The selected account holder is not the awardee responsible '
            'for this property on the payment date.'
        )

    return assignment


def get_awardee_assessment_ledger_balance(assessment, awardee, payment_date):
    """Calculate one awardee's net liability for one assessment on a date."""
    entries = AccountLedgerEntry.objects.filter(
        assessment=assessment,
        awardee=awardee,
        effective_date__lte=payment_date,
    ).only('entry_type', 'amount')

    return sum(
        (
            entry.amount if entry.entry_type == 'DEBIT' else -entry.amount
            for entry in entries
        ),
        Decimal('0.00'),
    )


def validate_cash_payment(
    payer,
    assessment,
    amount,
    paid_by_occupant=None,
    paid_by_type=None,
    payment_date=None,
):
    """Validate a full cash payment against the responsible awardee account.

    Inherited assessments remain linked to their original assessment and
    original ledger charge. A succession transfer moves only the outstanding
    balance to the successor's ledger account, allowing that heir to settle
    old billings and continue paying future assessments.
    """
    payment_date = payment_date or timezone.localdate()
    paid_by_type = paid_by_type or (
        'REPRESENTATIVE' if paid_by_occupant else 'AWARDEE'
    )

    if amount is None or amount <= Decimal('0.00'):
        raise ValidationError('The payment amount must be greater than zero.')

    if payer.status != 'ACTIVE':
        raise ValidationError('The account holder must have an active member record.')

    if assessment.status != 'VERIFIED':
        raise ValidationError('Only verified assessments can receive payments.')

    if assessment.property.title_status != 'TITLED':
        raise ValidationError('Only titled properties are eligible for payment.')

    assignment = get_current_awardee_assignment(
        payer,
        assessment.property,
        payment_date,
    )

    if paid_by_type not in dict(Payment.PAID_BY_TYPE_CHOICES):
        raise ValidationError(
            'Choose whether the awardee or a representative made the payment.'
        )

    if paid_by_type == 'AWARDEE':
        if paid_by_occupant:
            raise ValidationError(
                'Do not select a representative when the awardee is paying personally.'
            )
    else:
        if not paid_by_occupant:
            raise ValidationError(
                'Select the registered representative who made the payment.'
            )

        if paid_by_occupant.assignment_id != assignment.pk:
            raise ValidationError(
                'The representative must be registered under the current awardee assignment.'
            )

        if (
            paid_by_occupant.start_date > payment_date
            or (
                paid_by_occupant.end_date is not None
                and paid_by_occupant.end_date < payment_date
            )
        ):
            raise ValidationError(
                'The selected representative was not active on the payment date.'
            )

        if not (paid_by_occupant.is_family_member or paid_by_occupant.can_pay_dues):
            raise ValidationError(
                'The selected person must be a current household member or an occupant approved to pay HOA dues.'
            )

    code = normalize_category_code(assessment.category.code)
    if code not in ALLOWED_CATEGORIES:
        raise ValidationError(
            'Only Registration Fee and Monthly Dues can be paid.'
        )

    balance = get_assessment_balance(assessment)
    if balance <= Decimal('0.00'):
        raise ValidationError('This assessment has already been fully paid.')

    if amount != balance:
        raise ValidationError(
            f'Full payment is required. Outstanding amount: PHP {balance:,.2f}.'
        )

    original_charge = AccountLedgerEntry.objects.filter(
        source_key=f'ASSESSMENT:{assessment.pk}:CHARGE'
    ).first()

    if not original_charge:
        raise ValidationError(
            'The original assessment charge is missing from the ledger. '
            'Payment cannot proceed until the ledger is reconciled.'
        )

    if (
        original_charge.assessment_id != assessment.pk
        or original_charge.property_id != assessment.property_id
        or original_charge.category_id != assessment.category_id
        or original_charge.entry_type != 'DEBIT'
        or original_charge.source_type != 'ASSESSMENT'
        or original_charge.amount != assessment.amount
    ):
        raise ValidationError(
            'The original assessment ledger entry is inconsistent. '
            'Payment requires manual review.'
        )

    if original_charge.effective_date > payment_date:
        raise ValidationError(
            'The payment date cannot be earlier than the original assessment charge.'
        )

    # If a previous awardee was originally charged, succession must have
    # transferred the outstanding liability to this current awardee.
    if original_charge.awardee_id != payer.pk:
        inherited_charge = AccountLedgerEntry.objects.filter(
            assessment=assessment,
            awardee=payer,
            property=assessment.property,
            category=assessment.category,
            source_type='SUCCESSION_TRANSFER',
            entry_type='DEBIT',
            effective_date__lte=payment_date,
        ).exists()

        if not inherited_charge:
            raise ValidationError(
                'This older assessment has not been transferred to the '
                'current heir account. Reconcile the succession balance first.'
            )

    # The successor's assessment ledger balance must equal the unpaid
    # balance calculated from confirmed payment allocations.
    account_balance = get_awardee_assessment_ledger_balance(
        assessment,
        payer,
        payment_date,
    )

    if account_balance != balance:
        raise ValidationError(
            'The current awardee ledger balance does not match the '
            'assessment balance. Reconcile the account before accepting payment.'
        )

    # Registration fees must be paid before monthly dues.
    if code == 'monthly-dues':
        registration_assessments = Assessment.objects.filter(
            property=assessment.property,
            status='VERIFIED',
        ).select_related('category')

        for registration in registration_assessments:
            if normalize_category_code(registration.category.code) == 'registration-fee':
                if get_assessment_balance(registration) > Decimal('0.00'):
                    raise ValidationError(
                        'The Registration Fee must be fully paid before Monthly Dues can be paid.'
                    )

    return assignment
