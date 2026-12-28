from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.permissions import require_hoa_permission
from payments.ledger_services import transfer_succession_assessment_balances

from .models import (
    Property,
    MembershipAssignment,
    Occupant,
    AwardeeSuccession,
)

AWARDEE_RELATIONSHIPS = ('AWARDEE', 'OWNER')
OWNERSHIP_RELATIONSHIPS = ('AWARDEE', 'OWNER', 'CO_OWNER')


def check_succession_permission(user):
    require_hoa_permission(user, 'properties.manage_awardee_succession')


def check_heir_permission(user):
    require_hoa_permission(user, 'properties.manage_heir')


def _normalized_person_key(first_name, last_name):
    return (
        (first_name or '').strip().lower(),
        (last_name or '').strip().lower(),
    )


def has_active_ownership_assignments(property_obj):
    return MembershipAssignment.objects.filter(
        property=property_obj,
        relationship__in=OWNERSHIP_RELATIONSHIPS,
        end_date__isnull=True,
    ).exists()


def get_current_heir(property_obj):
    return (
        Occupant.objects.filter(
            assignment__property=property_obj,
            assignment__end_date__isnull=True,
            end_date__isnull=True,
            is_current_heir=True,
        )
        .select_related('assignment', 'assignment__member', 'assignment__property')
        .first()
    )


def is_occupant_eligible_for_heir(occupant, property_obj):
    if occupant.assignment.property_id != property_obj.pk:
        return False
    if occupant.end_date is not None:
        return False
    if occupant.assignment.end_date is not None:
        return False
    if occupant.assignment.relationship != 'HOUSEHOLD':
        return False
    if has_active_ownership_assignments(property_obj):
        return False
    return True


@transaction.atomic
def designate_current_heir(property_obj, occupant_id, acted_by):
    """Designate one eligible current Household Member occupant as the
    property's administrative current heir. Does not transfer legal ownership.
    """
    check_heir_permission(acted_by)

    locked_property = Property.objects.select_for_update().get(pk=property_obj.pk)

    occupant = (
        Occupant.objects.select_for_update()
        .select_related('assignment', 'assignment__property', 'assignment__member')
        .filter(pk=occupant_id)
        .first()
    )

    if not occupant or occupant.assignment.property_id != locked_property.pk:
        raise ValidationError('The selected occupant does not belong to this property.')

    if occupant.end_date is not None or occupant.assignment.end_date is not None:
        raise ValidationError(
            'Historical or inactive occupants cannot be designated as the current heir.'
        )

    if occupant.assignment.relationship != 'HOUSEHOLD':
        raise ValidationError(
            'Only an active Household Member of this property can be designated as the current heir.'
        )

    if has_active_ownership_assignments(locked_property):
        raise ValidationError(
            'Existing Awardee and Conjugal Co-Owner assignments must be formally ended '
            'before designating a current heir.'
        )

    existing_heir = (
        Occupant.objects.select_for_update()
        .filter(
            assignment__property=locked_property,
            end_date__isnull=True,
            is_current_heir=True,
        )
        .exclude(pk=occupant.pk)
        .first()
    )

    if existing_heir:
        raise ValidationError(
            'Another current heir is already designated for this property. '
            'Remove the existing heir designation before assigning a new one.'
        )

    if occupant.is_current_heir:
        return occupant

    occupant.is_current_heir = True
    occupant.full_clean()
    occupant.save(update_fields=['is_current_heir'])
    return occupant


@transaction.atomic
def remove_current_heir(property_obj, occupant_id, acted_by):
    """Remove an occupant's current heir designation while preserving their
    Occupant and MembershipAssignment records.
    """
    check_heir_permission(acted_by)

    locked_property = Property.objects.select_for_update().get(pk=property_obj.pk)

    occupant = (
        Occupant.objects.select_for_update()
        .select_related('assignment', 'assignment__property')
        .filter(pk=occupant_id)
        .first()
    )

    if not occupant or occupant.assignment.property_id != locked_property.pk:
        raise ValidationError('The selected occupant does not belong to this property.')

    if not occupant.is_current_heir:
        raise ValidationError('This occupant is not currently designated as the heir.')

    occupant.is_current_heir = False
    occupant.save(update_fields=['is_current_heir'])
    return occupant


