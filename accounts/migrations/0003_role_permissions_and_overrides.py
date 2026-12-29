from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


PERMISSION_CHOICES = [
    ('accounts.access_dashboard', 'Access the officer dashboard'),
    ('accounts.manage_officers', 'Create and manage officer accounts'),
    ('accounts.manage_officer_permissions', 'Grant or revoke individual officer permissions'),
    ('members.view_member', 'View member records'),
    ('members.add_member', 'Add member records'),
    ('members.change_member', 'Edit member records'),
    ('members.deactivate_member', 'Deactivate member records while preserving history'),
    ('properties.view_property', 'View the lot/property list'),
    ('properties.add_property', 'Add a lot/property to the list'),
    ('properties.change_property', 'Edit lot/property details'),
    ('properties.delete_property', 'Delete an unused lot/property'),
    ('properties.assign_lot', 'Assign an existing lot to a member'),
    ('properties.end_lot_assignment', 'End an existing lot assignment'),
    ('properties.manage_awardee_succession', 'Record awardee succession'),
    ('properties.view_occupants', 'View occupant records'),
    ('properties.manage_occupants', 'Add and edit occupant records'),
    ('assessments.view_assessment', 'View assessment records'),
    ('assessments.add_assessment', 'Create assessment records'),
    ('assessments.change_assessment', 'Edit pending or rejected assessments'),
    ('assessments.delete_assessment', 'Delete an unposted draft assessment'),
    ('assessments.verify_assessment', 'Verify or reject pending assessments'),
    ('assessments.cancel_assessment', 'Cancel an assessment with a recorded reason'),
    ('assessments.change_assessment_rate', 'Change assessment category rates'),
    ('payments.view_payment', 'View payment records'),
    ('payments.record_payment', 'Record a full cash payment'),
    ('payments.change_payment', 'Edit a payment record (not granted by default)'),
    ('payments.delete_payment', 'Delete a payment record (not granted by default)'),
    ('payments.manage_financial_adjustments', 'Manage financial adjustments and refunds'),
    ('receipts.view_receipt', 'View internal HOA receipts'),
    ('receipts.generate_receipt', 'Generate internal HOA receipts from confirmed payments'),
    ('reports.view_reports', 'View and export HOA reports'),
    ('reports.verify_financial_report', 'Verify financial ledger reports'),
]


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0002_user_role'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='role',
            field=models.CharField(
                choices=[
                    ('PRESIDENT', 'President'),
                    ('VICE_PRESIDENT', 'Vice President'),
                    ('SECRETARY', 'Secretary'),
                    ('TREASURER', 'Treasurer'),
                    ('OFFICER', 'Other Officer'),
                ],
                default='OFFICER',
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name='UserPermissionOverride',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('permission_code', models.CharField(choices=PERMISSION_CHOICES, max_length=100)),
                ('allowed', models.BooleanField(default=True, help_text='Allow when checked; explicitly deny when unchecked.')),
                ('reason', models.TextField(help_text='Record why this exception is being granted or denied.')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('granted_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='hoa_permission_overrides_granted', to=settings.AUTH_USER_MODEL)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='hoa_permission_overrides', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['user__username', 'permission_code']},
        ),
        migrations.AddConstraint(
            model_name='userpermissionoverride',
            constraint=models.UniqueConstraint(fields=('user', 'permission_code'), name='unique_user_hoa_permission_override'),
        ),
    ]
