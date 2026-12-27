from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied

from .models import User, UserPermissionOverride
from .permissions import has_hoa_permission


class CustomUserAdmin(UserAdmin):
    list_display = UserAdmin.list_display + ('role',)
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email')}),
        ('Access', {'fields': ('is_active', 'is_staff', 'role')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'password1', 'password2', 'role', 'is_active', 'is_staff'),
        }),
    )
    filter_horizontal = ()

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        # A Vice President may manage officer accounts but cannot view or
        # modify the President account. Only the President can do that.
        if getattr(request.user, 'role', None) != 'PRESIDENT':
            queryset = queryset.exclude(role='PRESIDENT')
        return queryset

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if getattr(request.user, 'role', None) != 'PRESIDENT':
            role_field = form.base_fields.get('role')
            if role_field is not None:
                role_field.choices = [
                    choice for choice in role_field.choices
                    if choice[0] != 'PRESIDENT'
                ]
        return form

    def save_model(self, request, obj, form, change):
        if getattr(request.user, 'role', None) != 'PRESIDENT' and obj.role == 'PRESIDENT':
            raise PermissionDenied('Only the current President may assign the President role.')

        if change and obj.pk:
            previous = User.objects.get(pk=obj.pk)
            if previous.role == 'PRESIDENT' and getattr(request.user, 'role', None) != 'PRESIDENT':
                raise PermissionDenied('Only the President may modify the President account.')
            if (
                previous.role == 'PRESIDENT'
                and previous.is_active
                and previous.is_staff
                and (obj.role != 'PRESIDENT' or not obj.is_active or not obj.is_staff)
                and not User.objects.filter(
                    role='PRESIDENT', is_active=True, is_staff=True
                ).exclude(pk=obj.pk).exists()
            ):
                raise PermissionDenied('The last active President account cannot be deactivated or demoted.')

        super().save_model(request, obj, form, change)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'accounts.manage_officers')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'accounts.manage_officers')

    def has_add_permission(self, request):
        return has_hoa_permission(request.user, 'accounts.manage_officers')

    def has_change_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'accounts.manage_officers')

    def has_delete_permission(self, request, obj=None):
        # Officer accounts are deactivated, not physically deleted.
        return False


@admin.register(UserPermissionOverride)
class UserPermissionOverrideAdmin(admin.ModelAdmin):
    list_display = ('user', 'permission_code', 'allowed', 'granted_by', 'updated_at')
    list_filter = ('allowed', 'permission_code')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'reason')
    readonly_fields = ('granted_by', 'created_at', 'updated_at')

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'accounts.manage_officer_permissions')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'accounts.manage_officer_permissions')

    def has_add_permission(self, request):
        return has_hoa_permission(request.user, 'accounts.manage_officer_permissions')

    def has_change_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'accounts.manage_officer_permissions')

    def has_delete_permission(self, request, obj=None):
        # Revoke an override by recording an explicit deny decision with a
        # reason; do not erase the current permission decision from the UI.
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).exclude(user__role='PRESIDENT')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'user':
            kwargs['queryset'] = User.objects.filter(is_staff=True).exclude(role='PRESIDENT')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        # Keep the most recent authorizer attached to each grant/revocation.
        obj.granted_by = request.user
        obj.full_clean()
        super().save_model(request, obj, form, change)


admin.site.register(User, CustomUserAdmin)
