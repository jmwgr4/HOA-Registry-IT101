from decimal import Decimal

from django.db import migrations


def initialize_fixed_categories(apps, schema_editor):
    AssessmentCategory = apps.get_model('assessments', 'AssessmentCategory')

    registration, _ = AssessmentCategory.objects.get_or_create(
        code='registration-fee',
        defaults={
            'name': 'Registration Fee',
            'description': 'One-time property registration fee',
            'default_amount': Decimal('100.00'),
            'frequency': 'ONE_TIME',
            'is_active': True,
        },
    )
    registration.name = 'Registration Fee'
    registration.description = 'One-time property registration fee'
    registration.default_amount = Decimal('100.00')
    registration.frequency = 'ONE_TIME'
    registration.is_active = True
    registration.save(update_fields=[
        'name',
        'description',
        'default_amount',
        'frequency',
        'is_active',
    ])

    monthly = AssessmentCategory.objects.filter(code='monthly-fee').first()
    legacy_monthly = AssessmentCategory.objects.filter(code='monthly-dues').first()

    if monthly is None and legacy_monthly is not None:
        monthly = legacy_monthly
        monthly.code = 'monthly-fee'
    elif monthly is None:
        monthly = AssessmentCategory(code='monthly-fee')
    elif legacy_monthly is not None and legacy_monthly.pk != monthly.pk:
        legacy_monthly.code = f'legacy-monthly-dues-{legacy_monthly.pk}'
        legacy_monthly.name = 'Monthly Dues (Legacy)'
        legacy_monthly.is_active = False
        legacy_monthly.save(update_fields=['code', 'name', 'is_active'])

    monthly.name = 'Monthly Fee'
    monthly.description = 'Monthly association fee'
    monthly.default_amount = Decimal('200.00')
    monthly.frequency = 'MONTHLY'
    monthly.is_active = True
    monthly.save()


def reverse_fixed_categories(apps, schema_editor):
    # Preserve the category records and historical assessment data.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('assessments', '0003_alter_assessment_status'),
    ]

    operations = [
        migrations.RunPython(
            initialize_fixed_categories,
            reverse_fixed_categories,
        ),
    ]
