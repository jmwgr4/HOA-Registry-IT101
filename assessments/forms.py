from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Prefetch
from django.utils import timezone

from .models import Assessment, AssessmentCategory
from properties.models import Property, MembershipAssignment


def member_full_name(member):
    return ' '.join(
        part.strip()
        for part in (
            member.first_name,
            member.middle_name,
            member.last_name,
            member.suffix,
        )
        if part and part.strip()
    )


class AssessmentPropertyChoiceField(forms.ModelChoiceField):
    """Display an assessment's accountable member before its lot reference."""

    def label_from_instance(self, obj):
        assignments = getattr(obj, 'active_awardee_assignments', None)

        if assignments is None:
            assignments = list(
                obj.member_assignments.filter(
                    relationship='AWARDEE',
                    start_date__lte=timezone.localdate(),
                    end_date__isnull=True,
                    member__status='ACTIVE',
                ).select_related('member')[:2]
            )

        if len(assignments) == 1:
            name = member_full_name(assignments[0].member)
        else:
            name = 'Awardee not uniquely identified'

        return (
            f'{name} - Block {obj.block_number}, Lot {obj.lot_number}'
        )


class AssessmentForm(forms.ModelForm):

    property = AssessmentPropertyChoiceField(
        queryset=Property.objects.none(),
        label='Member / Awardee Name',
        help_text=(
            'Select the member responsible for this assessment. '
            'The associated Block and Lot are shown for confirmation.'
        ),
    )

    class Meta:
        model = Assessment

        fields = [
            'property',
            'category',
            'description',
            'period_start',
            'period_end',
            'due_date',
        ]

        widgets = {
            'period_start': forms.DateInput(attrs={'type': 'date'}),
            'period_end': forms.DateInput(attrs={'type': 'date'}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        today = timezone.localdate()
        active_awardees = MembershipAssignment.objects.filter(
            relationship='AWARDEE',
            start_date__lte=today,
            end_date__isnull=True,
            member__status='ACTIVE',
        ).select_related('member')

        self.fields['property'].queryset = (
            Property.objects.filter(
                title_status='TITLED',
                member_assignments__in=active_awardees,
            )
            .prefetch_related(
                Prefetch(
                    'member_assignments',
                    queryset=active_awardees,
                    to_attr='active_awardee_assignments',
                )
            )
            .distinct()
            .order_by('block_number', 'lot_number')
        )

        self.fields['category'].queryset = (
            AssessmentCategory.objects.filter(is_active=True).order_by('name')
        )

        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})

    def clean(self):
        cleaned_data = super().clean()

        property_obj = cleaned_data.get('property')
        category = cleaned_data.get('category')
        period_start = cleaned_data.get('period_start')
        period_end = cleaned_data.get('period_end')

        if property_obj and category:
            from .policies import validate_assessment_rules

            try:
                validate_assessment_rules(
                    property_obj=property_obj,
                    category=category,
                    period_start=period_start,
                    period_end=period_end,
                    instance=self.instance,
                )
            except ValidationError as error:
                raise forms.ValidationError(error.messages)

        return cleaned_data
