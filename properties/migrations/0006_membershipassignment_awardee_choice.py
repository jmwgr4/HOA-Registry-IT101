from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0005_remove_property_address_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='membershipassignment',
            name='relationship',
            field=models.CharField(
                choices=[
                    ('AWARDEE', 'Awardee'),
                    ('OWNER', 'Owner'),
                    ('CO_OWNER', 'Co-owner'),
                    ('HOUSEHOLD', 'Household Member'),
                    ('TENANT', 'Tenant / Resident'),
                    ('REPRESENTATIVE', 'Authorized Representative'),
                ],
                default='OWNER',
                max_length=20,
            ),
        ),
    ]
