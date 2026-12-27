from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.permissions import require_hoa_permission
from assessments.models import Assessment
from receipts.services import issue_receipt

from .ledger_services import post_payment_collection
from .models import Payment, PaymentAllocation
from .policies import validate_cash_payment


def _full_name(person):
    return ' '.join(
        part.strip()
        for part in (
            person.first_name,
            person.middle_name,
            person.last_name,
            getattr(person, 'suffix', ''),
        )
        if part and part.strip()
    )


@transaction.atomic
def record_cash_payment(
    *,
    payer,
    assessment,
    amount,
    payment_date,
    received_by,
    paid_by_type=None,
    paid_by_occupant=None,
    reference_number='',
    notes='',
):
    require_hoa_permission(received_by, 'payments.record_payment')
    require_hoa_permission(received_by, 'receipts.generate_receipt')

    # Lock the assessment so two cashiers cannot settle it concurrently.
    assessment = Assessment.objects.select_for_update().select_related(
        'property', 'category'
    ).get(pk=assessment.pk)

    paid_by_type = paid_by_type or (
        'REPRESENTATIVE' if paid_by_occupant else 'AWARDEE'
    )

    validate_cash_payment(
        payer=payer,
        assessment=assessment,
        amount=amount,
        paid_by_occupant=paid_by_occupant,
        paid_by_type=paid_by_type,
        payment_date=payment_date,
    )

    if paid_by_type == 'REPRESENTATIVE':
        if paid_by_occupant is None:
            raise ValidationError('Select the representative who made the payment.')

        paid_by_name = _full_name(paid_by_occupant)
        paid_by_relationship = (
            paid_by_occupant.relationship_to_awardee
            or paid_by_occupant.classification
            or ('Household Member' if paid_by_occupant.is_family_member else 'Other Occupant')
        )
    else:
        paid_by_occupant = None
        paid_by_name = _full_name(payer)
        paid_by_relationship = 'Awardee'

    payment = Payment.objects.create(
        property=assessment.property,
        payer=payer,
        received_by=received_by,
        paid_by_type=paid_by_type,
        paid_by_occupant=paid_by_occupant,
        paid_by_name=paid_by_name,
        paid_by_relationship=paid_by_relationship,
        amount=amount,
        payment_date=payment_date,
        payment_method='CASH',
        reference_number=reference_number,
        notes=notes,
        status='CONFIRMED',
    )

    PaymentAllocation.objects.create(
        payment=payment,
        assessment=assessment,
        amount=amount,
    )

    # Receipt and ledger changes are in the same transaction; a failure
    # rolls back the payment, allocation, receipt, and ledger posting.
    issue_receipt(payment, issued_by=received_by)
    post_payment_collection(payment, received_by)

    return payment
