from datetime import timedelta

from django.db.models import Q

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.permissions import require_hoa_permission

from .models import (
    Property,
    MembershipAssignment,
    Occupant,
    AwardeeSuccession,
)


def check_succession_permission(user):
    require_hoa_permission(user, 'properties.manage_awardee_succession')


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
    if previous.end_date is not None and previous.end_date < effective_date:
        raise ValidationError(
            'The previous awardee assignment ended before the succession date.'
        )

    if previous.relationship != 'AWARDEE':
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
        relationship='AWARDEE',
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=effective_date)
    )

    if (
        current_awardees.count() != 1
        or current_awardees.first().pk != previous.pk
    ):
        raise ValidationError(
            'Resolve existing awardee assignments before succession.'
        )

    # 6. Prevent the heir from being an existing awardee of another lot.
    existing_awardee_on_other_property = MembershipAssignment.objects.filter(
        member=successor_member,
        relationship='AWARDEE',
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=effective_date)
    ).exclude(property=property_obj).exists()

    if existing_awardee_on_other_property:
        raise ValidationError(
            'The successor is already an awardee/owner of another lot on the succession date. '
            'One person may own only one awarded lot.'
        )

    if successor_member.status != 'ACTIVE':
        raise ValidationError(
            'The successor must be an active member.'
        )

    if successor_member.pk == previous.member_id:
        raise ValidationError(
            'The successor must be different from the previous awardee.'
        )

    # 7. Check whether the successor already has an
    # active household/tenant assignment on this same property.
    successor_assignments = list(
        MembershipAssignment.objects.select_for_update().filter(
            member=successor_member,
            property=property_obj,
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=effective_date)
        ).exclude(pk=previous.pk)
    )

    for assignment in successor_assignments:

        if assignment.relationship == 'AWARDEE':
            raise ValidationError(
                'The successor already has an active awardee assignment.'
            )

        if assignment.start_date > previous_end_date:
            raise ValidationError(
                'The successor has an assignment that starts after the proposed succession cutoff.'
            )

        assignment.end_date = previous_end_date

        assignment.save(
            update_fields=['end_date']
        )

    # 8. Do not leave household records scheduled to start after the old
    # awardee's final day attached to an ended assignment.
    if Occupant.objects.filter(
        assignment=previous,
        start_date__gt=previous_end_date,
    ).exists():
        raise ValidationError(
            'A household member is scheduled to start after the previous awardee assignment ends. '
            'Review that household record before recording succession.'
        )

    # Retrieve the previous household's occupants who remain present on the
    # succession effective date.
    previous_occupants = list(
        Occupant.objects.select_for_update().filter(
            assignment=previous,
            start_date__lte=effective_date,
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=effective_date)
        )
    )
    original_occupant_end_dates = {
        occupant.pk: occupant.end_date
        for occupant in previous_occupants
    }

    for occupant in previous_occupants:

        if occupant.start_date > previous_end_date:
            raise ValidationError(
                'An occupant starts after the proposed succession cutoff.'
            )

        occupant.end_date = previous_end_date

        occupant.save(
            update_fields=['end_date']
        )

    # 9. End the old awardee assignment.
    previous.end_date = previous_end_date

    previous.save(
        update_fields=['end_date']
    )

    # 10. Create the successor's new awardee assignment.
    successor_assignment = MembershipAssignment(
        member=successor_member,
        property=property_obj,
        relationship='AWARDEE',
        is_primary_contact=True,
        start_date=effective_date,
        notes='Recorded through awardee succession.'
    )
    successor_assignment.full_clean()
    successor_assignment.save()

    # 11. Preserve the previous household information.
    for occupant in previous_occupants:

        copied_occupant = Occupant(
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
            # The previous heir designation does not automatically carry
            # forward after the designated heir becomes the new awardee.
            is_current_heir=False,
            start_date=effective_date,
            end_date=original_occupant_end_dates[occupant.pk],
            remarks=occupant.remarks
        )
        copied_occupant.full_clean()
        copied_occupant.save()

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

    # Transfer the unpaid balances of already-verified assessments to the heir.
    # Original assessment/payment history remains unchanged; paired ledger
    # entries move only the outstanding liability between member accounts.
    from payments.ledger_services import transfer_succession_assessment_balances

    transfer_succession_assessment_balances(
        succession,
        recorded_by=recorded_by,
        apply=True,
    )

    return succession