"""Consolidate HOA ownership and awardee status into MembershipAssignment.

The HOA rule is that the awardee is the owner of exactly one awarded lot.
PropertyOwnership was introduced by an earlier interpretation that separated
those concepts. This migration safely moves its history into AWARDEE
assignments and removes the redundant model.
"""

import re
from datetime import date

from django.db import migrations, models
from django.db.models import Q


def periods_overlap(first_start, first_end, second_start, second_end):
    first_end = first_end or date.max
    second_end = second_end or date.max
    return first_start <= second_end and second_start <= first_end


def _same_period(record, ownership):
    return (
        record['member_id'] == ownership['member_id']
        and record['property_id'] == ownership['property_id']
        and record['start_date'] == ownership['start_date']
        and record['end_date'] == ownership['end_date']
    )


def merge_ownership_into_awardee(apps, schema_editor):
    db = schema_editor.connection.alias
    Assignment = apps.get_model('properties', 'MembershipAssignment')
    Ownership = apps.get_model('properties', 'PropertyOwnership')

    assignments = list(
        Assignment.objects.using(db)
        .order_by('pk')
        .values(
            'id', 'member_id', 'property_id', 'relationship',
            'start_date', 'end_date', 'is_primary_contact', 'notes',
        )
    )
    ownerships = list(
        Ownership.objects.using(db)
        .order_by('pk')
        .values('id', 'member_id', 'property_id', 'start_date', 'end_date', 'notes')
    )

    owner_assignments = {
        item['id']: item
        for item in assignments
        if item['relationship'] == 'OWNER'
    }
    non_owner_assignments = [
        item for item in assignments
        if item['relationship'] != 'OWNER'
    ]

    # The 0007 migration placed the source assignment ID in the ownership
    # notes. Use that stable link first; fall back to an exact period match.
    marker_pattern = re.compile(r'Migrated from legacy Owner assignment #(\d+)\.')
    candidates = []
    conflicts = []

    owner_by_id = dict(owner_assignments)

    for ownership in ownerships:
        marker_match = marker_pattern.search(ownership['notes'] or '')
        source_assignment = None

        if marker_match:
            source_id = int(marker_match.group(1))
            source_assignment = owner_by_id.get(source_id)
            if source_assignment and not _same_period(source_assignment, ownership):
                conflicts.append(
                    f"ownership {ownership['id']} marker points to assignment {source_id}, "
                    'but the member/property/effective dates do not match'
                )
                source_assignment = None

        if source_assignment is None:
            source_assignment = next(
                (
                    item for item in owner_assignments.values()
                    if _same_period(item, ownership)
                ),
                None,
            )

        if source_assignment is not None:
            continue

        # A matching AWARDEE assignment already represents this ownership
        # period. Do not create a duplicate assignment.
        exact_awardee = next(
            (
                item for item in non_owner_assignments
                if item['relationship'] == 'AWARDEE'
                and _same_period(item, ownership)
            ),
            None,
        )
        if exact_awardee is not None:
            continue

        candidates.append({
            'source': 'ownership',
            'source_id': ownership['id'],
            'member_id': ownership['member_id'],
            'property_id': ownership['property_id'],
            'relationship': 'AWARDEE',
            'start_date': ownership['start_date'],
            'end_date': ownership['end_date'],
            'is_primary_contact': False,
            'notes': (
                f"Consolidated from prior ownership record #{ownership['id']}. "
                f"{ownership['notes'] or ''}"
            ).strip(),
        })

    # Every legacy OWNER assignment is itself an awardee/owner assignment.
    for assignment in owner_assignments.values():
        candidates.append({
            'source': 'assignment',
            'source_id': assignment['id'],
            'member_id': assignment['member_id'],
            'property_id': assignment['property_id'],
            'relationship': 'AWARDEE',
            'start_date': assignment['start_date'],
            'end_date': assignment['end_date'],
            'is_primary_contact': assignment['is_primary_contact'],
            'notes': assignment['notes'] or '',
        })

    # Check the complete result before writing anything. Only AWARDEE is
    # ownership. A household member or resident may be associated with another
    # property without owning that property. Duplicate member/property rows,
    # duplicate overlapping awardee ownership, and primary-contact overlaps
    # remain invalid.
    for candidate in candidates:
        for existing in non_owner_assignments:
            overlap = periods_overlap(
                candidate['start_date'], candidate['end_date'],
                existing['start_date'], existing['end_date'],
            )
            if not overlap:
                continue

            if (
                candidate['member_id'] == existing['member_id']
                and candidate['property_id'] == existing['property_id']
            ):
                conflicts.append(
                    f"member {candidate['member_id']} / property {candidate['property_id']}: "
                    f"new awardee record from {candidate['source']} {candidate['source_id']} "
                    f"overlaps existing assignment {existing['id']}"
                )

            if (
                existing['relationship'] == 'AWARDEE'
                and candidate['member_id'] == existing['member_id']
            ):
                conflicts.append(
                    f"member {candidate['member_id']}: new awardee record from "
                    f"{candidate['source']} {candidate['source_id']} overlaps "
                    f"existing awardee assignment {existing['id']}"
                )

            if (
                existing['relationship'] == 'AWARDEE'
                and candidate['property_id'] == existing['property_id']
            ):
                conflicts.append(
                    f"property {candidate['property_id']}: new awardee record from "
                    f"{candidate['source']} {candidate['source_id']} overlaps "
                    f"existing awardee assignment {existing['id']}"
                )

            if (
                candidate['is_primary_contact']
                and existing['property_id'] == candidate['property_id']
                and existing['is_primary_contact']
            ):
                conflicts.append(
                    f"property {candidate['property_id']}: primary contact periods "
                    f"overlap between source {candidate['source']} {candidate['source_id']} "
                    f"and assignment {existing['id']}"
                )

    for index, first in enumerate(candidates):
        for second in candidates[index + 1:]:
            if not periods_overlap(
                first['start_date'], first['end_date'],
                second['start_date'], second['end_date'],
            ):
                continue

            if (
                first['member_id'] == second['member_id']
                and first['property_id'] == second['property_id']
            ):
                conflicts.append(
                    f"member {first['member_id']} / property {first['property_id']}: "
                    f"converted records {first['source']} {first['source_id']} and "
                    f"{second['source']} {second['source_id']} overlap"
                )

            if first['member_id'] == second['member_id']:
                conflicts.append(
                    f"member {first['member_id']}: awardee/owner records "
                    f"{first['source']} {first['source_id']} and "
                    f"{second['source']} {second['source_id']} overlap across lots"
                )

            if first['property_id'] == second['property_id']:
                conflicts.append(
                    f"property {first['property_id']}: awardee/owner records "
                    f"{first['source']} {first['source_id']} and "
                    f"{second['source']} {second['source_id']} overlap"
                )

            if (
                first['property_id'] == second['property_id']
                and first['is_primary_contact']
                and second['is_primary_contact']
            ):
                conflicts.append(
                    f"property {first['property_id']}: converted primary-contact records "
                    f"{first['source']} {first['source_id']} and "
                    f"{second['source']} {second['source_id']} overlap"
                )

            if len(conflicts) >= 30:
                break
        if len(conflicts) >= 30:
            break

    if conflicts:
        raise RuntimeError(
            'Cannot consolidate owner records into Awardee assignments because '
            'some records conflict with the one-awardee/one-lot rule. No data was '
            'changed. Review these conflicts and correct the source records first: '
            + '; '.join(conflicts[:30])
        )

    # Re-label the existing assignments in place to preserve all foreign keys,
    # including occupant history and awardee-succession references.
    Assignment.objects.using(db).filter(relationship='OWNER').update(
        relationship='AWARDEE'
    )

    # Create AWARDEE assignments for ownership records that were previously
    # managed outside the assignment table and are not already represented.
    for candidate in candidates:
        if candidate['source'] != 'ownership':
            continue

        Assignment.objects.using(db).create(
            member_id=candidate['member_id'],
            property_id=candidate['property_id'],
            relationship='AWARDEE',
            is_primary_contact=False,
            start_date=candidate['start_date'],
            end_date=candidate['end_date'],
            notes=candidate['notes'],
        )


