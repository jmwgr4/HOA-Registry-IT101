from decimal import Decimal

from django.db.models import Sum

from .models import AccountLedgerEntry, PaymentAllocation

ZERO = Decimal('0.00')


def get_assessment_total_paid(assessment):
    """Return confirmed payment allocations linked to this assessment.

    Receipts are deliberately not counted as payments. A receipt is a document
    for a Payment; the PaymentAllocation identifies which assessment it settles.
    """
    prefetched = getattr(assessment, '_prefetched_objects_cache', {}).get(
        'payment_allocations'
    )
    if prefetched is not None:
        return sum(
            (item.amount for item in prefetched if item.payment.status == 'CONFIRMED'),
            ZERO,
        )

    result = PaymentAllocation.objects.filter(
        assessment=assessment,
        payment__status='CONFIRMED',
    ).aggregate(total=Sum('amount'))

    return result['total'] or ZERO


def get_assessment_ledger_balance(assessment):
    """Return the assessment balance after ledger adjustments and confirmed allocations.

    PaymentAllocation is the explicit link between a confirmed payment and an
    assessment. PAYMENT ledger credits are therefore excluded from the ledger
    subtotal and confirmed allocations are subtracted exactly once. Other
    ledger entries (assessment charges, succession transfers, adjustments,
    refunds, and cancellation reversals) remain part of the balance.

    Returns None when the assessment has no ledger entries, allowing older
    records to use the assessment amount minus confirmed allocations.
    """
    prefetched = getattr(assessment, '_prefetched_objects_cache', {}).get(
        'ledger_entries'
    )
    entries = prefetched if prefetched is not None else AccountLedgerEntry.objects.filter(
        assessment=assessment
    ).only('entry_type', 'source_type', 'amount')

    entries = list(entries)
    if not entries:
        return None

    non_payment_balance = sum(
        (
            entry.amount if entry.entry_type == 'DEBIT' else -entry.amount
            for entry in entries
            if entry.source_type != 'PAYMENT'
        ),
        ZERO,
    )

    return max(non_payment_balance - get_assessment_total_paid(assessment), ZERO)


def get_assessment_balance(assessment):
    """Return the current unpaid amount for a verified assessment.

    Confirmed PaymentAllocation records identify which assessment was paid.
    Non-payment ledger entries account for charges, succession transfers,
    adjustments, refunds, and reversals. Payment ledger credits are not
    subtracted a second time. Older records without ledger entries use the
    same amount-minus-allocation calculation. A receipt alone never settles
    an assessment.
    """
    ledger_balance = get_assessment_ledger_balance(assessment)
    if ledger_balance is not None:
        return ledger_balance

    return max(assessment.amount - get_assessment_total_paid(assessment), ZERO)
