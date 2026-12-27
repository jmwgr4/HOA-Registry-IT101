from django.db import migrations, models


def classify_legacy_payment_payers(apps, schema_editor):
    Payment = apps.get_model('payments', 'Payment')

    for payment in Payment.objects.all().only(
        'pk', 'paid_by_occupant_id', 'paid_by_relationship'
    ).iterator():
        relationship = (payment.paid_by_relationship or '').strip().lower()
        if payment.paid_by_occupant_id or relationship not in ('', 'awardee'):
            Payment.objects.filter(pk=payment.pk).update(
                paid_by_type='REPRESENTATIVE'
            )


def reverse_classification(apps, schema_editor):
    # Keep the explicit historical type when reversing the schema migration.
    # No attempt is made to erase representative information.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0003_financialadjustment_completed_by_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='payment',
            name='paid_by_type',
            field=models.CharField(
                choices=[
                    ('AWARDEE', 'Awardee'),
                    ('REPRESENTATIVE', 'Representative'),
                ],
                default='AWARDEE',
                max_length=20,
            ),
        ),
        migrations.RunPython(
            classify_legacy_payment_payers,
            reverse_classification,
        ),
        migrations.AlterField(
            model_name='accountledgerentry',
            name='source_type',
            field=models.CharField(
                choices=[
                    ('OPENING_BALANCE', 'Opening Balance'),
                    ('ASSESSMENT', 'Assessment'),
                    ('PAYMENT', 'Payment Collection'),
                    ('ADJUSTMENT', 'Financial Adjustment'),
                    ('REFUND', 'Refund'),
                    ('CANCELLATION', 'Assessment Cancellation'),
                    ('SUCCESSION_TRANSFER', 'Inherited Balance Transfer'),
                ],
                max_length=25,
            ),
        ),
    ]
