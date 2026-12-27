from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone
from django.db.models import Q


def migrate_legacy_assignment_relationships(apps, schema_editor):
    """Copy legacy Owner links into legal ownership without misclassifying awardees."""
    db = schema_editor.connection.alias
    Assignment = apps.get_model('properties', 'MembershipAssignment')
    Ownership = apps.get_model('properties', 'PropertyOwnership')

    owner_assignments = list(
        Assignment.objects.using(db)
        .filter(relationship='OWNER')
        .order_by('property_id', 'start_date', 'pk')
    )

    # Legal-owner uniqueness is checked independently of awardee uniqueness.
    # A legal owner may be different from the HOA awardee, and one person may
    # legally own one property while being awardee of another.
    active_owner_by_property = {}
    active_owner_by_member = {}
    for assignment in owner_assignments:
        if assignment.end_date is None:
            active_owner_by_property.setdefault(assignment.property_id, []).append(assignment.pk)
            active_owner_by_member.setdefault(assignment.member_id, []).append(assignment.pk)

    duplicate_owner_properties = {
        key: value for key, value in active_owner_by_property.items() if len(value) > 1
    }
    duplicate_owner_members = {
        key: value for key, value in active_owner_by_member.items() if len(value) > 1
    }

    active_awardee_by_property = {}
    active_awardee_by_member = {}
    for assignment in Assignment.objects.using(db).filter(
        relationship='AWARDEE', end_date__isnull=True
    ):
        active_awardee_by_property.setdefault(assignment.property_id, []).append(assignment.pk)
        active_awardee_by_member.setdefault(assignment.member_id, []).append(assignment.pk)

    duplicate_awardee_properties = {
        key: value for key, value in active_awardee_by_property.items() if len(value) > 1
    }
    duplicate_awardee_members = {
        key: value for key, value in active_awardee_by_member.items() if len(value) > 1
    }

    if (
        duplicate_owner_properties
        or duplicate_owner_members
        or duplicate_awardee_properties
        or duplicate_awardee_members
    ):
        raise RuntimeError(
            'Cannot apply properties.0007 because existing legal-owner or awardee '
            'records violate the one-current-owner / one-current-awardee rules. '
            'Resolve the duplicate records before migrating. '
            f'Legal-owner property conflicts: {duplicate_owner_properties}; '
            f'legal-owner member conflicts: {duplicate_owner_members}; '
            f'awardee property conflicts: {duplicate_awardee_properties}; '
            f'awardee member conflicts: {duplicate_awardee_members}.'
        )

    for assignment in owner_assignments:
        Ownership.objects.using(db).create(
            property_id=assignment.property_id,
            member_id=assignment.member_id,
            start_date=assignment.start_date,
            end_date=assignment.end_date,
            notes=f'Migrated from legacy Owner assignment #{assignment.pk}.',
        )
        # Keep the old assignment value as a legacy historical link. It is no
        # longer offered by forms/API; legal ownership is represented by the
        # PropertyOwnership record created above.

    # A representative assignment is not a separate relationship type.
    # Preserve the associated person as a household record.
    Assignment.objects.using(db).filter(
        relationship='REPRESENTATIVE'
    ).update(relationship='HOUSEHOLD')


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0006_membershipassignment_awardee_choice'),
    ]

    operations = [
        migrations.CreateModel(
            name='PropertyOwnership',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('start_date', models.DateField(default=django.utils.timezone.localdate)),
                ('end_date', models.DateField(blank=True, null=True)),
                ('notes', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('member', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='property_ownerships', to='members.member')),
                ('property', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='ownership_records', to='properties.property')),
            ],
            options={
                'ordering': ['property', '-start_date', '-created_at'],
            },
        ),
        migrations.AddField(
            model_name='property',
            name='date_first_occupied',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='property',
            name='date_constructed',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='occupant',
            name='is_current_heir',
            field=models.BooleanField(default=False, help_text='Identifies the household member recorded as the current heir.'),
        ),
        migrations.RunPython(
            migrate_legacy_assignment_relationships,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='membershipassignment',
            name='relationship',
            field=models.CharField(
                choices=[
                    ('AWARDEE', 'Awardee'),
                    ('CO_OWNER', 'Co-owner'),
                    ('HOUSEHOLD', 'Household Member'),
                    ('TENANT', 'Tenant / Resident'),
                ],
                default='AWARDEE',
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name='membershipassignment',
            constraint=models.UniqueConstraint(
                condition=Q(('end_date__isnull', True), ('relationship', 'AWARDEE')),
                fields=('member',),
                name='uniq_active_awardee_member',
            ),
        ),
        migrations.AddConstraint(
            model_name='membershipassignment',
            constraint=models.UniqueConstraint(
                condition=Q(('end_date__isnull', True), ('relationship', 'AWARDEE')),
                fields=('property',),
                name='uniq_active_awardee_property',
            ),
        ),
        migrations.AddConstraint(
            model_name='propertyownership',
            constraint=models.UniqueConstraint(
                condition=Q(('end_date__isnull', True)),
                fields=('property',),
                name='uniq_current_legal_owner_property',
            ),
        ),
        migrations.AddConstraint(
            model_name='propertyownership',
            constraint=models.UniqueConstraint(
                condition=Q(('end_date__isnull', True)),
                fields=('member',),
                name='uniq_current_owned_property_member',
            ),
        ),
        migrations.AddConstraint(
            model_name='occupant',
            constraint=models.UniqueConstraint(
                condition=Q(('end_date__isnull', True), ('is_current_heir', True)),
                fields=('assignment',),
                name='uniq_current_heir_per_assignment',
            ),
        ),
        migrations.AddConstraint(
            model_name='occupant',
            constraint=models.CheckConstraint(
                condition=Q(('is_current_heir', False), ('is_family_member', True), _connector='OR'),
                name='current_heir_must_be_family_member',
            ),
        ),
    ]
