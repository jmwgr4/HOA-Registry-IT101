from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.core.exceptions import ValidationError

from .models import Property, MembershipAssignment, Occupant
from .forms import PropertyForm, MembershipAssignmentForm, OccupantForm
from accounts.permissions import hoa_permission_required, has_hoa_permission


# View all properties
@hoa_permission_required('properties.view_property')
def property_list(request):

    if not request.user.is_staff:
        raise PermissionDenied

    query = request.GET.get('q', '').strip()

    status = request.GET.get('status', '')

    title_status = request.GET.get('title_status', '')

    properties = Property.objects.all()

    # Property identification uses Block and Lot only.
    if query:
        properties = properties.filter(
            Q(block_number__icontains=query) |
            Q(lot_number__icontains=query)
        )

    # Filter occupancy status
    if status in dict(Property.OCCUPANCY_CHOICES):

        properties = properties.filter(
            occupancy_status=status
        )

    # Filter title status
    if title_status in dict(Property.TITLE_STATUS_CHOICES):

        properties = properties.filter(
            title_status=title_status
        )

    # Pagination
    paginator = Paginator(properties, 10)

    page_obj = paginator.get_page(
        request.GET.get('page')
    )

    context = {
        'properties': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'title_status': title_status,
        'occupancy_choices': Property.OCCUPANCY_CHOICES,
        'title_status_choices': Property.TITLE_STATUS_CHOICES,
        'total_properties': Property.objects.count(),
        'matching_properties': paginator.count,
    }

    return render(
        request,
        'properties/property_list.html',
        context
    )


# Add a property
@hoa_permission_required('properties.add_property')
def property_create(request):

    if not request.user.is_staff:
        raise PermissionDenied

    if request.method == 'POST':

        form = PropertyForm(request.POST)

        if form.is_valid():

            property_obj = form.save()

            messages.success(
                request,
                'Property registered successfully.'
            )

            if has_hoa_permission(request.user, 'properties.view_property'):
                return redirect('properties:detail', pk=property_obj.pk)
            return redirect('dashboard')

    else:

        form = PropertyForm()

    context = {
        'form': form,
        'page_title': 'Register Property',
        'button_text': 'Save Property',
    }

    return render(
        request,
        'properties/property_form.html',
        context
    )


# View an individual property
@hoa_permission_required('properties.view_property')
def property_detail(request, pk):

    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(
        Property,
        pk=pk
    )

    today = timezone.localdate()
    current_assignments = property_obj.member_assignments.filter(
        start_date__lte=today,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    ).select_related('member')

    past_assignments = property_obj.member_assignments.filter(
        end_date__lt=today
    ).select_related('member')
    future_assignments = property_obj.member_assignments.filter(
        start_date__gt=today
    ).select_related('member')

    current_awardee_assignment = current_assignments.filter(
        relationship='AWARDEE'
    ).first()

    current_occupants = Occupant.objects.none()
    if current_awardee_assignment:
        current_occupants = current_awardee_assignment.occupants.filter(
            start_date__lte=today,
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=today)
        ).order_by('-is_current_heir', 'last_name', 'first_name')

    past_occupants = Occupant.objects.filter(
        assignment__property=property_obj,
        end_date__lt=today,
    ).select_related('assignment__member').order_by('-end_date', 'last_name', 'first_name')

    future_occupants = Occupant.objects.filter(
        assignment__property=property_obj,
        start_date__gt=today,
    ).select_related('assignment__member').order_by('start_date', 'last_name', 'first_name')



    context = {
        'property': property_obj,
        'current_assignments': current_assignments,
        'past_assignments': past_assignments,
        'future_assignments': future_assignments,
        'current_awardee_assignment': current_awardee_assignment,
        'current_occupants': current_occupants,
        'past_occupants': past_occupants,
        'future_occupants': future_occupants,
    }

    return render(
        request,
        'properties/property_detail.html',
        context
    )


# Edit a property
@hoa_permission_required('properties.change_property')
def property_update(request, pk):

    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(
        Property,
        pk=pk
    )

    if request.method == 'POST':

        form = PropertyForm(
            request.POST,
            instance=property_obj
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Property information updated successfully.'
            )

            if has_hoa_permission(request.user, 'properties.view_property'):
                return redirect('properties:detail', pk=property_obj.pk)
            return redirect('dashboard')

    else:

        form = PropertyForm(
            instance=property_obj
        )

    context = {
        'form': form,
        'property': property_obj,
        'page_title': 'Edit Property',
        'button_text': 'Update Property',
    }

    return render(
        request,
        'properties/property_form.html',
        context
    )


