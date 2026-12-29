from django.db import migrations, models
import django.db.models.deletion


def populate_actual_payer(apps, schema_editor):
    Payment = apps.get_model('payments', 'Payment')
    Payment.objects.filter(actual_payer__isnull=True).update(
        actual_payer=models.F('payer')
    )


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0003_financialadjustment_completed_by_and_more'),
        ('members', '__first__'),
    ]

    operations = [
        migrations.AddField(
            model_name='payment',
            name='actual_payer',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='payments_as_actual_payer',
                to='members.member',
            ),
        ),
        migrations.RunPython(populate_actual_payer, migrations.RunPython.noop),
    ]