@transaction.atomic
def update_membership_assignment(
    assignment_id,
    *,
    relationship,
    is_primary_contact=None,
    start_date=None,
    notes=None,
    acted_by,
):
    """Edit an active membership assignment while preserving history and
    enforcing ownership, heir, and primary-contact invariants.
    """
    require_hoa_permission(acted_by, 'properties.assign_lot')

    assignment = (
        MembershipAssignment.objects.select_for_update()
        .select_related('property', 'member')
        .get(pk=assignment_id)
    )
    property_obj = Property.objects.select_for_update().get(pk=assignment.property_id)

    if is_primary_contact is None:
        is_primary_contact = assignment.is_primary_contact
    if start_date is None:
        start_date = assignment.start_date
    if notes is None:
        notes = assignment.notes

    if assignment.end_date is not None:
        raise ValidationError('Historical or ended assignments cannot be edited.')

    valid_relationships = dict(MembershipAssignment.RELATIONSHIP_CHOICES)
    if relationship == 'HEIR' or relationship not in valid_relationships:
        raise ValidationError(
            'Invalid assignment relationship. Use the Occupants section to designate a current heir.'
        )

    if relationship in AWARDEE_RELATIONSHIPS:
        other_awardee = (
            MembershipAssignment.objects.filter(
                property=property_obj,
                relationship__in=AWARDEE_RELATIONSHIPS,
                end_date__isnull=True,
            )
            .exclude(pk=assignment.pk)
            .exists()
        )
        if other_awardee:
            raise ValidationError(
                'This property already has an active Awardee assignment.'
            )

        member_other_lot = (
            MembershipAssignment.objects.filter(
                member=assignment.member,
                relationship__in=AWARDEE_RELATIONSHIPS,
                end_date__isnull=True,
            )
            .exclude(pk=assignment.pk)
            .exists()
        )
        if member_other_lot:
            raise ValidationError(
                'This member is already an active Awardee of another property.'
            )

    if is_primary_contact:
        other_primary = (
            MembershipAssignment.objects.filter(
                property=property_obj,
                end_date__isnull=True,
                is_primary_contact=True,
            )
            .exclude(pk=assignment.pk)
            .exists()
        )
        if other_primary:
            raise ValidationError(
                'This property already has an active primary contact.'
            )

    if assignment.relationship == 'HOUSEHOLD' and relationship != 'HOUSEHOLD':
        has_heir_occupant = Occupant.objects.filter(
            assignment=assignment,
            end_date__isnull=True,
            is_current_heir=True,
        ).exists()
        if has_heir_occupant:
            raise ValidationError(
                'Remove the current heir designation before changing this Household Member relationship.'
            )

    assignment.relationship = relationship
    assignment.is_primary_contact = bool(is_primary_contact)
    assignment.start_date = start_date
    assignment.notes = notes or ''
    assignment.save(update_fields=['relationship', 'is_primary_contact', 'start_date', 'notes'])
    return assignment


@transaction.atomic
def end_membership_assignment(assignment_id, acted_by, end_date=None):
    """End an active assignment and transition its directly linked active
    occupants to historical records without deleting any history.
    """
    require_hoa_permission(acted_by, 'properties.end_lot_assignment')

    assignment = (
        MembershipAssignment.objects.select_for_update()
        .select_related('property')
        .get(pk=assignment_id)
    )

    if assignment.end_date is not None:
        raise ValidationError('This assignment has already ended.')

    effective_end = end_date or timezone.localdate()

    if effective_end < assignment.start_date:
        raise ValidationError('An assignment cannot end before its start date.')

    assignment.end_date = effective_end
    assignment.save(update_fields=['end_date'])

    # End occupants directly linked to this ended assignment and clear any heir flag.
    linked_occupants = Occupant.objects.select_for_update().filter(
        assignment=assignment,
        end_date__isnull=True,
    )
    for occupant in linked_occupants:
        occ_end = max(effective_end, occupant.start_date)
        occupant.end_date = occ_end
        occupant.is_current_heir = False
        occupant.save(update_fields=['end_date', 'is_current_heir'])

    return assignment


