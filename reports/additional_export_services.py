from collections import defaultdict
from decimal import Decimal

from django.db import models
from django.db.models import Sum, Prefetch, Q, Count
from django.utils import timezone

from properties.models import Property, MembershipAssignment
from assessments.models import Assessment
from payments.models import AccountLedgerEntry, Payment, PaymentAllocation
from payments.services import get_assessment_balance
from receipts.models import Receipt

from .financial_ledger_services import get_financial_ledger_report

ZERO = Decimal('0.00')


def member_name(member):
    if member is None:
        return 'Unassigned'
    parts = [
        member.first_name,
        member.middle_name,
        member.last_name,
        member.suffix,
    ]
    return ' '.join(
        part.strip()
        for part in parts
        if part and part.strip()
    )


def get_confirmed_payment_totals():
    allocations = (
        PaymentAllocation.objects
        .filter(payment__status='CONFIRMED')
        .values('assessment_id')
        .annotate(total=Sum('amount'))
    )
    return {
        item['assessment_id']: item['total']
        for item in allocations
    }


def assessment_queryset():
    """Load the current accountable awardee along with each assessment."""
    today = timezone.localdate()
    active_assignments = MembershipAssignment.objects.filter(
        relationship='AWARDEE',
        start_date__lte=today,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    ).select_related('member')

    return (
        Assessment.objects
        .select_related('property', 'category', 'created_by', 'verified_by')
        .prefetch_related(
            Prefetch(
                'property__member_assignments',
                queryset=active_assignments,
                to_attr='active_awardee_assignments',
            ),
            'ledger_entries',
            Prefetch(
                'payment_allocations',
                queryset=PaymentAllocation.objects.filter(payment__status='CONFIRMED').select_related('payment'),
            ),
        )
    )


# ==========================================
# PROPERTY REGISTER
# ==========================================

def get_property_register_report():
    today = timezone.localdate()
    properties = Property.objects.all().order_by('block_number', 'lot_number')
    assignments = (
        MembershipAssignment.objects
        .filter(start_date__lte=today)
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        .select_related('member', 'property')
    )

    assignments_by_property = defaultdict(list)
    for assignment in assignments:
        assignments_by_property[assignment.property_id].append(assignment)

    columns = [
        {'key': 'block', 'label': 'Block', 'width': 12},
        {'key': 'lot', 'label': 'Lot', 'width': 12},
        {'key': 'occupancy', 'label': 'Occupancy', 'width': 16},
        {'key': 'awardee_owner', 'label': 'Awardee / Owner', 'width': 28},
        {'key': 'contact', 'label': 'Contact Number', 'width': 18},
        {'key': 'relationship', 'label': 'Relationship', 'width': 18},
        {'key': 'primary', 'label': 'Primary Contact', 'width': 16},
    ]

    rows = []
    for property_obj in properties:
        current_assignments = assignments_by_property.get(property_obj.pk, [])

        awardee_assignment = next(
            (
                item for item in current_assignments
                if item.relationship == 'AWARDEE'
            ),
            None,
        )
        awardee_name = (
            member_name(awardee_assignment.member)
            if awardee_assignment else 'Not recorded'
        )

        if not current_assignments:
            rows.append({
                'cells': [
                    property_obj.block_number,
                    property_obj.lot_number,
                    property_obj.occupancy_status,
                    awardee_name,
                    '', '', '',
                ]
            })
            continue

        for assignment in current_assignments:
            # The Awardee is the owner. Do not print a second legal-owner column.
            rows.append({
                'cells': [
                    property_obj.block_number,
                    property_obj.lot_number,
                    property_obj.occupancy_status,
                    awardee_name,
                    assignment.member.contact_number,
                    assignment.get_relationship_display(),
                    'Yes' if assignment.is_primary_contact else 'No',
                ]
            })

    return {
        'report_type': 'property-register',
        'title': 'HOA Property Register',
        'date_filter': False,
        'columns': columns,
        'rows': rows,
        'summary': [
            {'label': 'Total properties', 'value': properties.count()},
            {'label': 'Active assignments', 'value': assignments.count()},
        ],
    }


# ==========================================
# ASSESSMENT REGISTER
# ==========================================