# Assign a member to a property
@hoa_permission_required('properties.assign_lot')
def assignment_create(request, pk):

    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(
        Property,
        pk=pk
    )

    if request.method == 'POST':

        form = MembershipAssignmentForm(
            request.POST,
            property_obj=property_obj
        )

        if form.is_valid():

            assignment = form.save(commit=False)

            assignment.property = property_obj

            try:
                assignment.full_clean()
                assignment.save()
            except ValidationError as error:
                form.add_error(None, error)
                return render(
                    request,
                    'properties/assignment_form.html',
                    {'form': form, 'property': property_obj},
                )

            messages.success(
                request,
                'Member successfully assigned to property.'
            )

            if has_hoa_permission(request.user, 'properties.view_property'):
                return redirect('properties:detail', pk=property_obj.pk)
            return redirect('dashboard')

    else:

        form = MembershipAssignmentForm(
            property_obj=property_obj
        )

    context = {
        'form': form,
        'property': property_obj,
    }

    return render(
        request,
        'properties/assignment_form.html',
        context
    )


# End a member-property assignment
@hoa_permission_required('properties.end_lot_assignment')
@require_POST
def assignment_end(request, assignment_id):

    if not request.user.is_staff:
        raise PermissionDenied

    assignment = get_object_or_404(
        MembershipAssignment,
        pk=assignment_id
    )

    if assignment.end_date is not None:

        messages.warning(
            request,
            'This assignment has already ended.'
        )

    elif timezone.localdate() < assignment.start_date:

        messages.error(
            request,
            'An assignment cannot end before its start date.'
        )

    else:

        assignment.end_date = timezone.localdate()

        assignment.save(update_fields=['end_date'])

        messages.success(
            request,
            'Member-property assignment successfully ended.'
        )

    return redirect(
        'properties:detail',
        pk=assignment.property_id
    )

# Add a household member to the current awardee assignment.
@hoa_permission_required('properties.manage_occupants')
def occupant_create(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(Property, pk=pk)
    today = timezone.localdate()
    awardee_assignments = MembershipAssignment.objects.filter(
        property=property_obj,
        relationship='AWARDEE',
        start_date__lte=today,
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    )

    if awardee_assignments.count() != 1:
        messages.error(
            request,
            'A property must have exactly one active awardee before household members can be recorded.'
        )
        return redirect('properties:detail', pk=property_obj.pk)

    assignment = awardee_assignments.select_related('member').first()
    if request.method == 'POST':
        form = OccupantForm(request.POST, assignment_obj=assignment)
        if form.is_valid():
            occupant = form.save(commit=False)
            occupant.assignment = assignment
            occupant.full_clean()
            occupant.save()
            messages.success(request, f'{occupant} was added to the household.')
            return redirect('properties:detail', pk=property_obj.pk)
    else:
        form = OccupantForm(assignment_obj=assignment)

    return render(request, 'properties/occupant_form.html', {
        'form': form,
        'property': property_obj,
        'occupant': None,
        'page_title': 'Add Household Member',
        'button_text': 'Save Household Member',
    })


# Correct household-member and heir details without altering assignment history.
@hoa_permission_required('properties.manage_occupants')
def occupant_update(request, occupant_id):
    if not request.user.is_staff:
        raise PermissionDenied

    occupant = get_object_or_404(
        Occupant.objects.select_related('assignment__property', 'assignment__member'),
        pk=occupant_id,
    )
    property_obj = occupant.assignment.property

    if request.method == 'POST':
        form = OccupantForm(
            request.POST,
            instance=occupant,
            assignment_obj=occupant.assignment,
        )
        if form.is_valid():
            updated = form.save()
            messages.success(request, f'{updated} household information was updated.')
            return redirect('properties:detail', pk=property_obj.pk)
    else:
        form = OccupantForm(instance=occupant, assignment_obj=occupant.assignment)

    return render(request, 'properties/occupant_form.html', {
        'form': form,
        'property': property_obj,
        'occupant': occupant,
        'page_title': 'Edit Household Member',
        'button_text': 'Update Household Member',
    })


# Remove an occupant by ending the record; never delete household history.
@hoa_permission_required('properties.manage_occupants')
@require_POST
def occupant_end(request, occupant_id):
    if not request.user.is_staff:
        raise PermissionDenied

    occupant = get_object_or_404(
        Occupant.objects.select_related('assignment__property'),
        pk=occupant_id,
    )
    property_id = occupant.assignment.property_id

    if occupant.end_date is not None:
        messages.info(request, 'This household member has already been removed.')
    elif timezone.localdate() < occupant.start_date:
        messages.error(request, 'The removal date cannot be earlier than the household member start date.')
    else:
        occupant.end_date = timezone.localdate()
        occupant.is_current_heir = False
        occupant.save(update_fields=['end_date', 'is_current_heir'])
        messages.success(request, f'{occupant} was removed from the current household. Historical details were preserved.')

    return redirect('properties:detail', pk=property_id)
