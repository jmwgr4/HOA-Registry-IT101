from django.contrib.admin import AdminSite

from .permissions import has_hoa_permission


class HOAAdminSite(AdminSite):
    site_header = 'HOA Management Administration'
    site_title = 'HOA Administration'
    index_title = 'Officer and Permission Administration'

    def has_permission(self, request):
        return (
            super().has_permission(request)
            and has_hoa_permission(request.user, 'accounts.manage_officers')
        )
