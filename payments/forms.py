from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from assessments.models import Assessment
from members.models import Member
from properties.models import Occupant, MembershipAssignment

from .models import Payment
from .policies import validate_cash_payment


class PaymentForm(forms.Form):

    payer = forms.ModelChoiceField(
        queryset=Member.objects.none(),
        label='Account Holder / Awardee',
    )

    paid_by_type = forms.ChoiceField(
        choices=Payment.PAID_BY_TYPE_CHOICES,
        initial='AWARDEE',
        label='Payment Made By',
        help_text=(
            'Choose whether the awardee is paying personally or a current '
            'household member / representative is paying.'
        ),
    )

    paid_by_occupant = forms.ModelChoiceField(
        queryset=Occupant.objects.none(),
        required=False,
        empty_label='Select a current household member',
        label='Household Member (if applicable)',
        help_text=(
            'Required only when Representative is selected. Current household '
            'members may pay on behalf of the awardee. Other occupants must have '
            'Can Pay HOA Dues enabled.'
        ),
    )

    assessment = forms.ModelChoiceField(
        queryset=Assessment.objects.none(),
        label='Assessment to Pay',
    )

    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal('0.01'),
        label='Full Payment Amount',
    )

    payment_date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='Payment Date',
    )

    reference_number = forms.CharField(
        max_length=100,
        required=False,
        label='Reference Number',
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Payment Notes',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()

        awardee_ids = MembershipAssignment.objects.filter(
            relationship='AWARDEE',
            start_date__lte=today,
            member__status='ACTIVE',
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=today),
        ).values_list('member_id', flat=True).distinct()

        self.fields['payer'].queryset = Member.objects.filter(
            pk__in=awardee_ids,
            status='ACTIVE',
        ).order_by('last_name', 'first_name')

        # The assessment remains attached to its property for ledger history.
        # Assessment.__str__ displays the accountable member and lot reference.
        self.fields['assessment'].queryset = (
            Assessment.objects.filter(
                status='VERIFIED',
                property__title_status='TITLED',
            ).select_related(
                'property', 'category'
            ).order_by('-due_date')
        )

        # Current household/family members are valid payment representatives.
        # Other occupants may represent the awardee only when explicitly allowed.
        representatives = Occupant.objects.filter(
            Q(is_family_member=True) | Q(can_pay_dues=True),
            start_date__lte=today,
            assignment__start_date__lte=today,
            assignment__relationship='AWARDEE',
            assignment__member__status='ACTIVE',
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=today),
        ).filter(
            Q(assignment__end_date__isnull=True) | Q(assignment__end_date__gte=today),
        )

        selected_payer_id = self.data.get('payer') if self.is_bound else None
        try:
            selected_payer_id = int(selected_payer_id) if selected_payer_id else None
        except (TypeError, ValueError):
            selected_payer_id = None

        if selected_payer_id is not None:
            representatives = representatives.filter(
                assignment__member_id=selected_payer_id
            )

        self.fields['paid_by_occupant'].queryset = representatives.select_related(
            'assignment',
            'assignment__member',
            'assignment__property',
        ).order_by('last_name', 'first_name')

        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})

    def clean(self):
        cleaned_data = super().clean()

        payer = cleaned_data.get('payer')
        assessment = cleaned_data.get('assessment')
        amount = cleaned_data.get('amount')
        occupant = cleaned_data.get('paid_by_occupant')
        paid_by_type = cleaned_data.get('paid_by_type')
        payment_date = cleaned_data.get('payment_date')

        if payer and assessment and amount is not None and payment_date:
            try:
                validate_cash_payment(
                    payer=payer,
                    assessment=assessment,
                    amount=amount,
                    paid_by_occupant=occupant,
                    paid_by_type=paid_by_type,
                    payment_date=payment_date,
                )
            except ValidationError as error:
                raise forms.ValidationError(error.messages)

        return cleaned_data