@transaction.atomic
def record_awardee_succession(
    previous_assignment_id,
    successor_member,
    effective_date,
    recorded_by,
    document_reference='',
    notes=''
):

    # 1. Only an officer with the succession permission may perform this action.
    check_succession_permission(recorded_by)

    # 2. Lock the previous assignment and property.
    previous = MembershipAssignment.objects.select_for_update().get(
        pk=previous_assignment_id
    )

    property_obj = Property.objects.select_for_update().get(
        pk=previous.property_id
    )

    # 3. Confirm that the previous assignment is active.
    if previous.end_date is not None:
        raise ValidationError(
            'The previous awardee assignment has already ended.'
        )

    if previous.relationship not in AWARDEE_RELATIONSHIPS:
        raise ValidationError(
            'The selected assignment is not a recognized awardee assignment.'
        )

    # 4. Define succession dates.
    if effective_date <= previous.start_date:
        raise ValidationError(
            'The succession date must be after the previous assignment start date.'
        )

    previous_end_date = effective_date - timedelta(days=1)

    # 5. Confirm exactly one current awardee assignment.
    current_awardees = MembershipAssignment.objects.filter(
        property=property_obj,
        relationship__in=AWARDEE_RELATIONSHIPS,
        end_date__isnull=True
    )

    if (
        current_awardees.count() != 1
        or current_awardees.first().pk != previous.pk
    ):
        raise ValidationError(
            'Resolve existing awardee assignments before succession.'
        )

    # 6. Prevent the heir from being an existing awardee of another lot.
    existing_awardee = MembershipAssignment.objects.filter(
        member=successor_member,
        relationship__in=AWARDEE_RELATIONSHIPS,
        end_date__isnull=True
    ).exclude(
        pk=previous.pk
    ).exists()

    if existing_awardee:
        raise ValidationError(
            'The successor is already an awardee of another property.'
        )

    if successor_member.status != 'ACTIVE':
        raise ValidationError(
            'The successor must be an active member.'
        )

    if successor_member.pk == previous.member_id:
        raise ValidationError(
            'The successor must be different from the previous awardee.'
        )

    # 7. End any active household/tenant assignment for the successor on this property.
    successor_assignments = list(
        MembershipAssignment.objects.select_for_update().filter(
            member=successor_member,
            property=property_obj,
            end_date__isnull=True
        ).exclude(pk=previous.pk)
    )

    for assignment in successor_assignments:

        if assignment.relationship in AWARDEE_RELATIONSHIPS:
            raise ValidationError(
                'The successor already has an active awardee assignment.'
            )

        if assignment.start_date > previous_end_date:
            raise ValidationError(
                'The successor has an assignment that starts after the proposed succession cutoff.'
            )

        assignment.end_date = previous_end_date
        assignment.save(update_fields=['end_date'])

        # End and clear heir flag on occupants directly under the successor's old assignment.
        for occ in Occupant.objects.select_for_update().filter(
            assignment=assignment,
            end_date__isnull=True,
        ):
            occ.end_date = max(previous_end_date, occ.start_date)
            occ.is_current_heir = False
            occ.save(update_fields=['end_date', 'is_current_heir'])

    # 8. Retrieve the previous household's active occupants.
    previous_occupants = list(
        Occupant.objects.select_for_update().filter(
            assignment=previous,
            end_date__isnull=True
        )
    )

    for occupant in previous_occupants:

        if occupant.start_date > previous_end_date:
            raise ValidationError(
                'An occupant starts after the proposed succession cutoff.'
            )

        occupant.end_date = previous_end_date
        occupant.is_current_heir = False
        occupant.save(update_fields=['end_date', 'is_current_heir'])

    # Clear any remaining current heir flags on this property.
    Occupant.objects.select_for_update().filter(
        assignment__property=property_obj,
        is_current_heir=True,
    ).update(is_current_heir=False)

    # 9. End the old awardee assignment.
    previous.end_date = previous_end_date
    previous.save(update_fields=['end_date'])

    # 10. Create the successor's new awardee assignment.
    has_other_primary = MembershipAssignment.objects.filter(
        property=property_obj,
        end_date__isnull=True,
        is_primary_contact=True,
    ).exists()

    successor_assignment = MembershipAssignment.objects.create(
        member=successor_member,
        property=property_obj,
        relationship='AWARDEE',
        is_primary_contact=not has_other_primary,
        start_date=effective_date,
        notes='Recorded through awardee succession.'
    )

    # 11. Preserve previous household occupants without duplicating the new Awardee
    # or any occupant already active on the property.
    successor_name_key = _normalized_person_key(
        successor_member.first_name,
        successor_member.last_name,
    )
    existing_active_names = {
        _normalized_person_key(occ.first_name, occ.last_name)
        for occ in Occupant.objects.filter(
            assignment__property=property_obj,
            end_date__isnull=True,
        )
    }

    for occupant in previous_occupants:
        occ_key = _normalized_person_key(occupant.first_name, occupant.last_name)
        if occ_key == successor_name_key or occ_key in existing_active_names:
            continue
        existing_active_names.add(occ_key)
        Occupant.objects.create(
            assignment=successor_assignment,
            first_name=occupant.first_name,
            middle_name=occupant.middle_name,
            last_name=occupant.last_name,
            suffix=occupant.suffix,
            contact_number=occupant.contact_number,
            relationship_to_awardee=occupant.relationship_to_awardee,
            classification=occupant.classification,
            is_actual_occupant=occupant.is_actual_occupant,
            is_family_member=occupant.is_family_member,
            can_pay_dues=occupant.can_pay_dues,
            is_current_heir=False,
            start_date=effective_date,
            remarks=occupant.remarks
        )

    # 12. Create the succession history.
    succession = AwardeeSuccession(
        property=property_obj,
        previous_assignment=previous,
        successor_assignment=successor_assignment,
        effective_date=effective_date,
        basis='INHERITANCE',
        document_reference=document_reference,
        notes=notes,
        recorded_by=recorded_by,
        approved_by=recorded_by
    )

    succession.full_clean()
    succession.save()

    # 13. Transfer any outstanding verified assessment balances cleanly.
    transfer_succession_assessment_balances(
        succession,
        recorded_by=recorded_by,
        apply=True,
    )

    return succession


