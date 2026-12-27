from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.utils import timezone

from accounts.permissions import has_hoa_permission

from .models import (
    Assessment,
    AssessmentCategory,
    AssessmentRateHistory,
)

from .policies import ALLOWED_ASSESSMENT_CATEGORIES, normalize_category_code


# ==========================================
# ASSESSMENT CATEGORY FORM
# ==========================================

class AssessmentCategoryAdminForm(forms.ModelForm):

    rate_effective_date = forms.DateField(
        required=False,
        label='Rate Effective Date',
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date'}),
        help_text='Required when changing the default amount.'
    )

    rate_change_reason = forms.CharField(
        required=False,
        label='Reason for Rate Change',
        widget=forms.Textarea(attrs={'rows': 3}),
        help_text='Explain the authorization or reason for changing the rate.'
    )

    class Meta:
        model = AssessmentCategory

        fields = [
            'code',
            'name',
            'description',
            'default_amount',
            'frequency',
            'is_active',
            'rate_effective_date',
            'rate_change_reason',
        ]

    def clean_code(self):

        code = normalize_category_code(
            self.cleaned_data.get('code', '')
        )

        if code not in ALLOWED_ASSESSMENT_CATEGORIES:
            raise forms.ValidationError(
                'Only Registration Fee and Monthly Dues '
                'are currently approved categories.'
            )

        return code

    def clean(self):

        cleaned_data = super().clean()

        code = cleaned_data.get('code')

        if not code and self.instance and self.instance.pk:
            code = self.instance.code

        frequency = cleaned_data.get('frequency')

        expected_frequency = ALLOWED_ASSESSMENT_CATEGORIES.get(code)

        if (
            expected_frequency
            and frequency
            and frequency != expected_frequency
        ):
            self.add_error(
                'frequency',
                'The frequency does not match the approved category type.'
            )

        # Require audit information when the rate changes.
        if self.instance and self.instance.pk:

            old_amount = self.instance.default_amount
            new_amount = cleaned_data.get(
                'default_amount',
                old_amount
            )

            if old_amount != new_amount:

                effective_date = cleaned_data.get(
                    'rate_effective_date'
                )

                reason = cleaned_data.get(
                    'rate_change_reason',
                    ''
                ).strip()

                if not effective_date:
                    self.add_error(
                        'rate_effective_date',
                        'An effective date is required for a rate change.'
                    )

                elif effective_date != timezone.localdate():
                    self.add_error(
                        'rate_effective_date',
                        'Rate changes must currently take effect today.'
                    )

                if not reason:
                    self.add_error(
                        'rate_change_reason',
                        'A reason is required for every rate change.'
                    )

        return cleaned_data


# ==========================================
# ASSESSMENT CATEGORY ADMIN
# ==========================================

