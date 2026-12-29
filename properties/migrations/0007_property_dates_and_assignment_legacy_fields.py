from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('properties', '0006_occupant_is_current_heir_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='property',
            old_name='year_first_occupied',
            new_name='legacy_year_first_occupied',
        ),
        migrations.RenameField(
            model_name='property',
            old_name='year_constructed',
            new_name='legacy_year_constructed',
        ),
        migrations.AddField(
            model_name='property',
            name='year_first_occupied',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='property',
            name='year_constructed',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='property',
            name='legacy_year_first_occupied',
            field=models.PositiveSmallIntegerField(
                blank=True,
                editable=False,
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name='property',
            name='legacy_year_constructed',
            field=models.PositiveSmallIntegerField(
                blank=True,
                editable=False,
                null=True,
            ),
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveField(
                    model_name='membershipassignment',
                    name='year_first_occupied',
                ),
                migrations.RemoveField(
                    model_name='membershipassignment',
                    name='year_constructed',
                ),
            ],
            database_operations=[],
        ),
    ]
