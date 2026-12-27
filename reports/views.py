from calendar import monthrange
from datetime import date
from decimal import Decimal
from functools import wraps

from django.http import JsonResponse
from django.utils import timezone
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.db.models import Q, Prefetch

from assessments.models import Assessment
from properties.models import MembershipAssignment
from payments.models import PaymentAllocation
from payments.services import get_assessment_balance, get_assessment_total_paid
from receipts.models import Receipt

from .services import generate_report
from accounts.permissions import has_hoa_permission


# API access restriction
def staff_api_required(view_func):

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):

        if not request.user.is_authenticated:

            return JsonResponse({
                'error': 'Authentication required.'
            }, status=401)

        if not has_hoa_permission(request.user, 'reports.view_reports'):
            return JsonResponse({
                'error': 'You are not authorized to access this report.'
            }, status=403)

        return view_func(request, *args, **kwargs)

    return wrapper


# Read and validate integer query parameters
def get_integer_parameter(request, name, default, minimum, maximum):

    raw_value = request.GET.get(name)

    if raw_value is None or raw_value == '':

        return default

    try:

        value = int(raw_value)

    except (TypeError, ValueError):

        raise ValueError(
            f'{name} must be a valid integer.'
        )

    if value < minimum or value > maximum:

        raise ValueError(
            f'{name} must be between {minimum} and {maximum}.'
        )

    return value


# Monthly Report API
@staff_api_required
def monthly_report_api(request):

    current_date = timezone.localdate()

    try:

        year = get_integer_parameter(
            request,
            'year',
            current_date.year,
            2000,
            2100
        )

        month = get_integer_parameter(
            request,
            'month',
            current_date.month,
            1,
            12
        )

    except ValueError as error:

        return JsonResponse({
            'error': str(error)
        }, status=400)

    start_date = date(year, month, 1)

    last_day = monthrange(year, month)[1]

    end_date = date(year, month, last_day)

    data = generate_report(
        start_date,
        end_date
    )

    data['report_type'] = 'MONTHLY'

    return JsonResponse(data)


# Quarterly Report API
@staff_api_required
def quarterly_report_api(request):

    current_date = timezone.localdate()

    current_quarter = (
        (current_date.month - 1) // 3
    ) + 1

    try:

        year = get_integer_parameter(
            request,
            'year',
            current_date.year,
            2000,
            2100
        )

        quarter = get_integer_parameter(
            request,
            'quarter',
            current_quarter,
            1,
            4
        )

    except ValueError as error:

        return JsonResponse({
            'error': str(error)
        }, status=400)

    start_month = (quarter - 1) * 3 + 1

    end_month = start_month + 2

    start_date = date(
        year,
        start_month,
        1
    )

    last_day = monthrange(
        year,
        end_month
    )[1]

    end_date = date(
        year,
        end_month,
        last_day
    )

    data = generate_report(
        start_date,
        end_date
    )

    data['report_type'] = 'QUARTERLY'

    data['period']['quarter'] = quarter

    return JsonResponse(data)


# Outstanding Assessment API
@staff_api_required
def outstanding_balances_api(request):
    """List verified assessments with a positive current ledger balance.

    Receipts do not settle assessments on their own. The related confirmed
    payment allocation identifies which assessment was paid; ledger entries
    are the primary balance source when available.
    """
    query = request.GET.get('q', '').strip()
    today = timezone.localdate()

    active_awardee_assignments = MembershipAssignment.objects.filter(
        relationship='AWARDEE',
        start_date__lte=today,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    ).select_related('member')

    assessments = Assessment.objects.filter(
        status='VERIFIED'
    ).select_related(
        'property', 'category'
    ).prefetch_related(
        'ledger_entries',
        Prefetch(
            'payment_allocations',
            queryset=PaymentAllocation.objects.filter(
                payment__status='CONFIRMED'
            ).select_related('payment'),
        ),
        Prefetch(
            'property__member_assignments',
            queryset=active_awardee_assignments,
            to_attr='active_awardee_assignments',
        ),
    )

    if query:
        current_awardee_name_match = (
            Q(
                property__member_assignments__relationship='AWARDEE',
                property__member_assignments__start_date__lte=today,
            )
            & (
                Q(property__member_assignments__end_date__isnull=True)
                | Q(property__member_assignments__end_date__gte=today)
            )
            & (
                Q(property__member_assignments__member__first_name__icontains=query)
                | Q(property__member_assignments__member__last_name__icontains=query)
            )
        )
        assessments = assessments.filter(
            Q(property__block_number__icontains=query)
            | Q(property__lot_number__icontains=query)
            | Q(category__name__icontains=query)
            | Q(description__icontains=query)
            | current_awardee_name_match
        ).distinct()

    matching = []
    for assessment in assessments.order_by('due_date', 'pk'):
        balance = get_assessment_balance(assessment)
        if balance <= Decimal('0.00'):
            continue

        member = assessment.responsible_member
        name_parts = []
        if member:
            name_parts = [
                member.first_name,
                member.middle_name,
                member.last_name,
                member.suffix,
            ]
        member_full_name = ' '.join(
            part.strip() for part in name_parts if part and part.strip()
        ) or 'Unassigned'

        matching.append({
            'assessment_id': assessment.pk,
            'member': {
                'id': member.pk if member else None,
                'name': member_full_name,
            },
            'property': {
                'block_number': assessment.property.block_number,
                'lot_number': assessment.property.lot_number,
            },
            'category': assessment.category.name,
            'description': assessment.description,
            'assessment_amount': assessment.amount,
            'currently_paid': get_assessment_total_paid(assessment),
            'current_balance': balance,
            'due_date': assessment.due_date,
        })

    paginator = Paginator(matching, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    unallocated_receipts = Receipt.objects.filter(
        status='ISSUED',
        payment__status='CONFIRMED',
        payment__allocations__isnull=True,
    ).count()

    return JsonResponse({
        'total_matching_assessments': paginator.count,
        'total_current_outstanding_balance': sum(
            (item['current_balance'] for item in matching),
            Decimal('0.00'),
        ),
        'unallocated_confirmed_receipts': unallocated_receipts,
        'current_page': page_obj.number,
        'total_pages': paginator.num_pages,
        'has_previous': page_obj.has_previous(),
        'has_next': page_obj.has_next(),
        'results': list(page_obj.object_list),
    })

