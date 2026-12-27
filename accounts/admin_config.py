from django.contrib.admin.apps import AdminConfig


class HOAAdminConfig(AdminConfig):
    default_site = 'accounts.admin_site.HOAAdminSite'