@admin.register(AssessmentCategory)
class AssessmentCategoryAdmin(admin.ModelAdmin):

    form = AssessmentCategoryAdminForm

    list_display = (
        'code',
        'name',
        'default_amount',
        'frequency',
        'is_active',
    )

    search_fields = (
        'code',
        'name',
        'description',
    )

    list_filter = (
        'frequency',
        'is_active',
    )

    fieldsets = (
        (
            'Category Information',
            {
                'fields': (
                    'code',
                    'name',
                    'description',
                    'frequency',
                    'is_active',
                )
            }
        ),
        (
            'Assessment Rate',
            {
                'fields': (
                    'default_amount',
                    'rate_effective_date',
                    'rate_change_reason',
                )
            }
        ),
        (
            'Record Information',
            {
                'fields': (
                    'created_at',
                    'updated_at',
                )
            }
        ),
    )

    def get_readonly_fields(self, request, obj=None):

        readonly = [
            'created_at',
            'updated_at',
        ]

        # The category code is used by assessment validation.
        # Keep it fixed after the category has been created.
        if obj:
            readonly.append('code')

        return tuple(readonly)

    def has_module_permission(self, request):

        return has_hoa_permission(
            request.user,
            'assessments.view_assessment'
        )

    def has_view_permission(self, request, obj=None):

        return has_hoa_permission(
            request.user,
            'assessments.view_assessment'
        )

    def has_add_permission(self, request):

        return has_hoa_permission(
            request.user,
            'assessments.add_assessment'
        )

    def has_change_permission(self, request, obj=None):

        return has_hoa_permission(
            request.user,
            'assessments.change_assessment_rate'
        )

    def has_delete_permission(self, request, obj=None):

        if not has_hoa_permission(
            request.user,
            'assessments.delete_assessment'
        ):
            return False

        # Allow the bulk-delete action to appear.
        # delete_queryset() below still protects referenced categories.
        if obj is None:
            return True

        # Never remove a category referenced by an assessment
        # or a rate-history record.
        if obj.assessments.exists():
            return False

        if obj.rate_history.exists():
            return False

        return True

    def save_model(self, request, obj, form, change):

        with transaction.atomic():

            if change:

                previous = (
                    AssessmentCategory.objects
                    .select_for_update()
                    .get(pk=obj.pk)
                )

                if previous.default_amount != obj.default_amount:

                    history = AssessmentRateHistory(
                        category=obj,
                        previous_amount=previous.default_amount,
                        new_amount=obj.default_amount,
                        effective_date=form.cleaned_data[
                            'rate_effective_date'
                        ],
                        reason=form.cleaned_data[
                            'rate_change_reason'
                        ].strip(),
                        changed_by=request.user,
                    )

                    history.full_clean()
                    history.save()

            super().save_model(
                request,
                obj,
                form,
                change
            )

    def delete_queryset(self, request, queryset):

        deletable_ids = []
        protected_count = 0

        for category in queryset:

            has_assessments = category.assessments.exists()
            has_history = category.rate_history.exists()

            if has_assessments or has_history:
                protected_count += 1
            else:
                deletable_ids.append(category.pk)

        if deletable_ids:

            AssessmentCategory.objects.filter(
                pk__in=deletable_ids
            ).delete()

        if protected_count:

            self.message_user(
                request,
                (
                    f'{protected_count} category record(s) were retained '
                    'because they have assessment or rate-history records.'
                ),
                level=messages.WARNING
            )


# ==========================================
# ASSESSMENT ADMIN
# ==========================================

@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'responsible_member_display',
        'property_reference',
        'category',
        'amount',
        'due_date',
        'status',
        'created_at',
    )

    search_fields = (
        'property__block_number',
        'property__lot_number',
        'property__member_assignments__member__first_name',
        'property__member_assignments__member__last_name',
        'category__name',
        'description',
    )

    @admin.display(description='Member / Awardee')
    def responsible_member_display(self, obj):
        return obj.responsible_member or 'Unassigned'

    @admin.display(description='Property Reference')
    def property_reference(self, obj):
        return f'Block {obj.property.block_number} - Lot {obj.property.lot_number}'

    list_filter = (
        'status',
        'category',
        'due_date',
    )

    readonly_fields = tuple(
        field.name
        for field in Assessment._meta.fields
    )

    def has_module_permission(self, request):

        return has_hoa_permission(
            request.user,
            'assessments.view_assessment'
        )

    def has_view_permission(self, request, obj=None):

        return has_hoa_permission(
            request.user,
            'assessments.view_assessment'
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ==========================================
# ASSESSMENT RATE HISTORY ADMIN
# ==========================================

@admin.register(AssessmentRateHistory)
class AssessmentRateHistoryAdmin(admin.ModelAdmin):

    list_display = (
        'category',
        'previous_amount',
        'new_amount',
        'effective_date',
        'changed_by',
    )

    list_filter = (
        'category',
        'effective_date',
    )

    readonly_fields = tuple(
        field.name
        for field in AssessmentRateHistory._meta.fields
    )

    def has_module_permission(self, request):

        return has_hoa_permission(
            request.user,
            'assessments.view_assessment'
        )

    def has_view_permission(self, request, obj=None):

        return has_hoa_permission(
            request.user,
            'assessments.view_assessment'
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False