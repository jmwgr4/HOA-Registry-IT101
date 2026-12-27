from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.permissions import has_hoa_permission
from payments.ledger_services import transfer_succession_assessment_balances
from properties.models import AwardeeSuccession


class Command(BaseCommand):
    help = (
        'Preview inherited unpaid assessment balances for recorded successions. '
        'Use --apply with an authorized --recorded-by username to post paired ledger transfers.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Actually post transfers. Without this flag, the command is read-only.',
        )
        parser.add_argument(
            '--recorded-by',
            help='Username of the active President authorized to record the backfill.',
        )

    def handle(self, *args, **options):
        apply_changes = options['apply']
        actor = None

        if apply_changes:
            username = options.get('recorded_by')
            if not username:
                raise CommandError('--recorded-by is required when using --apply.')

            User = get_user_model()
            try:
                actor = User.objects.get(username=username, is_active=True)
            except User.DoesNotExist as exc:
                raise CommandError('The specified active user does not exist.') from exc

            if not has_hoa_permission(actor, 'properties.manage_awardee_succession'):
                raise CommandError(
                    'The selected user is not authorized to record awardee succession transfers.'
                )

        successions = AwardeeSuccession.objects.select_related(
            'property',
            'previous_assignment__member',
            'successor_assignment__member',
        ).order_by('effective_date', 'pk')

        reviewed = 0
        total = 0
        errors = []
        simulated_balances = {} if not apply_changes else None

        def process_successions():
            nonlocal reviewed, total

            for succession in successions:
                label = (
                    f'Succession #{succession.pk}: '
                    f'Block {succession.property.block_number}, Lot {succession.property.lot_number} '
                    f'| {succession.previous_assignment.member} -> '
                    f'{succession.successor_assignment.member}'
                )

                try:
                    results = transfer_succession_assessment_balances(
                        succession,
                        recorded_by=actor,
                        apply=apply_changes,
                        simulated_balances=simulated_balances,
                    )

                    if not results:
                        self.stdout.write(
                            f'{label}: no outstanding verified assessment balances.'
                        )
                        reviewed += 1
                        continue

                    self.stdout.write(self.style.WARNING(label))
                    for item in results:
                        amount = item['amount']
                        if item['status'] in ('would transfer', 'transferred'):
                            total += amount
                        self.stdout.write(
                            f"  Assessment #{item['assessment_id']}: PHP {amount:,.2f} "
                            f"({item['status']})"
                        )
                    reviewed += 1

                except Exception as exc:
                    errors.append(f'{label}: {exc}')
                    self.stderr.write(self.style.ERROR(errors[-1]))

        if apply_changes:
            # A failure in any historical succession rolls back every transfer
            # attempted by this command invocation.
            with transaction.atomic():
                process_successions()
                if errors:
                    raise CommandError(
                        f'{len(errors)} succession record(s) need manual review. '
                        'All transfers from this apply run were rolled back.'
                    )
        else:
            process_successions()

        if errors:
            raise CommandError(
                f'{len(errors)} succession record(s) need manual review. '
                'No database changes were made by this dry run.'
            )

        action = 'Applied' if apply_changes else 'Previewed'
        self.stdout.write(self.style.SUCCESS(
            f'{action} {reviewed} succession record(s); '
            f'transfer amount reviewed: PHP {total:,.2f}.'
        ))
        if not apply_changes:
            self.stdout.write(
                'Dry run only: no ledger entries were created. '
                'Use --apply --recorded-by <President username> after reviewing the output.'
            )
