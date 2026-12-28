"""Central permission catalog and default HOA role grants."""

PERMISSION_LABELS = {
    'accounts.access_dashboard': 'Access the officer dashboard',
    'accounts.manage_officers': 'Create and manage officer accounts',
    'accounts.manage_officer_permissions': 'Grant or revoke individual officer permissions',
    'members.view_member': 'View member records',
    'members.add_member': 'Add member records',
    'members.change_member': 'Edit member records',
    'members.deactivate_member': 'Deactivate member records while preserving history',
    'properties.view_property': 'View the lot/property list',
    'properties.add_property': 'Add a lot/property to the list',
    'properties.change_property': 'Edit lot/property details',
    'properties.delete_property': 'Delete an unused lot/property',
    'properties.assign_lot': 'Assign an existing lot to a member',
    'properties.end_lot_assignment': 'End an existing lot assignment',
    'properties.manage_heir': 'Designate, remove, or replace a property current heir',
    'properties.manage_awardee_succession': 'Record awardee succession',
    'properties.view_occupants': 'View occupant records',
    'properties.manage_occupants': 'Add and edit occupant records',
    'assessments.view_assessment': 'View assessment records',
    'assessments.add_assessment_category':'Create assessment categories',
    'assessments.add_assessment': 'Create assessment records',
    'assessments.change_assessment': 'Edit pending or rejected assessments',
    'assessments.delete_assessment': 'Delete an unposted draft assessment',
    'assessments.verify_assessment': 'Verify or reject pending assessments',
    'assessments.cancel_assessment': 'Cancel an assessment with a recorded reason',
    'assessments.change_assessment_rate': 'Change assessment category rates',
    'payments.view_payment': 'View payment records',
    'payments.record_payment': 'Record a full cash payment',
    'payments.change_payment': 'Edit a payment record (not granted by default)',
    'payments.delete_payment': 'Delete a payment record (not granted by default)',
    'payments.manage_financial_adjustments': 'Manage financial adjustments and refunds',
    'receipts.view_receipt': 'View internal HOA receipts',
    'receipts.generate_receipt': 'Generate internal HOA receipts from confirmed payments',
    'reports.view_reports': 'View and export HOA reports',
    'reports.verify_financial_report': 'Verify financial ledger reports',
}

PERMISSION_CHOICES = tuple(
    (code, label) for code, label in PERMISSION_LABELS.items()
)


# President receives the complete operational permission set, subject to the
# audit safeguards described below: payments are immutable and assessed
# charges are cancelled rather than erased after posting.
PRESIDENT_PERMISSIONS = frozenset(
    set(PERMISSION_LABELS) - {
        # Member removal is a soft deactivation, not a physical delete.
        'members.delete_member',
        # Confirmed payment records are immutable; use adjustments/refunds.
        'payments.change_payment',
        'payments.delete_payment',
    }
)

# The Vice President receives the President's operational permissions,
# except assessment creation and deletion, which remain President-only.
VICE_PRESIDENT_PERMISSIONS = frozenset(
    PRESIDENT_PERMISSIONS - {
        'assessments.add_assessment',
        'assessments.delete_assessment',
        'assessments.add_assessment_category',
        'properties.manage_heir',

        'accounts.manage_officers',
        'accounts.manage_officer_permissions',
    }
)

SECRETARY_PERMISSIONS = frozenset({
    'accounts.access_dashboard',
    'members.view_member',
    'members.add_member',
    'properties.view_property',
    'properties.add_property',
})

TREASURER_PERMISSIONS = frozenset({
    'accounts.access_dashboard',
    'members.view_member',
    'properties.view_property',
    'assessments.view_assessment',
    'payments.view_payment',
    'payments.record_payment',
    'receipts.view_receipt',
    'receipts.generate_receipt',
    # Broad report access is intentionally withheld by default: the current
    # report permission exposes both financial and operational/member reports.
    # Grant it individually only if the HOA approves Treasurer report access.
})

ROLE_PERMISSION_MAP = {
    'PRESIDENT': PRESIDENT_PERMISSIONS,
    'VICE_PRESIDENT': VICE_PRESIDENT_PERMISSIONS,
    'SECRETARY': SECRETARY_PERMISSIONS,
    'TREASURER': TREASURER_PERMISSIONS,
    # Existing accounts remain OFFICER and intentionally receive no elevated
    # access until the President assigns a role or an individual override.
    'OFFICER': frozenset({'accounts.access_dashboard'}),
}

# These permissions must never be delegable through an individual override.
# This prevents an officer from granting themselves control over governance.
NON_DELEGABLE_PERMISSIONS = frozenset({
    # Governance and President-only assessment actions cannot be granted
    # through an individual officer override.
    'accounts.manage_officers',
    'accounts.manage_officer_permissions',
    'assessments.add_assessment',
    'assessments.delete_assessment',
    'assessments.add_assessment_category',
    # Payment records are immutable after confirmation.
    'payments.change_payment',
    'payments.delete_payment',

})
