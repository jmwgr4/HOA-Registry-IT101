from rest_framework import serializers

from .models import Member


class MemberSerializer(serializers.ModelSerializer):

    formatted_address = serializers.ReadOnlyField()

    class Meta:

        model = Member

        fields = [
            'id',
            'first_name',
            'middle_name',
            'last_name',
            'suffix',
            'contact_number',
            'email',

            'address',
            'address_purok',
            'address_barangay',
            'address_city',
            'address_postal_code',
            'formatted_address',

            'status',
            'created_at',
            'updated_at',
        ]

        read_only_fields = [
            'id',
            'formatted_address',
            'created_at',
            'updated_at',
        ]