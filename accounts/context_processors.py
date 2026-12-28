from .permission_codes import PERMISSION_LABELS
from .permissions import get_hoa_permission_codes


def hoa_permissions(request):
    """Expose effective permissions to templates for action/navigation visibility."""
    user = getattr(request, 'user', None)
    effective = get_hoa_permission_codes(user)
    nested = {}
    for code in PERMISSION_LABELS:
        app_label, codename = code.split('.', 1)
        nested.setdefault(app_label, {})[codename] = code in effective
    return {'hoa_permissions': nested}
