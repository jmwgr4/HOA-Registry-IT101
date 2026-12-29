from django import forms

from .models import Member


class MemberForm(forms.ModelForm):

    class Meta:
        model = Member

        fields = [
            'first_name',
            'middle_name',
            'last_name',
            'suffix',
            'contact_number',
            'email',

            # Residential address
            'address_purok',
            'address_barangay',
            'address_city',
            'address_postal_code',

            'status',
        ]

        labels = {
            'first_name': 'First Name',
            'middle_name': 'Middle Name',
            'last_name': 'Last Name',
            'suffix': 'Suffix',

            'contact_number': 'Contact Number',
            'email': 'Email Address',

            'address_purok': 'Purok / Sitio',
            'address_barangay': 'Barangay',
            'address_city': 'City / Municipality',
            'address_postal_code': 'Postal Code',

            'status': 'Membership Status',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.widget.attrs.update({ 'class': 'form-control'})