from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.views.decorators.http import require_POST
from django.utils import timezone

from .models import Property, MembershipAssignment, Occupant, AwardeeSuccession
from .forms import (
    PropertyForm,
    MembershipAssignmentForm,
    OccupantForm,
    AwardeeSuccessionForm,
)
from .services import (
    AWARDEE_RELATIONSHIPS,
    complete_heir_succession,
    designate_current_heir,
    end_membership_assignment,
    get_current_heir,
    has_active_ownership_assignments,
    is_occupant_eligible_for_heir,
    remove_current_heir,
    update_membership_assignment,
)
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

    # Search block, lot, or address
    if query:

        properties = properties.filter(
            Q(block_number__icontains=query) |
            Q(lot_number__icontains=query) |
            Q(address_house_number__icontains=query) |
            Q(address_street__icontains=query) |
            Q(address_purok__icontains=query) |
            Q(address_barangay__icontains=query) |
            Q(address_city__icontains=query) |
            Q(address_postal_code__icontains=query)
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

    current_assignments = property_obj.member_assignments.filter(
        end_date__isnull=True
    ).select_related('member')

    past_assignments = property_obj.member_assignments.filter(
        end_date__isnull=False
    ).select_related('member')

    current_occupants = list(
        Occupant.objects.filter(
            assignment__property=property_obj,
            assignment__end_date__isnull=True,
            end_date__isnull=True,
        )
        .select_related('assignment', 'assignment__member')
        .order_by('-is_current_heir', 'last_name', 'first_name')
    )

    historical_occupants = (
        Occupant.objects.filter(
            assignment__property=property_obj,
        )
        .filter(
            Q(end_date__isnull=False) | Q(assignment__end_date__isnull=False)
        )
        .select_related('assignment', 'assignment__member')
        .order_by('-end_date', 'last_name', 'first_name')
    )

    current_heir = get_current_heir(property_obj)
    ownership_active = has_active_ownership_assignments(property_obj)

    eligible_heir_ids = {
        occ.pk
        for occ in current_occupants
        if (not current_heir) and is_occupant_eligible_for_heir(occ, property_obj)
    }

    successions = AwardeeSuccession.objects.filter(
        property=property_obj
    ).select_related(
        'previous_assignment__member',
        'successor_assignment__member',
        'recorded_by',
        'approved_by',
    )

    has_active_awardee = MembershipAssignment.objects.filter(
        property=property_obj,
        relationship__in=AWARDEE_RELATIONSHIPS,
        end_date__isnull=True,
    ).exists()

    has_untransferred_ended_awardee = (
        MembershipAssignment.objects.filter(
            property=property_obj,
            relationship__in=AWARDEE_RELATIONSHIPS,
            end_date__isnull=False,
        )
        .exclude(succession_from__isnull=False)
        .exists()
    )

    can_complete_succession = has_active_awardee or has_untransferred_ended_awardee

    context = {
        'property': property_obj,
        'current_assignments': current_assignments,
        'past_assignments': past_assignments,
        'current_occupants': current_occupants,
        'historical_occupants': historical_occupants,
        'current_heir': current_heir,
        'has_active_ownership_assignments': ownership_active,
        'eligible_heir_ids': eligible_heir_ids,
        'successions': successions,
        'can_complete_succession': can_complete_succession,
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

            assignment.save()

            # Automatically register an active household occupant record for
            # Household Member assignments so they appear in Occupants / Heir management.
            if assignment.relationship == 'HOUSEHOLD':
                member = assignment.member
                Occupant.objects.get_or_create(
                    assignment=assignment,
                    first_name=member.first_name,
                    last_name=member.last_name,
                    end_date__isnull=True,
                    defaults={
                        'middle_name': member.middle_name,
                        'suffix': member.suffix,
                        'contact_number': member.contact_number,
                        'relationship_to_awardee': 'Household Member',
                        'is_actual_occupant': True,
                        'is_family_member': True,
                        'can_pay_dues': True,
                        'is_current_heir': False,
                        'start_date': assignment.start_date,
                    },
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
        'page_title': 'Assign Member to Property',
        'button_text': 'Assign Member',
    }

    return render(
        request,
        'properties/assignment_form.html',
        context
    )


# Edit an existing active property assignment
@hoa_permission_required('properties.assign_lot')
def assignment_update(request, assignment_id):

    if not request.user.is_staff:
        raise PermissionDenied

    assignment = get_object_or_404(
        MembershipAssignment.objects.select_related('property', 'member'),
        pk=assignment_id,
    )
    property_obj = assignment.property

    if assignment.end_date is not None:
        messages.error(
            request,
            'Historical or ended assignments cannot be edited.'
        )
        return redirect('properties:detail', pk=property_obj.pk)

    if request.method == 'POST':
        form = MembershipAssignmentForm(
            request.POST,
            instance=assignment,
            property_obj=property_obj,
        )

        if form.is_valid():
            try:
                updated = update_membership_assignment(
                    assignment.pk,
                    relationship=form.cleaned_data['relationship'],
                    is_primary_contact=form.cleaned_data['is_primary_contact'],
                    start_date=form.cleaned_data['start_date'],
                    notes=form.cleaned_data.get('notes', ''),
                    acted_by=request.user,
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                if updated.relationship == 'HOUSEHOLD':
                    member = updated.member
                    Occupant.objects.get_or_create(
                        assignment=updated,
                        first_name=member.first_name,
                        last_name=member.last_name,
                        end_date__isnull=True,
                        defaults={
                            'middle_name': member.middle_name,
                            'suffix': member.suffix,
                            'contact_number': member.contact_number,
                            'relationship_to_awardee': 'Household Member',
                            'is_actual_occupant': True,
                            'is_family_member': True,
                            'can_pay_dues': True,
                            'is_current_heir': False,
                            'start_date': updated.start_date,
                        },
                    )

                messages.success(
                    request,
                    'Property assignment updated successfully.'
                )
                return redirect('properties:detail', pk=property_obj.pk)
    else:
        form = MembershipAssignmentForm(
            instance=assignment,
            property_obj=property_obj,
        )

    context = {
        'form': form,
        'property': property_obj,
        'assignment': assignment,
        'page_title': 'Edit Property Assignment',
        'button_text': 'Save Assignment Changes',
    }

    return render(
        request,
        'properties/assignment_form.html',
        context,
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

    try:
        end_membership_assignment(assignment.pk, request.user)
    except ValidationError as error:
        messages.error(request, '; '.join(error.messages))
    else:
        messages.success(
            request,
            'Member-property assignment successfully ended.'
        )

    return redirect(
        'properties:detail',
        pk=assignment.property_id
    )


# Add an occupant to an active property assignment
@hoa_permission_required('properties.manage_occupants')
def occupant_create(request, pk):

    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(Property, pk=pk)

    if not property_obj.member_assignments.filter(end_date__isnull=True).exists():
        messages.error(
            request,
            'Add an active property assignment before recording an occupant.'
        )
        return redirect('properties:detail', pk=property_obj.pk)

    if request.method == 'POST':
        form = OccupantForm(request.POST, property_obj=property_obj)
        if form.is_valid():
            occupant = form.save(commit=False)
            occupant.is_current_heir = False
            occupant.save()
            messages.success(
                request,
                f'Occupant {occupant} recorded successfully.'
            )
            return redirect('properties:detail', pk=property_obj.pk)
    else:
        form = OccupantForm(property_obj=property_obj)

    return render(
        request,
        'properties/occupant_form.html',
        {
            'form': form,
            'property': property_obj,
            'page_title': 'Add Property Occupant',
            'button_text': 'Save Occupant',
        },
    )


# Designate a Household Member occupant as the current heir
@hoa_permission_required('properties.manage_heir')
def designate_heir(request, pk, occupant_id):

    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(Property, pk=pk)
    occupant = get_object_or_404(
        Occupant.objects.select_related('assignment', 'assignment__member'),
        pk=occupant_id,
        assignment__property=property_obj,
    )

    if request.method == 'POST':
        try:
            designate_current_heir(property_obj, occupant.pk, request.user)
        except ValidationError as error:
            messages.error(request, '; '.join(error.messages))
        else:
            messages.success(
                request,
                f'{occupant} has been designated as the current heir for '
                f'Block {property_obj.block_number} - Lot {property_obj.lot_number}. '
                'This is an HOA administrative record and does not transfer legal ownership.'
            )
        return redirect('properties:detail', pk=property_obj.pk)

    return render(
        request,
        'properties/heir_confirm.html',
        {
            'property': property_obj,
            'occupant': occupant,
            'action': 'designate',
            'page_title': 'Confirm Current Heir Designation',
            'confirm_message': (
                'Are you sure you want to designate this Household Member as the '
                'current heir of this property? This action will update the HOA\'s '
                'heir records but will not transfer legal ownership or property title.'
            ),
            'button_text': 'Confirm Designate as Heir',
            'button_class': 'primary-button',
        },
    )


# Remove an occupant's current heir designation
@hoa_permission_required('properties.manage_heir')
def remove_heir(request, pk, occupant_id):

    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(Property, pk=pk)
    occupant = get_object_or_404(
        Occupant.objects.select_related('assignment', 'assignment__member'),
        pk=occupant_id,
        assignment__property=property_obj,
    )

    if request.method == 'POST':
        try:
            remove_current_heir(property_obj, occupant.pk, request.user)
        except ValidationError as error:
            messages.error(request, '; '.join(error.messages))
        else:
            messages.success(
                request,
                f'Current heir designation removed for {occupant}. '
                'They remain recorded as a Household Member.'
            )
        return redirect('properties:detail', pk=property_obj.pk)

    return render(
        request,
        'properties/heir_confirm.html',
        {
            'property': property_obj,
            'occupant': occupant,
            'action': 'remove',
            'page_title': 'Confirm Remove Current Heir',
            'confirm_message': (
                'Are you sure you want to remove this person\'s current heir '
                'designation? The person will remain recorded as a Household Member '
                'unless a separate authorized action changes their status.'
            ),
            'button_text': 'Confirm Remove Heir',
            'button_class': 'danger-button',
        },
    )


# Complete approved awardee succession
@hoa_permission_required('properties.manage_awardee_succession')
def record_succession(request, pk):

    if not request.user.is_staff:
        raise PermissionDenied

    property_obj = get_object_or_404(Property, pk=pk)
    current_heir = get_current_heir(property_obj)
    initial_successor = (
        current_heir.assignment.member
        if current_heir and current_heir.assignment.member.status == 'ACTIVE'
        else None
    )

    if request.method == 'POST':
        form = AwardeeSuccessionForm(
            request.POST,
            initial_successor=initial_successor,
        )
        if form.is_valid():
            try:
                succession = complete_heir_succession(
                    property_obj,
                    successor_member=form.cleaned_data['successor_member'],
                    effective_date=form.cleaned_data['effective_date'],
                    recorded_by=request.user,
                    document_reference=form.cleaned_data['document_reference'],
                    notes=form.cleaned_data.get('notes', ''),
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(
                    request,
                    f'Awardee succession completed. {succession.successor_assignment.member} '
                    'is now the recognized Awardee, previous history was preserved, and '
                    'outstanding verified assessment balances were transferred.'
                )
                return redirect('properties:detail', pk=property_obj.pk)
    else:
        form = AwardeeSuccessionForm(initial_successor=initial_successor)

    return render(
        request,
        'properties/succession_form.html',
        {
            'form': form,
            'property': property_obj,
            'current_heir': current_heir,
            'page_title': 'Complete Awardee Succession',
            'button_text': 'Complete Succession',
        },
    )
