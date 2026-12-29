from django.contrib import admin

from accounts.permissions import has_hoa_permission
from .models import Receipt


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):

    list_display = (
        'receipt_number',
        'payer_name',
        'property_description',
        'amount',
        'issue_date',
        'status',
    )

    search_fields = (
        'receipt_number',
        'payer_name',
        'property_description',
        'reference_number',
    )

    list_filter = (
        'status',
        'issue_date',
    )

    readonly_fields = tuple(
        field.name for field in Receipt._meta.fields
    )

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'receipts.view_receipt')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'receipts.view_receipt')

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
