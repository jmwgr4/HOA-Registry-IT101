from datetime import date

from django import forms
from django.db.models import Q
from django.utils import timezone

from .models import Property, MembershipAssignment, Occupant
from members.models import Member


class PropertyForm(forms.ModelForm):
    class Meta:
        model = Property
        fields = [
            'block_number',
            'lot_number',
            'occupancy_status',
            'title_status',
            'title_date',
            'structure_type',
            'date_first_occupied',
            'date_constructed',
            'number_of_families',
            'notes',
        ]
        labels = {
            'block_number': 'Block Number',
            'lot_number': 'Lot Number',
            'date_first_occupied': 'Date First Occupied',
            'date_constructed': 'Date Constructed',
        }
        help_texts = {
            'date_first_occupied': (
                'Enter the complete date if known. Previous year-only data is retained separately.'
            ),
            'date_constructed': (
                'Enter the complete date if known. Previous year-only data is retained separately.'
            ),
        }
        widgets = {
            'title_date': forms.DateInput(attrs={'type': 'date'}),
            'date_first_occupied': forms.DateInput(attrs={'type': 'date'}),
            'date_constructed': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})

        # Preserve legacy year-only values without inventing a month/day.
        if self.instance and self.instance.pk:
            if self.instance.year_first_occupied and not self.instance.date_first_occupied:
                self.fields['date_first_occupied'].help_text = (
                    f"A legacy year-only value ({self.instance.year_first_occupied}) exists. "
                    'Enter the exact date only after verification.'
                )
            if self.instance.year_constructed and not self.instance.date_constructed:
                self.fields['date_constructed'].help_text = (
                    f"A legacy year-only value ({self.instance.year_constructed}) exists. "
                    'Enter the exact date only after verification.'
                )

    def clean_block_number(self):
        return self.cleaned_data['block_number'].strip().upper()

    def clean_lot_number(self):
        return self.cleaned_data['lot_number'].strip().upper()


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
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }
        labels = {
            'relationship': 'Relationship to Property',
        }

    def __init__(self, *args, property_obj=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.property_obj = property_obj
        self.fields['member'].queryset = Member.objects.filter(
            status='ACTIVE'
        ).order_by('last_name', 'first_name')
        self.fields['relationship'].choices = MembershipAssignment.RELATIONSHIP_CHOICES
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})

    def clean(self):
        cleaned_data = super().clean()
        member = cleaned_data.get('member')
        relationship = cleaned_data.get('relationship')
        is_primary = cleaned_data.get('is_primary_contact')

        assignment_start = cleaned_data.get('start_date') or (
            self.instance.start_date if self.instance and self.instance.pk else timezone.localdate()
        )
        assignment_end = self.instance.end_date if self.instance and self.instance.pk else None
        overlap = Q(start_date__lte=assignment_end or date.max) & (
            Q(end_date__isnull=True) | Q(end_date__gte=assignment_start)
        )
        exclude_pk = self.instance.pk if self.instance and self.instance.pk else None

        if member and self.property_obj:
            same_property_assignment = MembershipAssignment.objects.filter(
                member=member,
                property=self.property_obj,
            ).filter(overlap).exclude(pk=exclude_pk)

            if same_property_assignment.exists():
                self.add_error(
                    'member',
                    'This member already has an overlapping assignment to this property.'
                )

            if relationship == 'AWARDEE':
                another_member_awardee = MembershipAssignment.objects.filter(
                    member=member,
                    relationship='AWARDEE',
                ).filter(overlap).exclude(pk=exclude_pk)
                if another_member_awardee.exists():
                    self.add_error(
                        'member',
                        'This member is already an awardee/owner of another lot during the selected dates. '
                        'One person may own only one awarded lot.'
                    )

                another_property_awardee = MembershipAssignment.objects.filter(
                    property=self.property_obj,
                    relationship='AWARDEE',
                ).filter(overlap).exclude(pk=exclude_pk)
                if another_property_awardee.exists():
                    self.add_error(
                        'relationship',
                        'This property already has an overlapping awardee/owner assignment.'
                    )

        if self.property_obj and is_primary:
            existing_primary = MembershipAssignment.objects.filter(
                property=self.property_obj,
                is_primary_contact=True,
            ).filter(overlap).exclude(pk=exclude_pk)
            if existing_primary.exists():
                self.add_error(
                    'is_primary_contact',
                    'This property already has an overlapping primary contact.'
                )

        return cleaned_data


class OccupantForm(forms.ModelForm):
    class Meta:
        model = Occupant
        fields = [
            'first_name',
            'middle_name',
            'last_name',
            'suffix',
            'contact_number',
            'relationship_to_awardee',
            'classification',
            'is_actual_occupant',
            'is_family_member',
            'is_current_heir',
            'can_pay_dues',
            'start_date',
            'remarks',
        ]
        labels = {
            'is_family_member': 'Household / Family Member',
            'is_current_heir': 'Current Heir',
            'can_pay_dues': 'Can Pay HOA Dues',
        }
        help_texts = {
            'is_current_heir': 'Only one active household member can be designated as the current heir.',
            'can_pay_dues': 'Enables this person to pay on behalf of the awardee. Current household members are also eligible representatives.',
        }
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'remarks': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, assignment_obj=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.assignment_obj = assignment_obj or getattr(self.instance, 'assignment', None)
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})

    def clean(self):
        cleaned_data = super().clean()
        is_family_member = cleaned_data.get('is_family_member')
        is_current_heir = cleaned_data.get('is_current_heir')
        if is_current_heir and not is_family_member:
            self.add_error('is_current_heir', 'The current heir must be a household/family member.')

        if is_current_heir and self.assignment_obj:
            occupant_start = cleaned_data.get('start_date') or (
                self.instance.start_date if self.instance and self.instance.pk else timezone.localdate()
            )
            existing = Occupant.objects.filter(
                assignment=self.assignment_obj,
                is_current_heir=True,
            ).filter(
                Q(start_date__lte=date.max)
                & (Q(end_date__isnull=True) | Q(end_date__gte=occupant_start))
            ).exclude(pk=self.instance.pk if self.instance and self.instance.pk else None)
            if existing.exists():
                self.add_error('is_current_heir', 'This household already has a current heir during the selected dates.')
        return cleaned_data

    def save(self, commit=True):
        occupant = super().save(commit=False)
        if self.assignment_obj:
            occupant.assignment = self.assignment_obj
        if commit:
            occupant.full_clean()
            occupant.save()
            self.save_m2m()
        return occupant
