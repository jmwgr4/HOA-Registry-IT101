from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.db.models import Q
from properties.models import MembershipAssignment

from .models import AccountLedgerEntry, PaymentAllocation


def create_ledger_entry(
    *,
    awardee,
    property_obj,
    entry_type,
    source_type,
    amount,
    effective_date,
    source_key,
    recorded_by,
    description,
    category=None,
    assessment=None,
    payment=None,
    adjustment=None,
    reference='',
):
    """Create a ledger entry once, rejecting conflicting source-key reuse."""
    defaults = {
        'awardee': awardee,
        'property': property_obj,
        'category': category,
        'assessment': assessment,
        'payment': payment,
        'adjustment': adjustment,
        'entry_type': entry_type,
        'source_type': source_type,
        'amount': amount,
        'effective_date': effective_date,
        'recorded_by': recorded_by,
        'description': description,
        'reference': reference,
    }

    entry, created = AccountLedgerEntry.objects.get_or_create(
        source_key=source_key,
        defaults=defaults,
    )

    if not created:
        expected = {
            'awardee_id': awardee.pk,
            'property_id': property_obj.pk,
            'category_id': category.pk if category else None,
            'assessment_id': assessment.pk if assessment else None,
            'payment_id': payment.pk if payment else None,
            'adjustment_id': adjustment.pk if adjustment else None,
            'entry_type': entry_type,
            'source_type': source_type,
            'amount': amount,
            'effective_date': effective_date,
            'description': description,
            'reference': reference,
        }
        for field, value in expected.items():
            if getattr(entry, field) != value:
                raise ValidationError(
                    f'Ledger source key {source_key} already exists with '
                    f'a conflicting {field}. Manual reconciliation is required.'
                )

    return entry


def get_current_awardee(property_obj):

    assignments = MembershipAssignment.objects.filter(
        property=property_obj,
        relationship='AWARDEE',
        end_date__isnull=True
    )

    if assignments.count() != 1:
        raise ValidationError('A property must have exactly one current recognized awardee.')

    return assignments.first().member


@transaction.atomic
def post_assessment_charge(assessment, recorded_by):

    # 1. Determine the effective date FIRST.
    if assessment.verified_at:
        effective_date = timezone.localtime(assessment.verified_at).date()
    else:
        effective_date = timezone.localdate()

    # 2. Find the awardee active on that date.
    awardee = get_awardee_for_date(assessment.property, effective_date,)

    # Keep the remaining existing ledger-posting logic below.

    if assessment.status != 'VERIFIED':
        raise ValidationError('Only verified assessments can be posted to the ledger.')

    if assessment.property.title_status != 'TITLED':
        raise ValidationError('Untitled properties cannot receive assessment charges.')
    

    return create_ledger_entry(
        awardee=awardee,
        property_obj=assessment.property,
        category=assessment.category,
        assessment=assessment,
        entry_type='DEBIT',
        source_type='ASSESSMENT',
        amount=assessment.amount,
        effective_date=effective_date,
        source_key=f'ASSESSMENT:{assessment.pk}:CHARGE',
        recorded_by=recorded_by,
        description=assessment.description,
        reference=f'ASSESSMENT-{assessment.pk}'
    )


