from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models

from .permission_codes import PERMISSION_CHOICES, NON_DELEGABLE_PERMISSIONS


class User(AbstractUser):
    ROLE_CHOICES = [
        ('PRESIDENT', 'President'),
        ('VICE_PRESIDENT', 'Vice President'),
        ('SECRETARY', 'Secretary'),
        ('TREASURER', 'Treasurer'),
        ('OFFICER', 'Other Officer'),
    ]

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='OFFICER',
    )

    @property
    def is_president(self):
        return self.role == 'PRESIDENT'


class UserPermissionOverride(models.Model):
    """Current per-user permission allow/deny decision with a reason."""
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        related_name='hoa_permission_overrides',
    )
    permission_code = models.CharField(max_length=100, choices=PERMISSION_CHOICES)
    allowed = models.BooleanField(
        default=True,
        help_text='Allow when checked; explicitly deny when unchecked.',
    )
    reason = models.TextField(
        help_text='Record why this exception is being granted or denied.'
    )
    granted_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.PROTECT,
        related_name='hoa_permission_overrides_granted',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['user__username', 'permission_code']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'permission_code'],
                name='unique_user_hoa_permission_override',
            )
        ]

    def clean(self):
        super().clean()
        if self.user_id and not self.user.is_staff:
            raise ValidationError({'user': 'Permission overrides can only be assigned to staff officer accounts.'})
        if self.user_id and self.user.role == 'PRESIDENT':
            raise ValidationError('Individual overrides cannot be applied to the President account.')
        if self.permission_code in NON_DELEGABLE_PERMISSIONS:
            raise ValidationError('Officer-account and President-only authority cannot be delegated.')
        if self.granted_by_id:
            from .permissions import has_hoa_permission
            if not has_hoa_permission(self.granted_by, 'accounts.manage_officer_permissions'):
                raise ValidationError({'granted_by': 'Only an authorized President or Vice President may manage permission overrides.'})
        if not (self.reason or '').strip():
            raise ValidationError({'reason': 'A reason is required for every permission override.'})

    def save(self, *args, **kwargs):
        # Model.save() does not call clean() by default. Enforce override
        # validation for every application-level write, not just Django Admin.
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        decision = 'Allow' if self.allowed else 'Deny'
        return f'{decision} {self.permission_code} for {self.user}'
