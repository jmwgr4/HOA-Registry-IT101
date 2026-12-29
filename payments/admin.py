from django.contrib import admin

from accounts.permissions import has_hoa_permission

from .models import Payment, PaymentAllocation, AccountLedgerEntry, FinancialAdjustment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'payer',
        'property',
        'amount',
        'payment_method',
        'payment_date',
        'status',
        'received_by',
    )

    search_fields = (
        'payer__first_name',
        'payer__last_name',
        'property__block_number',
        'property__lot_number',
        'reference_number',
    )

    list_filter = (
        'status',
        'payment_method',
        'payment_date',
    )

    readonly_fields = tuple(field.name for field in Payment._meta.fields)

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'payments.view_payment')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'payments.view_payment')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PaymentAllocation)
class PaymentAllocationAdmin(admin.ModelAdmin):

    list_display = (
        'payment',
        'assessment',
        'amount',
        'created_at',
    )

    search_fields = (
        'payment__payer__first_name',
        'payment__payer__last_name',
    )

    readonly_fields = tuple(field.name for field in PaymentAllocation._meta.fields)

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'payments.view_payment')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'payments.view_payment')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(AccountLedgerEntry)
class AccountLedgerEntryAdmin(admin.ModelAdmin):

    list_display = (
        'effective_date',
        'awardee',
        'property',
        'entry_type',
        'source_type',
        'amount',
    )

    list_filter = (
        'entry_type',
        'source_type',
        'effective_date',
    )

    search_fields = (
        'awardee__first_name',
        'awardee__last_name',
        'source_key',
    )

    readonly_fields = tuple(
        field.name
        for field in AccountLedgerEntry._meta.fields
    )

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'reports.view_reports')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'reports.view_reports')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FinancialAdjustment)
class FinancialAdjustmentAdmin(admin.ModelAdmin):

    list_display = (
        'effective_date',
        'awardee',
        'property',
        'kind',
        'entry_type',
        'amount',
        'status',
    )

    list_filter = (
        'kind',
        'entry_type',
        'status',
    )
    readonly_fields = tuple(field.name for field in FinancialAdjustment._meta.fields)

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'payments.manage_financial_adjustments')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'payments.manage_financial_adjustments')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
