from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db.models import Q, Sum

from assessments.models import Assessment
from payments.ledger_services import get_awardee_for_date
from payments.models import (
    AccountLedgerEntry,
    FinancialAdjustment,
    Payment,
    PaymentAllocation,
)
from properties.models import MembershipAssignment


ZERO = Decimal('0.00')


class Command(BaseCommand):
    help = (
        'Read-only audit of HOA financial ledger consistency, including '
        'assessment reversals, payment attribution, and succession transfers.'
    )

    def handle(self, *args, **options):
        issues = {'ERROR': [], 'WARNING': [], 'REVIEW': []}
        counts = {
            'assessments': 0,
            'payments': 0,
            'adjustments': 0,
            'succession_transfers': 0,
            'ledger_entries': 0,
        }

        def report(level, message):
            issues[level].append(message)
            output = f'{level}: {message}'
            if level == 'ERROR':
                self.stderr.write(self.style.ERROR(output))
            elif level == 'WARNING':
                self.stdout.write(self.style.WARNING(output))
            else:
                self.stdout.write(self.style.NOTICE(output))

        # --------------------------------------------------
        # 1. Assessment charges and cancellation reversals
        # --------------------------------------------------
        self.stdout.write('\nAuditing assessments...')

        for assessment in Assessment.objects.select_related(
            'property', 'category'
        ).iterator():
            counts['assessments'] += 1

            charge = AccountLedgerEntry.objects.filter(
                source_key=f'ASSESSMENT:{assessment.pk}:CHARGE'
            ).first()
            cancellation = AccountLedgerEntry.objects.filter(
                source_key=f'ASSESSMENT:{assessment.pk}:CANCELLATION'
            ).first()

            if assessment.status == 'VERIFIED':
                if not charge:
                    report(
                        'WARNING',
                        f'Verified assessment {assessment.pk} has no ledger charge.',
                    )
                    continue

                if charge.entry_type != 'DEBIT':
                    report('ERROR', f'Assessment {assessment.pk} charge is not a DEBIT.')
                if charge.source_type != 'ASSESSMENT':
                    report('ERROR', f'Assessment {assessment.pk} has an incorrect charge source type.')
                if charge.amount != assessment.amount:
                    report('ERROR', f'Assessment {assessment.pk} amount differs from its ledger charge.')
                if charge.assessment_id != assessment.pk:
                    report('ERROR', f'Assessment {assessment.pk} charge references the wrong assessment.')
                if charge.property_id != assessment.property_id:
                    report('ERROR', f'Assessment {assessment.pk} charge references the wrong property.')
                if charge.category_id != assessment.category_id:
                    report('ERROR', f'Assessment {assessment.pk} charge references the wrong category.')
                if cancellation:
                    report('ERROR', f'Verified assessment {assessment.pk} has a cancellation reversal.')

                assignments = MembershipAssignment.objects.filter(
                    property_id=assessment.property_id,
                    relationship='AWARDEE',
                    start_date__lte=charge.effective_date,
                ).filter(
                    Q(end_date__isnull=True)
                    | Q(end_date__gte=charge.effective_date)
                )
                if assignments.count() != 1:
                    report(
                        'REVIEW',
                        f'Assessment {assessment.pk}: could not uniquely identify '
                        'the awardee on the charge date.',
                    )
                elif assignments.first().member_id != charge.awardee_id:
                    report(
                        'ERROR',
                        f'Assessment {assessment.pk} charge is assigned to the wrong '
                        'historical awardee.',
                    )

            elif assessment.status in ['CANCELLED', 'VOID']:
                if not charge:
                    if cancellation:
                        report(
                            'ERROR',
                            f'Assessment {assessment.pk} has a cancellation reversal '
                            'but no original charge.',
                        )
                    elif assessment.verified_at:
                        report(
                            'WARNING',
                            f'Assessment {assessment.pk} was verified but has no '
                            'original charge before cancellation.',
                        )
                    # An assessment cancelled before verification legitimately
                    # has no charge and no reversal.
                elif not cancellation:
                    report(
                        'ERROR',
                        f'Cancelled assessment {assessment.pk} has a charge but no reversal.',
                    )
                else:
                    if charge.entry_type != 'DEBIT':
                        report('ERROR', f'Assessment {assessment.pk} original charge is not a DEBIT.')
                    if cancellation.entry_type != 'CREDIT':
                        report('ERROR', f'Assessment {assessment.pk} reversal is not a CREDIT.')
                    if cancellation.source_type != 'CANCELLATION':
                        report('ERROR', f'Assessment {assessment.pk} reversal has an incorrect source type.')
                    if charge.amount != cancellation.amount:
                        report('ERROR', f'Assessment {assessment.pk} reversal does not match the original charge.')
                    if charge.awardee_id != cancellation.awardee_id:
                        report('ERROR', f'Assessment {assessment.pk} charge and reversal have different awardees.')
                    if charge.property_id != cancellation.property_id:
                        report('ERROR', f'Assessment {assessment.pk} charge and reversal have different properties.')

            elif assessment.status in ['PENDING', 'REJECTED']:
                if charge or cancellation:
                    report(
                        'ERROR',
                        f'{assessment.status.title()} assessment {assessment.pk} '
                        'has ledger charge or cancellation entries.',
                    )

        # --------------------------------------------------
        # 2. Confirmed payments and heir attribution
        # --------------------------------------------------
        self.stdout.write('\nAuditing payments...')

        for payment in Payment.objects.select_related(
            'payer', 'property'
        ).iterator():
            counts['payments'] += 1

            if payment.status == 'VOID':
                report(
                    'REVIEW',
                    f'Payment {payment.pk} is VOID. Confirm the corresponding '
                    'reversal/refund history before changing it.',
                )
                continue
            if payment.status != 'CONFIRMED':
                continue

            allocations = list(
                PaymentAllocation.objects.filter(payment=payment).select_related(
                    'assessment', 'assessment__property'
                )
            )
            if len(allocations) != 1:
                report(
                    'ERROR' if not allocations else 'REVIEW',
                    f'Confirmed payment {payment.pk} has {len(allocations)} allocations; '
                    'current rules require exactly one.',
                )
                continue

            allocation = allocations[0]
            assessment = allocation.assessment
            if allocation.amount != payment.amount:
                report('ERROR', f'Payment {payment.pk} allocation amount differs from payment amount.')
            if assessment.status != 'VERIFIED':
                report('ERROR', f'Payment {payment.pk} is allocated to a non-verified assessment.')
            if payment.property_id != assessment.property_id:
                report('ERROR', f'Payment {payment.pk} property differs from its assessment property.')

            entry = AccountLedgerEntry.objects.filter(
                source_key=f'PAYMENT:{payment.pk}:ALLOCATION:{allocation.pk}'
            ).first()
            if not entry:
                report('WARNING', f'Confirmed payment {payment.pk} has no ledger collection entry.')
                continue

            if entry.entry_type != 'CREDIT':
                report('ERROR', f'Payment {payment.pk} ledger collection is not a CREDIT.')
            if entry.source_type != 'PAYMENT':
                report('ERROR', f'Payment {payment.pk} ledger collection has an incorrect source type.')
            if entry.amount != allocation.amount:
                report('ERROR', f'Payment {payment.pk} ledger amount differs from its allocation.')
            if entry.payment_id != payment.pk:
                report('ERROR', f'Payment {payment.pk} ledger entry references the wrong payment.')
            if entry.awardee_id != payment.payer_id:
                report('ERROR', f'Payment {payment.pk} is credited to a different account holder than its payer.')

            try:
                current_awardee = get_awardee_for_date(
                    payment.property,
                    payment.payment_date,
                )
                if current_awardee.pk != payment.payer_id:
                    report(
                        'ERROR',
                        f'Payment {payment.pk} payer was not the awardee on the payment date.',
                    )
            except Exception as error:
                report('REVIEW', f'Payment {payment.pk}: could not resolve awardee on payment date ({error}).')

            original_charge = AccountLedgerEntry.objects.filter(
                source_key=f'ASSESSMENT:{assessment.pk}:CHARGE'
            ).first()
            if original_charge and original_charge.awardee_id != entry.awardee_id:
                incoming = AccountLedgerEntry.objects.filter(
                    assessment=assessment,
                    awardee=entry.awardee,
                    source_type='SUCCESSION_TRANSFER',
                    entry_type='DEBIT',
                    effective_date__lte=payment.payment_date,
                ).first()
                outgoing = AccountLedgerEntry.objects.filter(
                    assessment=assessment,
                    awardee=original_charge.awardee,
                    source_type='SUCCESSION_TRANSFER',
                    entry_type='CREDIT',
                    effective_date__lte=payment.payment_date,
                ).first()
                if not incoming or not outgoing:
                    report(
                        'ERROR',
                        f'Payment {payment.pk} belongs to a successor account but '
                        'the paired inherited-balance transfer is missing.',
                    )

        # --------------------------------------------------
        # 3. Financial adjustments
        # --------------------------------------------------
        self.stdout.write('\nAuditing financial adjustments...')

        for adjustment in FinancialAdjustment.objects.all().iterator():
            counts['adjustments'] += 1
            entry = AccountLedgerEntry.objects.filter(adjustment=adjustment).first()

            expects_entry = (
                adjustment.status in ['APPROVED', 'COMPLETED']
                and adjustment.kind != 'REFUND'
            ) or (
                adjustment.status == 'COMPLETED'
                and adjustment.kind == 'REFUND'
            )

            if expects_entry and not entry:
                report('WARNING', f'Adjustment {adjustment.pk} is approved/completed but has no ledger entry.')
                continue
            if not expects_entry and entry:
                report('ERROR', f'Adjustment {adjustment.pk} has a ledger entry while status is {adjustment.status}.')
                continue
            if not entry:
                continue

            if entry.amount != adjustment.amount:
                report('ERROR', f'Adjustment {adjustment.pk} ledger amount differs from adjustment amount.')
            if entry.entry_type != adjustment.entry_type:
                report('ERROR', f'Adjustment {adjustment.pk} ledger direction differs from adjustment.')
            if entry.awardee_id != adjustment.awardee_id:
                report('ERROR', f'Adjustment {adjustment.pk} ledger awardee differs from adjustment.')
            if entry.property_id != adjustment.property_id:
                report('ERROR', f'Adjustment {adjustment.pk} ledger property differs from adjustment.')
            if adjustment.kind == 'REFUND':
                if entry.source_type != 'REFUND':
                    report('ERROR', f'Refund adjustment {adjustment.pk} has an incorrect source type.')
                if entry.entry_type != 'DEBIT':
                    report('ERROR', f'Refund adjustment {adjustment.pk} must be a DEBIT.')

        # --------------------------------------------------
        # 4. Paired succession transfers
        # --------------------------------------------------
        self.stdout.write('\nAuditing succession transfers...')
        transfer_entries = AccountLedgerEntry.objects.filter(
            source_type='SUCCESSION_TRANSFER'
        ).order_by('pk')

        for entry in transfer_entries:
            counts['succession_transfers'] += 1
            if entry.source_key.endswith(':OUT'):
                counterpart_key = entry.source_key[:-4] + ':IN'
                expected_type = 'DEBIT'
            elif entry.source_key.endswith(':IN'):
                counterpart_key = entry.source_key[:-3] + ':OUT'
                expected_type = 'CREDIT'
            else:
                report('ERROR', f'Succession transfer entry {entry.pk} has an invalid source key.')
                continue

            counterpart = AccountLedgerEntry.objects.filter(
                source_key=counterpart_key
            ).first()
            if not counterpart:
                report('ERROR', f'Succession transfer entry {entry.pk} has no paired entry.')
                continue

            if counterpart.source_type != 'SUCCESSION_TRANSFER':
                report('ERROR', f'Succession transfer entry {entry.pk} has a non-transfer counterpart.')
            if counterpart.entry_type != expected_type:
                report('ERROR', f'Succession transfer entry {entry.pk} has an incorrectly directed counterpart.')
            if counterpart.amount != entry.amount:
                report('ERROR', f'Succession transfer entry {entry.pk} does not balance with its counterpart.')
            if counterpart.assessment_id != entry.assessment_id:
                report('ERROR', f'Succession transfer entry {entry.pk} counterpart references a different assessment.')
            if counterpart.property_id != entry.property_id:
                report('ERROR', f'Succession transfer entry {entry.pk} counterpart references a different property.')
            if counterpart.category_id != entry.category_id:
                report('ERROR', f'Succession transfer entry {entry.pk} counterpart references a different category.')
            if counterpart.effective_date != entry.effective_date:
                report('ERROR', f'Succession transfer entry {entry.pk} counterpart has a different effective date.')
            if counterpart.awardee_id == entry.awardee_id:
                report('ERROR', f'Succession transfer entry {entry.pk} transfers to the same awardee account.')

        # --------------------------------------------------
        # 5. Totals and summary
        # --------------------------------------------------
        self.stdout.write('\nCalculating ledger totals...')
        counts['ledger_entries'] = AccountLedgerEntry.objects.count()
        debit_total = AccountLedgerEntry.objects.filter(
            entry_type='DEBIT'
        ).aggregate(total=Sum('amount'))['total'] or ZERO
        credit_total = AccountLedgerEntry.objects.filter(
            entry_type='CREDIT'
        ).aggregate(total=Sum('amount'))['total'] or ZERO
        net_balance = debit_total - credit_total

        self.stdout.write('\n' + '=' * 52)
        self.stdout.write('HOA FINANCIAL LEDGER AUDIT')
        self.stdout.write('=' * 52)
        for label, value in counts.items():
            self.stdout.write(f'{label.replace("_", " ").title()}: {value}')
        self.stdout.write('-' * 52)
        self.stdout.write(f'Debit total:  {debit_total}')
        self.stdout.write(f'Credit total: {credit_total}')
        self.stdout.write(f'Net balance:  {net_balance}')
        self.stdout.write('-' * 52)
        for level in ['ERROR', 'WARNING', 'REVIEW']:
            self.stdout.write(f'{level}: {len(issues[level])}')
        self.stdout.write('=' * 52)

        if issues['ERROR']:
            self.stdout.write(self.style.ERROR(
                'AUDIT RESULT: ISSUES FOUND. Do not apply automated ledger backfill.'
            ))
        elif issues['WARNING'] or issues['REVIEW']:
            self.stdout.write(self.style.WARNING(
                'AUDIT RESULT: REVIEW REQUIRED before considering the ledger finalized.'
            ))
        else:
            self.stdout.write(self.style.SUCCESS(
                'AUDIT RESULT: NO INCONSISTENCIES DETECTED.'
            ))

        self.stdout.write('\nThis command is READ-ONLY. No database records were changed.')
