from django.contrib import admin

from accounts.permissions import has_hoa_permission
from .models import Property, MembershipAssignment, Occupant


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('id', 'block_number', 'lot_number', 'occupancy_status', 'created_at')
    # Legacy location columns remain in the database for compatibility,
    # but the HOA property registry is identified by Block and Lot only.
    exclude = (
        'address_house_number',
        'address_street',
        'address_purok',
        'address_barangay',
        'address_city',
        'address_postal_code',
        'year_first_occupied',
        'year_constructed',
    )
    search_fields = ('block_number', 'lot_number')
    list_filter = ('occupancy_status',)

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'properties.view_property') or has_hoa_permission(request.user, 'properties.add_property')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'properties.view_property')

    def has_add_permission(self, request):
        return has_hoa_permission(request.user, 'properties.add_property')

    def has_change_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'properties.change_property')

    def has_delete_permission(self, request, obj=None):
        # Use the guarded API/view workflow for deletion of unused lots.
        return False


@admin.register(MembershipAssignment)
class MembershipAssignmentAdmin(admin.ModelAdmin):
    list_display = ('member', 'property', 'relationship', 'is_primary_contact', 'start_date', 'end_date')
    search_fields = ('member__first_name', 'member__last_name', 'property__block_number', 'property__lot_number')
    list_filter = ('relationship', 'is_primary_contact')

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'properties.view_property')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'properties.view_property')

    def has_add_permission(self, request):
        # Create assignments through the validated assignment workflow/API.
        return False

    def has_change_permission(self, request, obj=None):
        # Assignment history is changed through the end/succession workflows.
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Occupant)
class OccupantAdmin(admin.ModelAdmin):
    list_display = ('first_name', 'last_name', 'assignment', 'relationship_to_awardee', 'is_family_member', 'is_current_heir', 'can_pay_dues', 'end_date')
    search_fields = ('first_name', 'last_name', 'contact_number', 'assignment__member__first_name', 'assignment__member__last_name', 'assignment__property__block_number', 'assignment__property__lot_number')
    list_filter = ('is_family_member', 'can_pay_dues', 'is_actual_occupant')

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'properties.view_occupants') or has_hoa_permission(request.user, 'properties.manage_occupants')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'properties.view_occupants')

    def has_add_permission(self, request):
        # Use the validated occupant API rather than raw admin model writes.
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
