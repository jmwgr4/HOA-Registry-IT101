# Awardee and Owner Are the Same Person

## HOA rule

For this HOA system, **Awardee and Owner mean the same person**. There is no separate legal-owner record. The `MembershipAssignment` row with `relationship='AWARDEE'` is the authoritative ownership and awardee record for the lot.

A member cannot have overlapping AWARDEE/owner assignments to different lots, and a lot cannot have overlapping AWARDEE assignments to different members. A household/resident assignment on another property does not by itself make that person an owner of that property and does not prevent them from being the AWARDEE/Owner of one lot. Duplicate member/property assignment periods remain prohibited. Household members and the designated Current Heir are `Occupant` records attached to the awardee assignment; they do not become additional owners merely because they are household members or heirs.

## Application changes

- Removed `PropertyOwnership` from runtime models, forms, serializers, admin, views, and report generation.
- Removed the separate Actual Legal Property Owner fields from the Property form.
- Property detail, API output, completed forms, and Property Register now display the AWARDEE assignment as `Awardee / Owner`.
- Assignment validation now limits the one-lot ownership rule to overlapping `AWARDEE` assignments. Household/resident assignments on other properties do not count as ownership.
- Succession keeps the previous AWARDEE assignment as history and creates the successor's AWARDEE assignment. It also checks future-dated overlapping assignments before changing the owner.

## Database migration

Migration `properties.0011_awardee_is_the_owner`:

1. Removes the old partial unique constraints that excluded legacy `OWNER` assignment rows.
2. Checks the legacy `OWNER` assignment rows and `PropertyOwnership` history against existing AWARDEE assignments.
3. Changes legacy `OWNER` assignment rows to `AWARDEE` in place, preserving assignment IDs and their occupant/succession references.
4. Creates AWARDEE assignments for historical `PropertyOwnership` rows that have no corresponding assignment.
5. Stops before changing any records if overlapping or conflicting owner/awardee identities are found.
6. Reinstates the duplicate member/property constraint, retains the one-AWARDEE-per-member and one-AWARDEE-per-property constraints, and removes the blanket one-assignment-per-member constraint.
7. Drops the redundant `PropertyOwnership` table.

The migration does not guess whether an awardee or a separate owner record is correct when they identify different members for overlapping periods. Resolve the source records with the HOA before retrying the migration.

## Before migrating

Back up `db.sqlite3`. Then run:

```bash
python manage.py migrate properties
python manage.py makemigrations --check --dry-run
python manage.py check
python manage.py test properties reports payments
python manage.py test
```

If migration `0011` stops with conflict details, keep the database backup, review the member/property/assignment IDs shown in the error, reconcile the correct AWARDEE history, and rerun the migration. Do not manually drop the ownership table or bypass the precheck.


## Assignment distinction

The one-lot ownership rule applies to `relationship='AWARDEE'` only. A household or resident relationship on another property is not a second ownership. The application still prevents duplicate overlapping assignment records for the same member and property, and it still enforces one awardee per property. Awardee succession is blocked when the proposed heir already has an overlapping AWARDEE/owner record on another lot, but a household relationship elsewhere does not block succession.