def preview_succession_assessment_balances(succession, simulated_balances=None):
    """Return unpaid verified assessments that should follow the heir.

    ``simulated_balances`` is used only by the read-only historical backfill
    command so multiple successions can be previewed in chronological order
    without creating database entries. Keys are (assessment_id, member_id).
    """
    from assessments.models import Assessment

    previous_member = succession.previous_assignment.member
    successor_member = succession.successor_assignment.member
    effective_date = succession.effective_date
    simulated_balances = simulated_balances if simulated_balances is not None else {}

    assessments = Assessment.objects.filter(
        property_id=succession.property_id,
        status='VERIFIED',
    ).select_related('category', 'property').order_by('pk')

    transfers = []

    for assessment in assessments:
        base_key = f'SUCCESSION:{succession.pk}:ASSESSMENT:{assessment.pk}'
        outgoing = AccountLedgerEntry.objects.filter(
            source_key=f'{base_key}:OUT'
        ).first()
        incoming = AccountLedgerEntry.objects.filter(
            source_key=f'{base_key}:IN'
        ).first()

        # A previously processed transfer is reported explicitly and checked
        # before calculating the now-zero predecessor balance.
        if outgoing or incoming:
            if not outgoing or not incoming:
                raise ValidationError(
                    f'Succession transfer for assessment {assessment.pk} is incomplete. '
                    'Manual ledger reconciliation is required.'
                )

            expected_entries = (
                (outgoing, previous_member.pk, 'CREDIT'),
                (incoming, successor_member.pk, 'DEBIT'),
            )
            for entry, expected_awardee_id, expected_type in expected_entries:
                if (
                    entry.awardee_id != expected_awardee_id
                    or entry.entry_type != expected_type
                    or entry.source_type != 'SUCCESSION_TRANSFER'
                    or entry.assessment_id != assessment.pk
                    or entry.property_id != succession.property_id
                    or entry.category_id != assessment.category_id
                    or entry.effective_date != effective_date
                    or entry.amount != outgoing.amount
                ):
                    raise ValidationError(
                        f'Existing succession transfer for assessment {assessment.pk} '
                        'does not match the expected transfer.'
                    )

            transfers.append({
                'assessment': assessment,
                'amount': outgoing.amount,
                'previous_awardee': previous_member,
                'successor': successor_member,
                'already_transferred': True,
            })
            continue

        original_charge = AccountLedgerEntry.objects.filter(
            source_key=f'ASSESSMENT:{assessment.pk}:CHARGE'
        ).first()

        # A verified old assessment without its source charge cannot be
        # safely inferred. Stop succession rather than silently omitting it.
        if original_charge is None:
            if assessment.verified_at:
                verified_date = timezone.localtime(assessment.verified_at).date()
                if verified_date < effective_date:
                    raise ValidationError(
                        f'Assessment {assessment.pk} was verified before succession '
                        'but has no original ledger charge. Reconcile it first.'
                    )
            continue

        # Charges posted on/after the succession date belong to the successor
        # according to the awardee effective on the charge date.
        if original_charge.effective_date >= effective_date:
            continue

        if original_charge.awardee_id != previous_member.pk:
            prior_inherited_debit = AccountLedgerEntry.objects.filter(
                assessment=assessment,
                awardee=previous_member,
                source_type='SUCCESSION_TRANSFER',
                entry_type='DEBIT',
                effective_date__lt=effective_date,
            ).exists() or simulated_balances.get(
                (assessment.pk, previous_member.pk), Decimal('0.00')
            ) > Decimal('0.00')
            if not prior_inherited_debit:
                total_assessment_balance = sum(
                    (
                        entry.amount if entry.entry_type == 'DEBIT' else -entry.amount
                        for entry in AccountLedgerEntry.objects.filter(
                            assessment=assessment,
                            effective_date__lt=effective_date,
                        ).only('entry_type', 'amount')
                    ),
                    Decimal('0.00'),
                )
                if total_assessment_balance <= Decimal('0.00'):
                    # The original awardee already settled this billing; it
                    # must not be transferred through later successions.
                    continue
                raise ValidationError(
                    f'Assessment {assessment.pk} has an outstanding balance, '
                    'but no prior succession transfer assigns it to the '
                    'outgoing awardee. Manual review is required.'
                )

        old_account_entries = AccountLedgerEntry.objects.filter(
            assessment=assessment,
            awardee=previous_member,
            effective_date__lt=effective_date,
        ).only('entry_type', 'amount')

        outstanding = sum(
            (
                entry.amount if entry.entry_type == 'DEBIT' else -entry.amount
                for entry in old_account_entries
            ),
            Decimal('0.00'),
        ) + simulated_balances.get(
            (assessment.pk, previous_member.pk), Decimal('0.00')
        )

        if outstanding > Decimal('0.00'):
            transfers.append({
                'assessment': assessment,
                'amount': outstanding,
                'previous_awardee': previous_member,
                'successor': successor_member,
            })

    return transfers


