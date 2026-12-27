from django.contrib import admin

from accounts.permissions import has_hoa_permission

from .models import (Assessment, AssessmentCategory, AssessmentRateHistory,)


@admin.register(AssessmentCategory)
class AssessmentCategoryAdmin(admin.ModelAdmin):

    list_display = ( 'code', 'name', 'default_amount', 'frequency', 'is_active',)

    search_fields = ( 'code', 'name',)

    list_filter = ( 'frequency', 'is_active',)

    def has_module_permission(self, request):
        return has_hoa_permission( request.user, 'assessments.view_assessment')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission( request.user, 'assessments.view_assessment')

    def has_add_permission(self, request):
        return has_hoa_permission( request.user,'assessments.add_assessment_category')

    def has_change_permission(self, request, obj=None):
        # Category rates must be changed through the audited rate-change process.
        return False

    def has_delete_permission(self, request, obj=None):
        # Categories are retained to preserve financial history.
        return False


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):

    list_display = ('id','property','category', 'amount', 'due_date','status', 'created_at',)

    search_fields = (
        'property__block_number',
        'property__lot_number',
        'category__name',
        'description',
    )

    list_filter = (
        'status',
        'category',
        'due_date',
    )

    readonly_fields = tuple(field.name for field in Assessment._meta.fields)

    def has_module_permission(self, request):
        return has_hoa_permission(request.user, 'assessments.view_assessment')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'assessments.view_assessment')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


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
        return has_hoa_permission(request.user, 'assessments.view_assessment')

    def has_view_permission(self, request, obj=None):
        return has_hoa_permission(request.user, 'assessments.view_assessment')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False