def get_assessment_register_report(start_date=None, end_date=None):
    assessments = assessment_queryset().order_by('-due_date')

    if start_date:
        assessments = assessments.filter(due_date__gte=start_date)
    if end_date:
        assessments = assessments.filter(due_date__lte=end_date)

    paid_totals = get_confirmed_payment_totals()

    columns = [
        {'key': 'id', 'label': 'Assessment ID', 'width': 12},
        {'key': 'member', 'label': 'Member / Awardee', 'width': 28},
        {'key': 'block', 'label': 'Block', 'width': 12},
        {'key': 'lot', 'label': 'Lot', 'width': 12},
        {'key': 'category', 'label': 'Category', 'width': 22},
        {'key': 'description', 'label': 'Description', 'width': 30},
        {'key': 'period', 'label': 'Assessment Period', 'width': 25},
        {'key': 'due', 'label': 'Due Date', 'width': 16},
        {'key': 'amount', 'label': 'Amount (PHP)', 'width': 17},
        {'key': 'paid', 'label': 'Total Paid (PHP)', 'width': 17},
        {'key': 'balance', 'label': 'Balance (PHP)', 'width': 17},
        {'key': 'status', 'label': 'Status', 'width': 15},
    ]

    rows = []
    total_amount = ZERO
    total_paid = ZERO
    total_balance = ZERO

    for assessment in assessments:
        paid = paid_totals.get(assessment.pk, ZERO)
        balance = (
            get_assessment_balance(assessment)
            if assessment.status == 'VERIFIED'
            else None
        )

        total_amount += assessment.amount
        total_paid += paid
        if balance is not None:
            total_balance += balance

        period = ''
        if assessment.period_start:
            period = str(assessment.period_start)
        if assessment.period_end:
            period += f' to {assessment.period_end}'

        member = assessment.responsible_member
        rows.append({
            'cells': [
                assessment.pk,
                member_name(member),
                assessment.property.block_number,
                assessment.property.lot_number,
                assessment.category.name,
                assessment.description,
                period,
                assessment.due_date,
                assessment.amount,
                paid,
                balance if balance is not None else 'Not collectible',
                assessment.get_status_display(),
            ]
        })

    return {
        'report_type': 'assessment-register',
        'title': 'HOA Assessment Register',
        'date_filter': True,
        'date_filter_label': 'Assessment due date',
        'columns': columns,
        'rows': rows,
        'summary': [
            {'label': 'Assessments', 'value': assessments.count()},
            {'label': 'Assessment amounts (PHP)', 'value': total_amount},
            {'label': 'Confirmed payments (PHP)', 'value': total_paid},
            {'label': 'Verified outstanding balances (PHP)', 'value': total_balance},
        ],
    }


# ==========================================
# OUTSTANDING BALANCES
# ==========================================