@transaction.atomic
def transfer_succession_assessment_balances(
    succession, recorded_by, apply=True, simulated_balances=None
):
    """Transfer only positive unpaid verified assessment balances to the heir.

    The original assessment and its original debit remain unchanged. A paired
    credit/debit moves the outstanding liability between member accounts while
    preserving the HOA-wide ledger total.
    """
    transfers = preview_succession_assessment_balances(
        succession, simulated_balances=simulated_balances
    )
    results = []

    for item in transfers:
        assessment = item['assessment']
        amount = item['amount']
        previous_awardee = item['previous_awardee']
        successor = item['successor']

        if item.get('already_transferred'):
            results.append({
                'assessment_id': assessment.pk,
                'amount': amount,
                'status': 'already transferred',
            })
            continue

        base_key = f'SUCCESSION:{succession.pk}:ASSESSMENT:{assessment.pk}'
        outgoing_key = f'{base_key}:OUT'
        incoming_key = f'{base_key}:IN'

        outgoing = AccountLedgerEntry.objects.filter(source_key=outgoing_key).first()
        incoming = AccountLedgerEntry.objects.filter(source_key=incoming_key).first()

        if outgoing or incoming:
            if not outgoing or not incoming:
                raise ValidationError(
                    f'Succession transfer for assessment {assessment.pk} is incomplete. '
                    'Manual ledger reconciliation is required.'
                )

            expected = (
                (outgoing, previous_awardee.pk, 'CREDIT', amount),
                (incoming, successor.pk, 'DEBIT', amount),
            )
            for entry, awardee_id, entry_type, expected_amount in expected:
                if (
                    entry.awardee_id != awardee_id
                    or entry.entry_type != entry_type
                    or entry.source_type != 'SUCCESSION_TRANSFER'
                    or entry.assessment_id != assessment.pk
                    or entry.property_id != succession.property_id
                    or entry.amount != expected_amount
                    or entry.effective_date != succession.effective_date
                ):
                    raise ValidationError(
                        f'Existing succession transfer for assessment {assessment.pk} '
                        'does not match the expected transfer.'
                    )

            results.append({
                'assessment_id': assessment.pk,
                'amount': amount,
                'status': 'already transferred',
            })
            continue

        if not apply:
            if simulated_balances is not None:
                previous_key = (assessment.pk, previous_awardee.pk)
                successor_key = (assessment.pk, successor.pk)
                simulated_balances[previous_key] = (
                    simulated_balances.get(previous_key, Decimal('0.00')) - amount
                )
                simulated_balances[successor_key] = (
                    simulated_balances.get(successor_key, Decimal('0.00')) + amount
                )
            results.append({
                'assessment_id': assessment.pk,
                'amount': amount,
                'status': 'would transfer',
            })
            continue

        description = (
            f'Outstanding assessment balance transferred through succession '
            f'#{succession.pk} from {previous_awardee} to {successor}.'
        )
        reference = f'SUCCESSION-{succession.pk}-ASSESSMENT-{assessment.pk}'

        create_ledger_entry(
            awardee=previous_awardee,
            property_obj=succession.property,
            category=assessment.category,
            assessment=assessment,
            entry_type='CREDIT',
            source_type='SUCCESSION_TRANSFER',
            amount=amount,
            effective_date=succession.effective_date,
            source_key=outgoing_key,
            recorded_by=recorded_by,
            description=description,
            reference=reference,
        )

        create_ledger_entry(
            awardee=successor,
            property_obj=succession.property,
            category=assessment.category,
            assessment=assessment,
            entry_type='DEBIT',
            source_type='SUCCESSION_TRANSFER',
            amount=amount,
            effective_date=succession.effective_date,
            source_key=incoming_key,
            recorded_by=recorded_by,
            description=description,
            reference=reference,
        )

        results.append({
            'assessment_id': assessment.pk,
            'amount': amount,
            'status': 'transferred',
        })

    return results