@transaction.atomic
def complete_heir_succession(
    property_obj,
    *,
    successor_member,
    effective_date,
    recorded_by,
    document_reference='',
    notes='',
    previous_assignment_id=None,
):
    """Complete succession for a property where either:
    (a) the previous Awardee and Conjugal Co-Owner assignments were already ended
        and a current heir was designated (FIX_READ_ME Section 7.1 workflow), or
    (b) an active Awardee assignment is still open (delegates to record_awardee_succession).
    """
    check_succession_permission(recorded_by)

    locked_property = Property.objects.select_for_update().get(pk=property_obj.pk)

    active_awardees = list(
        MembershipAssignment.objects.select_for_update().filter(
            property=locked_property,
            relationship__in=AWARDEE_RELATIONSHIPS,
            end_date__isnull=True,
        )
    )

    # Case (b): an active Awardee assignment exists — use the standard workflow.
    if active_awardees:
        if len(active_awardees) != 1:
            raise ValidationError(
                'Resolve existing awardee assignments before succession.'
            )
        target_prev_id = previous_assignment_id or active_awardees[0].pk
        return record_awardee_succession(
            previous_assignment_id=target_prev_id,
            successor_member=successor_member,
            effective_date=effective_date,
            recorded_by=recorded_by,
            document_reference=document_reference,
            notes=notes,
        )

    # Case (a): Awardee assignment was already ended (heir-first workflow).
    if MembershipAssignment.objects.filter(
        property=locked_property,
        relationship='CO_OWNER',
        end_date__isnull=True,
    ).exists():
        raise ValidationError(
            'Existing Conjugal Co-Owner assignments must be resolved before completing succession.'
        )

    if previous_assignment_id:
        previous = MembershipAssignment.objects.select_for_update().filter(
            pk=previous_assignment_id,
            property=locked_property,
            relationship__in=AWARDEE_RELATIONSHIPS,
        ).first()
    else:
        previous = (
            MembershipAssignment.objects.select_for_update()
            .filter(
                property=locked_property,
                relationship__in=AWARDEE_RELATIONSHIPS,
                end_date__isnull=False,
            )
            .exclude(succession_from__isnull=False)
            .order_by('-end_date', '-pk')
            .first()
        )

    if not previous:
        raise ValidationError(
            'No prior Awardee assignment was found to complete succession from.'
        )

    if hasattr(previous, 'succession_from'):
        raise ValidationError(
            'Succession has already been recorded for the previous Awardee assignment.'
        )

    if effective_date < previous.start_date:
        raise ValidationError(
            'Succession cannot take effect before the previous assignment start date.'
        )

    if successor_member.status != 'ACTIVE':
        raise ValidationError('The successor must be an active member.')

    if successor_member.pk == previous.member_id:
        raise ValidationError(
            'The successor must be different from the previous awardee.'
        )

    existing_other_lot = MembershipAssignment.objects.filter(
        member=successor_member,
        relationship__in=AWARDEE_RELATIONSHIPS,
        end_date__isnull=True,
    ).exists()
    if existing_other_lot:
        raise ValidationError(
            'The successor is already an awardee of another property.'
        )

    if not (document_reference or '').strip():
        raise ValidationError(
            'A supporting document or approval reference is required to complete succession.'
        )

    # End the successor's existing Household/Tenant assignment on this property
    # (preserving history and preventing duplicate Household + Awardee records).
    previous_cutoff = effective_date - timedelta(days=1)
    successor_assignments = list(
        MembershipAssignment.objects.select_for_update().filter(
            member=successor_member,
            property=locked_property,
            end_date__isnull=True,
        )
    )
    for assignment in successor_assignments:
        end_dt = max(previous_cutoff, assignment.start_date)
        assignment.end_date = end_dt
        assignment.save(update_fields=['end_date'])
        for occ in Occupant.objects.select_for_update().filter(
            assignment=assignment,
            end_date__isnull=True,
        ):
            occ.end_date = max(end_dt, occ.start_date)
            occ.is_current_heir = False
            occ.save(update_fields=['end_date', 'is_current_heir'])

    # Clear any remaining current heir flags on the property.
    Occupant.objects.select_for_update().filter(
        assignment__property=locked_property,
        is_current_heir=True,
    ).update(is_current_heir=False)

    # Create the new Awardee assignment.
    has_other_primary = MembershipAssignment.objects.filter(
        property=locked_property,
        end_date__isnull=True,
        is_primary_contact=True,
    ).exists()

    successor_assignment = MembershipAssignment.objects.create(
        member=successor_member,
        property=locked_property,
        relationship='AWARDEE',
        is_primary_contact=not has_other_primary,
        start_date=effective_date,
        notes='Recorded through awardee succession.',
    )

    succession = AwardeeSuccession(
        property=locked_property,
        previous_assignment=previous,
        successor_assignment=successor_assignment,
        effective_date=effective_date,
        basis='INHERITANCE',
        document_reference=document_reference.strip(),
        notes=(notes or '').strip(),
        recorded_by=recorded_by,
        approved_by=recorded_by,
    )
    succession.full_clean()
    succession.save()

    # Transfer any outstanding verified assessment balances cleanly.
    transfer_succession_assessment_balances(
        succession,
        recorded_by=recorded_by,
        apply=True,
    )

    return succession
