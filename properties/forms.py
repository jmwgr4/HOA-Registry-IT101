from django import forms
from django.utils import timezone

from .models import Property, MembershipAssignment, Occupant
from .services import AWARDEE_RELATIONSHIPS
from members.models import Member


PRIMARY_ASSIGNMENT_RELATIONSHIPS = [
    ('AWARDEE', 'Awardee'),
    ('CO_OWNER', 'Conjugal Co-Owner'),
    ('HOUSEHOLD', 'Household Member'),
    ('TENANT', 'Tenant / Resident'),
]


class PropertyForm(forms.ModelForm):

    class Meta:

        model = Property

        fields = [
            'block_number',
            'lot_number',

            # Property location address
            'address_house_number',
            'address_street',
            'address_purok',
            'address_barangay',
            'address_city',
            'address_postal_code',

            'occupancy_status',
            'title_status',
            'title_date',
            'structure_type',
            'year_first_occupied',
            'year_constructed',
            'number_of_families',
            'notes',
        ]

        labels = {
            'block_number': 'Block Number',
            'lot_number': 'Lot Number',

            'address_house_number': 'House / Unit Number',
            'address_street': 'Street',
            'address_purok': 'Purok / Sitio',
            'address_barangay': 'Barangay',
            'address_city': 'City / Municipality',
            'address_postal_code': 'Postal Code',

        }

        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3}),

            'title_date': forms.DateInput(
                attrs={
                    'type': 'date',
                    'class': 'form-control'
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control'
            })

    def clean_block_number(self):

        block = self.cleaned_data['block_number'].strip()

        return block.upper()

    def clean_lot_number(self):

        lot = self.cleaned_data['lot_number'].strip()

        return lot.upper()


class MembershipAssignmentForm(forms.ModelForm):

    class Meta:

        model = MembershipAssignment

        fields = [
            'member',
            'relationship',
            'is_primary_contact',
            'start_date',
            'notes',
        ]

        widgets = {
            'start_date': forms.DateInput(
                attrs={'type': 'date'}
            ),

            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, property_obj=None, **kwargs):

        super().__init__(*args, **kwargs)

        self.property_obj = property_obj or (
            self.instance.property if self.instance and self.instance.pk else None
        )

        # Keep only the four core assignment relationships (never HEIR).
        # Preserve a legacy choice if editing an existing OWNER/REPRESENTATIVE record.
        choices = list(PRIMARY_ASSIGNMENT_RELATIONSHIPS)
        existing_rel = getattr(self.instance, 'relationship', None)
        if self.instance and self.instance.pk and existing_rel:
            choice_codes = {code for code, _ in choices}
            if existing_rel not in choice_codes:
                all_choices = dict(MembershipAssignment.RELATIONSHIP_CHOICES)
                if existing_rel in all_choices:
                    choices.append((existing_rel, all_choices[existing_rel]))
        self.fields['relationship'].choices = choices

        member_qs = Member.objects.filter(
            status='ACTIVE'
        ).order_by('last_name', 'first_name')
        if self.instance and self.instance.pk and self.instance.member_id:
            member_qs = Member.objects.filter(
                pk=self.instance.member_id
            ) | member_qs
            member_qs = member_qs.distinct().order_by('last_name', 'first_name')
            self.fields['member'].disabled = True
        self.fields['member'].queryset = member_qs

        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control'
            })

    def clean(self):

        cleaned_data = super().clean()

        member = cleaned_data.get('member') or (
            self.instance.member if self.instance and self.instance.pk else None
        )
        relationship = cleaned_data.get('relationship')
        is_primary = cleaned_data.get('is_primary_contact')
        instance_pk = self.instance.pk if self.instance and self.instance.pk else None

        if self.instance and self.instance.pk and self.instance.end_date is not None:
            raise forms.ValidationError(
                'Historical or ended assignments cannot be edited.'
            )

        if self.property_obj and member:
            existing_assignment = MembershipAssignment.objects.filter(
                member=member,
                property=self.property_obj,
                end_date__isnull=True
            )
            if instance_pk:
                existing_assignment = existing_assignment.exclude(pk=instance_pk)

            if existing_assignment.exists():
                self.add_error(
                    'member',
                    'This member is already assigned to this property.'
                )

        if self.property_obj and relationship in AWARDEE_RELATIONSHIPS:
            existing_awardee = MembershipAssignment.objects.filter(
                property=self.property_obj,
                relationship__in=AWARDEE_RELATIONSHIPS,
                end_date__isnull=True,
            )
            if instance_pk:
                existing_awardee = existing_awardee.exclude(pk=instance_pk)
            if existing_awardee.exists():
                self.add_error(
                    'relationship',
                    'This property already has an active Awardee assignment.'
                )

            if member:
                member_other_awardee = MembershipAssignment.objects.filter(
                    member=member,
                    relationship__in=AWARDEE_RELATIONSHIPS,
                    end_date__isnull=True,
                )
                if instance_pk:
                    member_other_awardee = member_other_awardee.exclude(pk=instance_pk)
                if member_other_awardee.exists():
                    self.add_error(
                        'relationship',
                        'This member is already an active Awardee of another property.'
                    )

        if self.property_obj and is_primary:
            existing_primary = MembershipAssignment.objects.filter(
                property=self.property_obj,
                end_date__isnull=True,
                is_primary_contact=True
            )
            if instance_pk:
                existing_primary = existing_primary.exclude(pk=instance_pk)

            if existing_primary.exists():
                self.add_error(
                    'is_primary_contact',
                    'This property already has an active primary contact.'
                )

        if instance_pk and self.instance.relationship == 'HOUSEHOLD' and relationship != 'HOUSEHOLD':
            if Occupant.objects.filter(
                assignment_id=instance_pk,
                end_date__isnull=True,
                is_current_heir=True,
            ).exists():
                self.add_error(
                    'relationship',
                    'Remove the current heir designation before changing this Household Member relationship.'
                )

        return cleaned_data


class OccupantForm(forms.ModelForm):

    class Meta:
        model = Occupant
        fields = [
            'assignment',
            'first_name',
            'middle_name',
            'last_name',
            'suffix',
            'contact_number',
            'relationship_to_awardee',
            'classification',
            'is_actual_occupant',
            'is_family_member',
            'can_pay_dues',
            'start_date',
            'remarks',
        ]
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'remarks': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, property_obj=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.property_obj = property_obj

        if property_obj:
            self.fields['assignment'].queryset = (
                MembershipAssignment.objects.filter(
                    property=property_obj,
                    end_date__isnull=True,
                )
                .select_related('member', 'property')
                .order_by('relationship', 'member__last_name', 'member__first_name')
            )
        else:
            self.fields['assignment'].queryset = MembershipAssignment.objects.none()

        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})


class AwardeeSuccessionForm(forms.Form):

    successor_member = forms.ModelChoiceField(
        queryset=Member.objects.none(),
        label='Successor (New Awardee)',
    )

    effective_date = forms.DateField(
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='Succession Effective Date',
    )

    document_reference = forms.CharField(
        max_length=150,
        required=True,
        label='Supporting Document / Approval Reference',
        help_text='Record the succession, inheritance, or City Government approval reference.',
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Succession Notes',
    )

    def __init__(self, *args, initial_successor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['successor_member'].queryset = Member.objects.filter(
            status='ACTIVE'
        ).order_by('last_name', 'first_name')

        if initial_successor and not self.is_bound:
            self.fields['successor_member'].initial = initial_successor

        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})