def get_outstanding_balance_report(start_date=None, end_date=None):
    assessments = assessment_queryset().filter(
        status='VERIFIED'
    ).order_by('due_date')

    if start_date:
        assessments = assessments.filter(due_date__gte=start_date)
    if end_date:
        assessments = assessments.filter(due_date__lte=end_date)

    paid_totals = get_confirmed_payment_totals()
    columns = [
        {'key': 'assessment', 'label': 'Assessment ID', 'width': 14},
        {'key': 'member', 'label': 'Member / Awardee', 'width': 28},
        {'key': 'block', 'label': 'Block', 'width': 12},
        {'key': 'lot', 'label': 'Lot', 'width': 12},
        {'key': 'category', 'label': 'Category', 'width': 24},
        {'key': 'description', 'label': 'Description', 'width': 32},
        {'key': 'due', 'label': 'Due Date', 'width': 16},
        {'key': 'amount', 'label': 'Assessment (PHP)', 'width': 18},
        {'key': 'paid', 'label': 'Paid (PHP)', 'width': 18},
        {'key': 'balance', 'label': 'Outstanding (PHP)', 'width': 20},
    ]

    rows = []
    total_outstanding = ZERO

    for assessment in assessments:
        paid = paid_totals.get(assessment.pk, ZERO)
        balance = get_assessment_balance(assessment)
        if balance <= ZERO:
            continue

        total_outstanding += balance
        rows.append({
            'cells': [
                assessment.pk,
                member_name(assessment.responsible_member),
                assessment.property.block_number,
                assessment.property.lot_number,
                assessment.category.name,
                assessment.description,
                assessment.due_date,
                assessment.amount,
                paid,
                balance,
            ]
        })

    orphan_receipts = Receipt.objects.filter(
        status='ISSUED',
        payment__status='CONFIRMED',
        payment__allocations__isnull=True,
    )
    if start_date:
        orphan_receipts = orphan_receipts.filter(payment__payment_date__gte=start_date)
    if end_date:
        orphan_receipts = orphan_receipts.filter(payment__payment_date__lte=end_date)
    unallocated_receipts = orphan_receipts.count()

    confirmed_allocation_queryset = PaymentAllocation.objects.filter(
        payment__status='CONFIRMED',
        assessment__status='VERIFIED',
    ).select_related('payment', 'assessment')
    if start_date:
        confirmed_allocation_queryset = confirmed_allocation_queryset.filter(
            assessment__due_date__gte=start_date
        )
    if end_date:
        confirmed_allocation_queryset = confirmed_allocation_queryset.filter(
            assessment__due_date__lte=end_date
        )
    confirmed_allocations = list(confirmed_allocation_queryset)

    expected_payment_keys = {
        f'PAYMENT:{allocation.payment_id}:ALLOCATION:{allocation.pk}'
        for allocation in confirmed_allocations
    }
    existing_payment_keys = set(
        AccountLedgerEntry.objects.filter(
            source_key__in=expected_payment_keys
        ).values_list('source_key', flat=True)
    ) if expected_payment_keys else set()
    missing_payment_postings = len(expected_payment_keys - existing_payment_keys)

    allocation_integrity = (
        Payment.objects.filter(status='CONFIRMED')
        .annotate(
            allocation_count=Count('allocations'),
            allocated_total=Sum('allocations__amount'),
        )
        .filter(Q(allocation_count__gt=1) | Q(allocation_count=0) | ~Q(allocated_total=models.F('amount')))
    )
    if start_date:
        allocation_integrity = allocation_integrity.filter(payment_date__gte=start_date)
    if end_date:
        allocation_integrity = allocation_integrity.filter(payment_date__lte=end_date)
    allocation_integrity_count = allocation_integrity.count()

    assessment_allocations = (
        PaymentAllocation.objects.filter(
            payment__status='CONFIRMED',
            assessment__status='VERIFIED',
        )
        .values('assessment_id')
        .annotate(
            allocation_count=Count('pk'),
            allocated_total=Sum('amount'),
        )
    )
    if start_date:
        assessment_allocations = assessment_allocations.filter(
            assessment__due_date__gte=start_date
        )
    if end_date:
        assessment_allocations = assessment_allocations.filter(
            assessment__due_date__lte=end_date
        )
    assessment_ids = [item['assessment_id'] for item in assessment_allocations]
    assessment_amounts = dict(
        Assessment.objects.filter(pk__in=assessment_ids).values_list('pk', 'amount')
    ) if assessment_ids else {}
    assessment_allocation_mismatches = sum(
        1 for item in assessment_allocations
        if item['allocation_count'] > 1
        or item['allocated_total'] > assessment_amounts.get(item['assessment_id'], ZERO)
    )

    data_quality_notes = []
    if unallocated_receipts:
        data_quality_notes.append(
            f'{unallocated_receipts} confirmed issued receipt(s) are linked to payments '
            'without an assessment allocation. These receipts do not automatically settle '
            'an assessment; reconcile their payment-to-assessment link.'
        )
    if missing_payment_postings:
        data_quality_notes.append(
            f'{missing_payment_postings} confirmed assessment allocation(s) have no matching '
            'payment ledger posting. The linked payment still reduces the assessment balance, '
            'but the ledger posting must be reconciled.'
        )
    if allocation_integrity_count:
        data_quality_notes.append(
            f'{allocation_integrity_count} confirmed payment record(s) have zero, multiple, '
            'or amount-mismatched allocations. Review these records before financial sign-off.'
        )
    if assessment_allocation_mismatches:
        data_quality_notes.append(
            f'{assessment_allocation_mismatches} assessment(s) have multiple confirmed allocations '
            'or allocations exceeding the assessed amount. Review these balances before sign-off.'
        )

    return {
        'report_type': 'outstanding-balances',
        'title': 'HOA Outstanding Balances',
        'date_filter': True,
        'date_filter_label': 'Assessment due date',
        'columns': columns,
        'rows': rows,
        'summary': [
            {'label': 'Outstanding assessments', 'value': len(rows)},
            {'label': 'Total outstanding (PHP)', 'value': total_outstanding},
            {
                'label': 'Confirmed issued receipts missing an assessment allocation',
                'value': unallocated_receipts,
            },
            {
                'label': 'Confirmed allocations missing payment ledger postings',
                'value': missing_payment_postings,
            },
            {
                'label': 'Confirmed payments with allocation inconsistencies',
                'value': allocation_integrity_count,
            },
            {
                'label': 'Assessments with multiple or excessive allocations',
                'value': assessment_allocation_mismatches,
            },
        ] + [
            {'label': f'Data quality note {index}', 'value': note}
            for index, note in enumerate(data_quality_notes, start=1)
        ],
        'data_quality_notes': data_quality_notes,
    }


