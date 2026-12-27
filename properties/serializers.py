from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from .models import Property, MembershipAssignment


class PropertySerializer(serializers.ModelSerializer):
    awardee_owner_display = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id',
            'block_number',
            'lot_number',
            'occupancy_status',
            'title_status',
            'title_date',
            'structure_type',
            'date_first_occupied',
            'date_constructed',
            # Retained for legacy data inspection; not used for new entry.
            'year_first_occupied',
            'year_constructed',
            'number_of_families',
            'awardee_owner_display',
            'notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'year_first_occupied',
            'year_constructed',
            'awardee_owner_display',
            'created_at',
            'updated_at',
        ]

    def get_awardee_owner_display(self, obj):
        today = timezone.localdate()
        assignment = (
            MembershipAssignment.objects
            .filter(
                property=obj,
                relationship='AWARDEE',
                start_date__lte=today,
            )
            .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
            .select_related('member')
            .first()
        )
        return str(assignment.member) if assignment else None

    def validate_block_number(self, value):
        return value.strip().upper()

    def validate_lot_number(self, value):
        return value.strip().upper()

    def validate(self, attrs):
        block_number = attrs.get(
            'block_number', self.instance.block_number if self.instance else ''
        )
        lot_number = attrs.get(
            'lot_number', self.instance.lot_number if self.instance else ''
        )
        existing = Property.objects.filter(
            block_number=block_number,
            lot_number=lot_number,
        )
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError({
                'lot_number': 'This block and lot combination already exists.'
            })
        return attrs