@transaction.atomic
def post_payment_collection(payment, recorded_by):
    """Credit the current awardee account after a confirmed full payment."""
    if payment.status != 'CONFIRMED':
        raise ValidationError('Only confirmed payments can be posted to the ledger.')

    allocations = list(
        PaymentAllocation.objects.filter(payment=payment).select_related(
            'assessment', 'assessment__category', 'assessment__property'
        )
    )

    if len(allocations) != 1:
        raise ValidationError('A payment must have exactly one assessment allocation.')

    allocation = allocations[0]
    assessment = allocation.assessment

    if assessment.status != 'VERIFIED':
        raise ValidationError('Only verified assessments can receive payments.')

    if payment.property_id != assessment.property_id:
        raise ValidationError('Payment and assessment must belong to the same property.')

    if allocation.amount != payment.amount:
        raise ValidationError('The payment allocation must equal the full payment amount.')

    original_charge = AccountLedgerEntry.objects.filter(
        source_key=f'ASSESSMENT:{assessment.pk}:CHARGE'
    ).first()

    if not original_charge:
        raise ValidationError('The original assessment charge is missing from the ledger.')

    if (
        original_charge.entry_type != 'DEBIT'
        or original_charge.source_type != 'ASSESSMENT'
        or original_charge.assessment_id != assessment.pk
        or original_charge.property_id != assessment.property_id
        or original_charge.category_id != assessment.category_id
        or original_charge.amount != assessment.amount
    ):
        raise ValidationError('The original assessment charge is inconsistent.')

    if original_charge.effective_date > payment.payment_date:
        raise ValidationError('Payment date cannot precede the original assessment charge.')

    # The ledger account is determined by the awardee responsible on the
    # payment date, not necessarily the original awardee on the assessment.
    current_awardee = get_awardee_for_date(
        payment.property,
        payment.payment_date,
    )

    if current_awardee.pk != payment.payer_id:
        raise ValidationError(
            'The payment account holder is not the awardee responsible on the payment date.'
        )

    if original_charge.awardee_id != current_awardee.pk:
        inherited_debit = AccountLedgerEntry.objects.filter(
            assessment=assessment,
            awardee=current_awardee,
            property=payment.property,
            category=assessment.category,
            source_type='SUCCESSION_TRANSFER',
            entry_type='DEBIT',
            effective_date__lte=payment.payment_date,
        ).exists()
        if not inherited_debit:
            raise ValidationError(
                'The outstanding assessment has not been transferred to the current heir account.'
            )

    source_key = f'PAYMENT:{payment.pk}:ALLOCATION:{allocation.pk}'
    existing = AccountLedgerEntry.objects.filter(source_key=source_key).first()
    if existing:
        # Idempotent retry: create_ledger_entry checks the full source payload.
        return [
            create_ledger_entry(
                awardee=current_awardee,
                property_obj=payment.property,
                category=assessment.category,
                assessment=assessment,
                payment=payment,
                entry_type='CREDIT',
                source_type='PAYMENT',
                amount=allocation.amount,
                effective_date=payment.payment_date,
                source_key=source_key,
                recorded_by=recorded_by,
                description='Cash collection',
                reference=payment.reference_number or '',
            )
        ]

    # The account being credited must carry the complete outstanding amount.
    account_entries = AccountLedgerEntry.objects.filter(
        assessment=assessment,
        awardee=current_awardee,
        effective_date__lte=payment.payment_date,
    ).only('entry_type', 'amount')

    account_balance = sum(
        (
            entry.amount if entry.entry_type == 'DEBIT' else -entry.amount
            for entry in account_entries
        ),
        Decimal('0.00'),
    )

    if account_balance != allocation.amount:
        raise ValidationError(
            'The current awardee ledger balance does not match the payment allocation. '
            'Reconcile the account before posting the collection.'
        )

    return [
        create_ledger_entry(
            awardee=current_awardee,
            property_obj=payment.property,
            category=assessment.category,
            assessment=assessment,
            payment=payment,
            entry_type='CREDIT',
            source_type='PAYMENT',
            amount=allocation.amount,
            effective_date=payment.payment_date,
            source_key=source_key,
            recorded_by=recorded_by,
            description='Cash collection',
            reference=payment.reference_number or '',
        )
    ]


