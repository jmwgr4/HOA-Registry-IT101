from datetime import date

from django.db import migrations


def periods_overlap(first_start, first_end, second_start, second_end):
    first_end = first_end or date.max
    second_end = second_end or date.max
    return first_start <= second_end and second_start <= first_end


def validate_effective_date_overlaps(apps, schema_editor):
    db = schema_editor.connection.alias
    Assignment = apps.get_model('properties', 'MembershipAssignment')
    Ownership = apps.get_model('properties', 'PropertyOwnership')

    conflicts = []
    assignments = list(
        Assignment.objects.using(db)
        .exclude(relationship='OWNER')
        .order_by('member_id', 'start_date', 'pk')
        .values('id', 'member_id', 'property_id', 'relationship', 'start_date', 'end_date')
    )
    by_member = {}
    for item in assignments:
        by_member.setdefault(item['member_id'], []).append(item)
    for member_id, records in by_member.items():
        for index, first in enumerate(records):
            for second in records[index + 1:]:
                if periods_overlap(
                    first['start_date'], first['end_date'],
                    second['start_date'], second['end_date'],
                ):
                    conflicts.append(
                        f"member {member_id}: assignments {first['id']} and {second['id']} overlap"
                    )
                    if len(conflicts) >= 25:
                        break
            if len(conflicts) >= 25:
                break
        if len(conflicts) >= 25:
            break

    awardees = [item for item in assignments if item['relationship'] == 'AWARDEE']
    by_property = {}
    for item in awardees:
        by_property.setdefault(item['property_id'], []).append(item)
    for property_id, records in by_property.items():
        for index, first in enumerate(records):
            for second in records[index + 1:]:
                if periods_overlap(
                    first['start_date'], first['end_date'],
                    second['start_date'], second['end_date'],
                ):
                    conflicts.append(
                        f"property {property_id}: awardee assignments {first['id']} and {second['id']} overlap"
                    )
                    if len(conflicts) >= 25:
                        break
            if len(conflicts) >= 25:
                break
        if len(conflicts) >= 25:
            break

    ownerships = list(
        Ownership.objects.using(db)
        .order_by('member_id', 'start_date', 'pk')
        .values('id', 'member_id', 'property_id', 'start_date', 'end_date')
    )
    for grouping_field, label in (('member_id', 'legal owner'), ('property_id', 'property')):
        grouped = {}
        for item in ownerships:
            grouped.setdefault(item[grouping_field], []).append(item)
        for group_id, records in grouped.items():
            for index, first in enumerate(records):
                for second in records[index + 1:]:
                    if periods_overlap(
                        first['start_date'], first['end_date'],
                        second['start_date'], second['end_date'],
                    ):
                        conflicts.append(
                            f"{label} {group_id}: legal ownership records {first['id']} and {second['id']} overlap"
                        )
                        if len(conflicts) >= 25:
                            break
                if len(conflicts) >= 25:
                    break
            if len(conflicts) >= 25:
                break
        if len(conflicts) >= 25:
            break

    Occupant = apps.get_model('properties', 'Occupant')
    occupants = list(
        Occupant.objects.using(db)
        .filter(is_current_heir=True)
        .order_by('assignment_id', 'start_date', 'pk')
        .values('id', 'assignment_id', 'start_date', 'end_date')
    )
    by_assignment = {}
    for item in occupants:
        by_assignment.setdefault(item['assignment_id'], []).append(item)
    for assignment_id, records in by_assignment.items():
        for index, first in enumerate(records):
            for second in records[index + 1:]:
                if periods_overlap(
                    first['start_date'], first['end_date'],
                    second['start_date'], second['end_date'],
                ):
                    conflicts.append(
                        f"assignment {assignment_id}: current-heir records {first['id']} and {second['id']} overlap"
                    )
                    if len(conflicts) >= 25:
                        break
            if len(conflicts) >= 25:
                break
        if len(conflicts) >= 25:
            break

    by_primary_property = {}
    for item in Assignment.objects.using(db).filter(
        is_primary_contact=True
    ).exclude(relationship='OWNER').order_by('property_id', 'start_date', 'pk').values(
        'id', 'property_id', 'start_date', 'end_date'
    ):
        by_primary_property.setdefault(item['property_id'], []).append(item)
    for property_id, records in by_primary_property.items():
        for index, first in enumerate(records):
            for second in records[index + 1:]:
                if periods_overlap(
                    first['start_date'], first['end_date'],
                    second['start_date'], second['end_date'],
                ):
                    conflicts.append(
                        f"property {property_id}: primary-contact assignments {first['id']} and {second['id']} overlap"
                    )
                    if len(conflicts) >= 25:
                        break
            if len(conflicts) >= 25:
                break
        if len(conflicts) >= 25:
            break

    if conflicts:
        raise RuntimeError(
            'Effective-date conflicts were found. Review the existing assignment/ownership history; '
            'no records have been modified. First conflicts: ' + '; '.join(conflicts)
        )


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0009_unique_active_member_assignment'),
    ]

    operations = [
        migrations.RunPython(
            validate_effective_date_overlaps,
            migrations.RunPython.noop,
        ),
    ]
