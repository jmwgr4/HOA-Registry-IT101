from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator

from .models import Member
from .forms import MemberForm

from properties.models import MembershipAssignment
from accounts.permissions import hoa_permission_required, has_hoa_permission
from django.db.models import Q, Prefetch, Exists, OuterRef
from django.utils import timezone


# View all members
@hoa_permission_required('members.view_member')
def member_list(request):

    if not request.user.is_staff:
        raise PermissionDenied

    query = request.GET.get('q', '').strip()

    lot_status = request.GET.get(
        'lot_status',
        'all'
    )

    member_status = request.GET.get(
        'member_status',
        'all'
    )

    # Validate filter values
    if lot_status not in ['all', 'has_lot', 'no_lot']:
        lot_status = 'all'

    if member_status not in ['all', 'ACTIVE', 'INACTIVE']:
        member_status = 'all'

    # Find active assignments for each member.
    # An assignment is active when end_date is NULL.
    today = timezone.localdate()
    active_assignment_query = MembershipAssignment.objects.filter(
        member_id=OuterRef('pk'),
        start_date__lte=today,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    )

    members = Member.objects.annotate(
        has_active_lot=Exists(active_assignment_query)
    )

    # Apply lot assignment filter
    if lot_status == 'has_lot':
        members = members.filter( has_active_lot=True)

    elif lot_status == 'no_lot':
        members = members.filter( has_active_lot=False)

    # Apply membership status filter
    if member_status != 'all':
        members = members.filter(  status=member_status)

    # Search members
    if query:

        members = members.filter(

            Q(first_name__icontains=query) |
            Q(middle_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(contact_number__icontains=query) |
            Q(email__icontains=query) |
            Q(address_purok__icontains=query) |
            Q(address_barangay__icontains=query) |
            Q(address_city__icontains=query) |
            Q(address_postal_code__icontains=query)

        )

    # Retrieve active assignments for display
    members = members.prefetch_related(

        Prefetch(
            'property_assignments',

            queryset=MembershipAssignment.objects.filter(
                start_date__lte=today,
            ).filter(
                Q(end_date__isnull=True) | Q(end_date__gte=today)
            ).select_related('property'),
            to_attr='active_property_assignments'
        )).order_by('last_name', 'first_name')

    # Pagination
    paginator = Paginator(members, 10)

    page_obj = paginator.get_page( request.GET.get('page'))

    context = {
        'members': page_obj,
        'page_obj': page_obj,

        'query': query,
        'lot_status': lot_status,
        'member_status': member_status,

        'total_members': Member.objects.count(),
        'matching_members': paginator.count,
    }

    return render( request,'members/member_list.html', context)


# Add a new member
@hoa_permission_required('members.add_member')
def member_create(request):

    if not request.user.is_staff:
        raise PermissionDenied

    if request.method == 'POST':

        form = MemberForm(request.POST)

        if form.is_valid():

            member = form.save()

            messages.success(
                request,
                f'{member.first_name} {member.last_name} added successfully.'
            )

            if has_hoa_permission(request.user, 'members.view_member'):
                return redirect('members:list')
            return redirect('dashboard')

    else:

        form = MemberForm()

    context = {
        'form': form,
        'page_title': 'Add New Member',
        'button_text': 'Save Member',
    }

    return render(request,'members/member_form.html',context)


# View individual member profile
@hoa_permission_required('members.view_member')
def member_detail(request, pk):

    if not request.user.is_staff:
        raise PermissionDenied

    member = get_object_or_404(Member,pk=pk)

    today = timezone.localdate()
    active_assignments = member.property_assignments.filter(
        start_date__lte=today,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    ).select_related('property')

    past_assignments = member.property_assignments.filter(
        end_date__lt=today
    ).select_related('property')
    future_assignments = member.property_assignments.filter(
        start_date__gt=today
    ).select_related('property')

    context = {
        'member': member,
        'active_assignments': active_assignments,
        'past_assignments': past_assignments,
        'future_assignments': future_assignments,
    }

    return render(request,'members/member_detail.html',context)


# Edit an existing member
@hoa_permission_required('members.change_member')
def member_update(request, pk):

    if not request.user.is_staff:
        raise PermissionDenied

    member = get_object_or_404(Member,pk=pk)

    if request.method == 'POST':

        form = MemberForm(request.POST,instance=member)

        if form.is_valid():

            member = form.save()

            messages.success(request,
                f'{member.first_name} {member.last_name} updated successfully.'
            )

            if has_hoa_permission(request.user, 'members.view_member'):
                return redirect('members:list')
            return redirect('dashboard')

    else:
        form = MemberForm(instance=member)

    context = {
        'form': form,
        'member': member,
        'page_title': 'Edit Member',
        'button_text': 'Update Member',
    }

    return render(request,'members/member_form.html',context)

@hoa_permission_required('members.deactivate_member')
@require_POST
def member_deactivate(request, pk):
    """Deactivate a member without deleting linked historical records."""
    member = get_object_or_404(Member, pk=pk)
    if member.status == 'INACTIVE':
        messages.info(request, 'This member is already inactive.')
    else:
        member.status = 'INACTIVE'
        member.save(update_fields=['status', 'updated_at'])
        messages.success(request, 'Member deactivated. Historical property and financial records were preserved.')
    if has_hoa_permission(request.user, 'members.view_member'):
        return redirect('members:detail', pk=member.pk)
    return redirect('dashboard')