@transaction.atomic
def post_assessment_cancellation(assessment, recorded_by, reason):

    # An assessment that has already been paid cannot simply be cancelled.
    confirmed_allocations = PaymentAllocation.objects.filter(
        assessment=assessment,
        payment__status='CONFIRMED'
    )

    if confirmed_allocations.exists():
        raise ValidationError(
            'A paid assessment requires an approved financial adjustment.'
        )

    original_entry = AccountLedgerEntry.objects.filter(
        source_key=f'ASSESSMENT:{assessment.pk}:CHARGE'
    ).first()

    if not original_entry:
        raise ValidationError(
            'The original assessment charge was not found in the ledger.'
        )

    return create_ledger_entry(
        awardee=original_entry.awardee,
        property_obj=assessment.property,
        category=assessment.category,
        assessment=assessment,
        entry_type='CREDIT',
        source_type='CANCELLATION',
        amount=original_entry.amount,
        effective_date=timezone.localdate(),
        source_key=f'ASSESSMENT:{assessment.pk}:CANCELLATION',
        recorded_by=recorded_by,
        description=reason,
        reference=f'ASSESSMENT-CANCEL-{assessment.pk}'
    )




@transaction.atomic
def post_financial_adjustment(adjustment, recorded_by):
    """Post one approved adjustment or completed government refund.

    Returns the existing ledger entry if this adjustment
    has already been posted.
    """

    # Always retrieve the latest adjustment from the database.
    # This also locks the record while the posting operation runs.
    adjustment = (
        adjustment.__class__.objects
        .select_for_update()
        .get(pk=adjustment.pk)
    )

    # Check whether this adjustment has already been posted.
    # This must happen BEFORE checking its status.
    existing_entry = AccountLedgerEntry.objects.filter(
        adjustment_id=adjustment.pk
    ).first()

    if existing_entry:
        return existing_entry

    # Only approved adjustments or completed refunds may be posted.
    if adjustment.status not in ['APPROVED', 'COMPLETED']:
        raise ValidationError('The adjustment has not been approved.')

    if adjustment.kind == 'REFUND':
        if adjustment.status != 'COMPLETED':
            raise ValidationError(
                'A refund can only be posted after actual completion.'
            )

        if not adjustment.payment_id:
            raise ValidationError(
                'The original payment must be identified.'
            )

        if not (adjustment.authority_reference or '').strip():
            raise ValidationError(
                'A City Government authorization reference is required.'
            )

        if not (adjustment.completion_reference or '').strip():
            raise ValidationError(
                'The actual refund completion reference is required.'
            )

        if adjustment.entry_type != 'DEBIT':
            raise ValidationError(
                'A refund must be posted as a debit.'
            )

        source_type = 'REFUND'
        reference = adjustment.completion_reference

    elif adjustment.kind == 'OPENING_BALANCE':
        source_type = 'OPENING_BALANCE'
        reference = (
            adjustment.authority_reference
            or f'OPENING-BALANCE-{adjustment.pk}'
        )

    else:
        source_type = 'ADJUSTMENT'
        reference = (
            adjustment.authority_reference
            or f'ADJUSTMENT-{adjustment.pk}'
        )

    return create_ledger_entry(
        awardee=adjustment.awardee,
        property_obj=adjustment.property,
        category=adjustment.category,
        assessment=adjustment.assessment,
        payment=adjustment.payment,
        adjustment=adjustment,
        entry_type=adjustment.entry_type,
        source_type=source_type,
        amount=adjustment.amount,
        effective_date=adjustment.effective_date,
        source_key=f'ADJUSTMENT:{adjustment.pk}',
        recorded_by=recorded_by,
        description=adjustment.reason,
        reference=reference,
    )



def get_awardee_for_date(property_obj, effective_date):

    assignments = MembershipAssignment.objects.filter(
        property=property_obj,
        relationship='AWARDEE',
        start_date__lte=effective_date
    ).filter(
        Q(end_date__isnull=True)
        | Q(end_date__gte=effective_date)
    )

    if assignments.count() != 1:
        raise ValidationError(
            'Could not identify exactly one awardee on the assessment date.'
        )

    return assignments.first().member