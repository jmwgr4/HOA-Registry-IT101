from django.contrib import admin

from accounts.permissions import has_hoa_permission
from .models import Member


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ('id', 'first_name', 'last_name', 'contact_number', 'status', 'created_at')
    search_fields = ('first_name', 'last_name', 'contact_number', 'email')
    list_filter = ('status',)

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'members.view_member') or has_hoa_permission(request.user, 'members.add_member')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'members.view_member')

    def has_add_permission(self, request):
        return has_hoa_permission(request.user, 'members.add_member')

    def has_change_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'members.change_member')

    def has_delete_permission(self, request, obj=None):
        # Member history is preserved through deactivation in the HOA views.
        return False
