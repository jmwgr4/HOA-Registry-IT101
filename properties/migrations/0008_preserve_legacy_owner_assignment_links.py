from django.db import migrations, models
from django.db.models import Q


def restore_legacy_owner_assignments(apps, schema_editor):
    """Undo 0007's older OWNER-to-AWARDEE relabeling where a migration marker exists."""
    db = schema_editor.connection.alias
    Assignment = apps.get_model('properties', 'MembershipAssignment')
    Ownership = apps.get_model('properties', 'PropertyOwnership')

    for ownership in Ownership.objects.using(db).filter(
        notes__startswith='Migrated from legacy Owner assignment #'
    ).only('notes'):
        try:
            assignment_id = int(ownership.notes.rsplit('#', 1)[1].rstrip('.'))
        except (IndexError, TypeError, ValueError):
            continue
        Assignment.objects.using(db).filter(pk=assignment_id).update(
            relationship='OWNER'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0007_household_heir_ownership_and_exact_dates'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='membershipassignment',
            name='uniq_active_member_property',
        ),
        migrations.RunPython(
            restore_legacy_owner_assignments,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name='membershipassignment',
            constraint=models.UniqueConstraint(
                condition=Q(('end_date__isnull', True)) & ~Q(('relationship', 'OWNER')),
                fields=('member', 'property'),
                name='uniq_active_member_property',
            ),
        ),
    ]
