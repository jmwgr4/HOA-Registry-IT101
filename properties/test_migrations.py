from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class PropertyDateMigrationTests(TransactionTestCase):

    migrate_from = [('properties', '0006_occupant_is_current_heir_and_more')]
    migrate_to = [('properties', '0007_property_dates_and_assignment_legacy_fields')]

    def test_year_only_values_are_preserved_without_fabricating_dates(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps

        Property = old_apps.get_model('properties', 'Property')
        property_obj = Property.objects.create(
            block_number='DATE',
            lot_number='001',
            year_first_occupied=2020,
            year_constructed=2019,
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        new_apps = executor.loader.project_state(self.migrate_to).apps

        migrated = new_apps.get_model('properties', 'Property').objects.get(
            pk=property_obj.pk
        )
        self.assertEqual(migrated.legacy_year_first_occupied, 2020)
        self.assertEqual(migrated.legacy_year_constructed, 2019)
        self.assertIsNone(migrated.year_first_occupied)
        self.assertIsNone(migrated.year_constructed)
