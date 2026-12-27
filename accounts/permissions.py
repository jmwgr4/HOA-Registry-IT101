from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from .permission_codes import ( NON_DELEGABLE_PERMISSIONS, ROLE_PERMISSION_MAP,)




def get_hoa_permission_codes(user):
    """Return the effective HOA permissions for an active staff user."""
    if not (
        user
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_active', False)
        and getattr(user, 'is_staff', False)
    ):
        return frozenset()

    # Django's is_superuser flag must not silently override HOA job-role
    # restrictions. Business permissions always come from the assigned HOA
    # role plus an approved individual override. A technical operator who
    # needs emergency access must be assigned an explicit, approved role.
    role = getattr(user, 'role', 'OFFICER')
    permissions = set(ROLE_PERMISSION_MAP.get(role, ()))

    # The President is the final authority and cannot be restricted by an
    # individual override. The model/admin also prevent President overrides.
    if role == 'PRESIDENT':
        return frozenset(permissions)

    # Individual allow/deny overrides are intentionally evaluated after the
    # role baseline. An explicit deny can remove a role-granted permission.
    if getattr(user, 'pk', None):
        from .models import UserPermissionOverride
        overrides = UserPermissionOverride.objects.filter( user_id=user.pk).values_list('permission_code', 'allowed')
        
        for code, allowed in overrides:
            if allowed:
                permissions.add(code)
            else:
                permissions.discard(code)

    permissions.difference_update(NON_DELEGABLE_PERMISSIONS)

    return frozenset(permissions)


def has_hoa_permission(user, permission_code):
    return permission_code in get_hoa_permission_codes(user)


def require_hoa_permission(user, permission_code):
    if not has_hoa_permission(user, permission_code):
        raise PermissionDenied('You do not have permission to perform this action.')


def hoa_permission_required(permission_code):
    """Protect a server-rendered view with a named HOA permission."""
    def decorator(view_func):
        @login_required(login_url='login')
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            require_hoa_permission(request.user, permission_code)
            return view_func(request, *args, **kwargs)
        return wrapped
    return decorator


class IsStaffUser(BasePermission):
    """Authentication/portal-access check only; use HasHOAPermission for data."""
    message = 'You are not authorized to access this resource.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.is_staff
        )


class IsPresident(BasePermission):
    message = 'Only the HOA President may perform this operation.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.is_staff
            and getattr(user, 'role', None) == 'PRESIDENT'
        )


class HasHOAPermission(BasePermission):
    """Resolve the required permission from a ViewSet action or view attribute."""
    message = 'You do not have permission to perform this action.'

    def has_permission(self, request, view):
        permission_code = getattr(view, 'required_permission', None)
        permission_map = getattr(view, 'permission_map', {}) or {}
        action = getattr(view, 'action', None)
        if action in permission_map:
            permission_code = permission_map[action]
        if not permission_code:
            return False
        if isinstance(permission_code, (tuple, list, set, frozenset)):
            return all(has_hoa_permission(request.user, code) for code in permission_code)
        return has_hoa_permission(request.user, permission_code)


class CanViewReports(BasePermission):
    message = 'You do not have permission to view HOA reports.'

    def has_permission(self, request, view):
        return has_hoa_permission(request.user, 'reports.view_reports')


class CanVerifyFinancialReport(BasePermission):
    message = 'You do not have permission to verify financial reports.'

    def has_permission(self, request, view):
        return has_hoa_permission(request.user, 'reports.verify_financial_report')