def restore_ownership_records(apps, schema_editor):
    """Recreate the former table if this consolidation migration is reversed."""
    db = schema_editor.connection.alias
    Assignment = apps.get_model('properties', 'MembershipAssignment')
    Ownership = apps.get_model('properties', 'PropertyOwnership')

    for assignment in Assignment.objects.using(db).filter(
        relationship='AWARDEE'
    ).iterator():
        Ownership.objects.using(db).create(
            property_id=assignment.property_id,
            member_id=assignment.member_id,
            start_date=assignment.start_date,
            end_date=assignment.end_date,
            notes=f'Restored from Awardee assignment #{assignment.pk} during migration reversal.',
        )


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0010_validate_effective_date_overlaps'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='membershipassignment',
            name='uniq_active_member_property',
        ),
        migrations.RemoveConstraint(
            model_name='membershipassignment',
            name='uniq_active_member_assignment',
        ),
        migrations.RunPython(
            merge_ownership_into_awardee,
            restore_ownership_records,
        ),
        migrations.AddConstraint(
            model_name='membershipassignment',
            constraint=models.UniqueConstraint(
                fields=('member', 'property'),
                condition=Q(end_date__isnull=True),
                name='uniq_active_member_property',
            ),
        ),
        migrations.DeleteModel(
            name='PropertyOwnership',
        ),
    ]