# ==========================================
# COLLECTION REGISTER
# ==========================================

def get_collection_register_report(start_date=None, end_date=None):
    payments = Payment.objects.select_related(
        'payer', 'property', 'received_by'
    ).order_by('-payment_date', '-pk')

    if start_date:
        payments = payments.filter(payment_date__gte=start_date)
    if end_date:
        payments = payments.filter(payment_date__lte=end_date)

    receipt_numbers = dict(
        Receipt.objects.values_list('payment_id', 'receipt_number')
    )

    columns = [
        {'key': 'id', 'label': 'Payment ID', 'width': 12},
        {'key': 'date', 'label': 'Payment Date', 'width': 17},
        {'key': 'receipt', 'label': 'Receipt Number', 'width': 24},
        {'key': 'payer', 'label': 'Account Holder / Awardee', 'width': 26},
        {'key': 'paid_by_type', 'label': 'Payment Made By', 'width': 19},
        {'key': 'paid_by_name', 'label': 'Actual Payer / Representative', 'width': 28},
        {'key': 'block', 'label': 'Block', 'width': 12},
        {'key': 'lot', 'label': 'Lot', 'width': 12},
        {'key': 'method', 'label': 'Method', 'width': 15},
        {'key': 'reference', 'label': 'Reference', 'width': 22},
        {'key': 'amount', 'label': 'Amount (PHP)', 'width': 17},
        {'key': 'status', 'label': 'Status', 'width': 15},
        {'key': 'received_by', 'label': 'Received By', 'width': 22},
    ]

    rows = []
    confirmed_total = ZERO
    voided_total = ZERO

    for payment in payments:
        amount = payment.amount
        if payment.status == 'CONFIRMED':
            confirmed_total += amount
        elif payment.status == 'VOID':
            voided_total += amount

        received_by = ''
        if payment.received_by:
            received_by = (
                payment.received_by.get_full_name()
                or payment.received_by.username
            )

        rows.append({
            'cells': [
                payment.pk,
                payment.payment_date,
                receipt_numbers.get(payment.pk, ''),
                member_name(payment.payer),
                payment.get_paid_by_type_display(),
                payment.paid_by_name or member_name(payment.payer),
                payment.property.block_number,
                payment.property.lot_number,
                payment.payment_method,
                payment.reference_number or '',
                amount,
                payment.get_status_display(),
                received_by,
            ]
        })

    return {
        'report_type': 'collection-register',
        'title': 'HOA Collection Register',
        'date_filter': True,
        'date_filter_label': 'Payment date',
        'columns': columns,
        'rows': rows,
        'summary': [
            {'label': 'Payment records', 'value': len(rows)},
            {'label': 'Confirmed collections (PHP)', 'value': confirmed_total},
            {'label': 'Voided payments (PHP)', 'value': voided_total},
        ],
    }


def get_additional_report(report_type, start_date=None, end_date=None):
    report_functions = {
        'property-register': get_property_register_report,
        'assessment-register': get_assessment_register_report,
        'outstanding-balances': get_outstanding_balance_report,
        'collection-register': get_collection_register_report,
        'financial-ledger': get_financial_ledger_report,
    }

    report_function = report_functions.get(report_type)
    if report_function is None:
        raise ValueError('Unknown report type.')

    if report_type == 'property-register':
        return report_function()
    return report_function(start_date, end_date)
