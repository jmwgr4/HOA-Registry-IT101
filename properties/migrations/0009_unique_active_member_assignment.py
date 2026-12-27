from django.db import migrations, models
from django.db.models import Q
from django.db.models import Count


def validate_active_member_assignments(apps, schema_editor):
    db = schema_editor.connection.alias
    Assignment = apps.get_model('properties', 'MembershipAssignment')
    conflicts = list(
        Assignment.objects.using(db)
        .filter(end_date__isnull=True)
        .exclude(relationship='OWNER')
        .values('member_id')
        .annotate(total=Count('pk'))
        .filter(total__gt=1)
        .order_by('member_id')[:25]
    )
    if conflicts:
        details = ', '.join(
            f"member {item['member_id']} ({item['total']} active assignments)"
            for item in conflicts
        )
        raise RuntimeError(
            'Cannot enforce one active property assignment per member. '
            'Resolve these existing conflicts first: ' + details
        )


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0008_preserve_legacy_owner_assignment_links'),
    ]

    operations = [
        migrations.RunPython(
            validate_active_member_assignments,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name='membershipassignment',
            constraint=models.UniqueConstraint(
                condition=Q(('end_date__isnull', True)) & ~Q(('relationship', 'OWNER')),
                fields=('member',),
                name='uniq_active_member_assignment',
            ),
        ),
    ]
