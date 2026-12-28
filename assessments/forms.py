

from django import forms
from django.core.exceptions import ValidationError

from .models import Assessment, AssessmentCategory
from properties.models import MembershipAssignment, Property


class AwardeePropertyChoiceField(forms.ModelChoiceField):

    def label_from_instance(self, obj):
        assignment = (
            MembershipAssignment.objects.filter(
                property=obj,
                relationship__in=['AWARDEE', 'OWNER'],
                end_date__isnull=True,
            )
            .select_related('member')
            .first()
        )
        awardee_name = (
            f'{assignment.member.first_name} {assignment.member.last_name}'
            if assignment
            else 'No current Awardee'
        )
        return (
            f'{awardee_name} - Block {obj.block_number} - Lot {obj.lot_number}'
        )


class AssessmentForm(forms.ModelForm):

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
            'period_start': forms.DateInput(
                attrs={'type': 'date'}
            ),
            'period_end': forms.DateInput(
                attrs={'type': 'date'}
            ),
            'due_date': forms.DateInput(
                attrs={'type': 'date'}
            ),
            'description': forms.Textarea(
                attrs={'rows': 4}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['property'] = AwardeePropertyChoiceField(
            queryset=Property.objects.all().order_by(
                'block_number',
                'lot_number',
            ),
            label='Awardee Name',
        )

        self.fields['category'].queryset = (
            AssessmentCategory.objects.filter(
                is_active=True
            ).order_by('name')
        )

        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control'
            })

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
