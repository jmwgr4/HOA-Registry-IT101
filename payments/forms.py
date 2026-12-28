
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from assessments.models import Assessment
from members.models import Member
from properties.models import MembershipAssignment

from .policies import validate_cash_payment


class PropertyAwareSelect(forms.Select):

    property_ids = {}

    def create_option(
        self,
        name,
        value,
        label,
        selected,
        index,
        subindex=None,
        attrs=None,
    ):
        option = super().create_option(
            name,
            value,
            label,
            selected,
            index,
            subindex=subindex,
            attrs=attrs,
        )
        property_id = self.property_ids.get(str(value))
        if property_id is not None:
            option['attrs']['data-property-id'] = str(property_id)
        return option


class PaymentForm(forms.Form):

    payer = forms.ModelChoiceField(
        queryset=Member.objects.none(),
        label='Awardee / Account Holder'
    )

    family_member_paying = forms.ModelChoiceField(
        queryset=MembershipAssignment.objects.none(),
        required=False,
        empty_label='Awardee is paying personally',
        label='Family Member Paying (Optional)',
        widget=PropertyAwareSelect,
    )

    assessment = forms.ModelChoiceField(
        queryset=Assessment.objects.none(),
        label='Assessment to Pay',
        widget=PropertyAwareSelect,
    )

    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal('0.01'),
        label='Full Payment Amount'
    )

    payment_date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(
            attrs={'type': 'date'}
        ),
        label='Payment Date'
    )

    reference_number = forms.CharField(
        max_length=100,
        required=False,
        label='Reference Number'
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={'rows': 3}
        ),
        label='Payment Notes'
    )

    def __init__(self, *args, **kwargs):

        # Important: initialize the form first.
        super().__init__(*args, **kwargs)

        today = timezone.localdate()

        # Get members who have a current awardee assignment.
        awardee_ids = MembershipAssignment.objects.filter(
            relationship__in=['AWARDEE', 'OWNER'],
            start_date__lte=today,
            end_date__isnull=True
        ).values_list(
            'member_id',
            flat=True
        ).distinct()

        self.fields['payer'].queryset = (
            Member.objects.filter(
                pk__in=awardee_ids,
                status='ACTIVE'
            ).order_by(
                'last_name',
                'first_name'
            )
        )

        # Only verified assessments for titled properties.
        assessment_qs = (
            Assessment.objects.filter(
                status='VERIFIED',
                property__title_status='TITLED'
            ).select_related(
                'property',
                'category'
            ).order_by('-due_date')
        )
        self.fields['assessment'].queryset = assessment_qs
        self.fields['assessment'].widget.property_ids = dict(
            (
                str(pk),
                property_id,
            )
            for pk, property_id in assessment_qs.values_list(
                'pk',
                'property_id',
            )
        )

        assignment_qs = MembershipAssignment.objects.filter(
            end_date__isnull=True,
            start_date__lte=today,
            member__status='ACTIVE',
        ).select_related('member', 'property')

        assessment_id = None
        if self.is_bound:
            assessment_id = self.data.get('assessment')
        elif self.initial.get('assessment'):
            assessment_id = self.initial['assessment']

        if assessment_id:
            property_id = (
                Assessment.objects.filter(pk=assessment_id)
                .values_list('property_id', flat=True)
                .first()
            )
            if property_id:
                assignment_qs = assignment_qs.filter(
                    property_id=property_id,
                )

        self.fields['family_member_paying'].queryset = assignment_qs.order_by(
            'property__block_number',
            'property__lot_number',
            'member__last_name',
            'member__first_name',
        )
        self.fields['family_member_paying'].widget.property_ids = dict(
            (
                str(pk),
                property_id,
            )
            for pk, property_id in assignment_qs.values_list(
                'pk',
                'property_id',
            )
        )

        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control'
            })

    def clean(self):

        cleaned_data = super().clean()

        payer = cleaned_data.get('payer')
        assessment = cleaned_data.get('assessment')
        amount = cleaned_data.get('amount')
        family_assignment = cleaned_data.get('family_member_paying')

        actual_payer = (
            family_assignment.member
            if family_assignment
            else payer
        )

        if payer and assessment and amount is not None:

            try:
                validate_cash_payment(
                    payer=payer,
                    assessment=assessment,
                    amount=amount,
                    actual_payer=actual_payer,
                )

            except ValidationError as error:
                raise forms.ValidationError(error.messages)

        return cleaned_data
