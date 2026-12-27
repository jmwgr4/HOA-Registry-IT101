from datetime import date

from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from .models import Occupant, MembershipAssignment
from members.models import Member

class MembershipAssignmentSerializer(serializers.ModelSerializer):

    member_display = serializers.StringRelatedField(
        source='member',
        read_only=True
    )

    property_display = serializers.SerializerMethodField()

    is_active = serializers.SerializerMethodField()

    class Meta:
        model = MembershipAssignment

        fields = [
            'id',
            'member',
            'member_display',
            'property',
            'property_display',
            'relationship',
            'is_primary_contact',
            'start_date',
            'end_date',
            'notes',
            'is_active',
            'created_at',
        ]

        read_only_fields = [
            'id',
            'end_date',
            'member_display',
            'property_display',
            'is_active',
            'created_at',
        ]

    def get_property_display(self, obj):
        return (
            f"Block {obj.property.block_number}, "
            f"Lot {obj.property.lot_number}"
        )

    def get_is_active(self, obj):
        return obj.is_active

    def validate_member(self, value):
        if value.status != 'ACTIVE':
            raise serializers.ValidationError(
                'Cannot assign an inactive member to a property.'
            )

        return value

    def validate(self, attrs):

        member = attrs.get(
            'member',
            self.instance.member if self.instance else None,
        )
        property_obj = attrs.get(
            'property',
            self.instance.property if self.instance else None,
        )

        if not member or not property_obj:
            return attrs

        assignment_start = attrs.get(
            'start_date',
            self.instance.start_date if self.instance else timezone.localdate(),
        )
        assignment_end = attrs.get(
            'end_date',
            self.instance.end_date if self.instance else None,
        )
        overlap = Q(start_date__lte=assignment_end or date.max) & (
            Q(end_date__isnull=True) | Q(end_date__gte=assignment_start)
        )

        existing_same_property = MembershipAssignment.objects.filter(
            member=member,
            property=property_obj,
        ).filter(overlap)
        if self.instance:
            existing_same_property = existing_same_property.exclude(pk=self.instance.pk)

        if existing_same_property.exists():
            raise serializers.ValidationError({
                'member': 'This member already has an overlapping assignment to this property.'
            })

        relationship = attrs.get(
            'relationship',
            self.instance.relationship if self.instance else 'AWARDEE',
        )
        if relationship == 'AWARDEE':
            existing_member_awardee = MembershipAssignment.objects.filter(
                member=member,
                relationship='AWARDEE',
            ).filter(overlap)
            existing_property_awardee = MembershipAssignment.objects.filter(
                property=property_obj,
                relationship='AWARDEE',
            ).filter(overlap)
            if self.instance:
                existing_member_awardee = existing_member_awardee.exclude(pk=self.instance.pk)
                existing_property_awardee = existing_property_awardee.exclude(pk=self.instance.pk)

            if existing_member_awardee.exists():
                raise serializers.ValidationError({
                    'member': (
                        'This member is already an awardee/owner of another lot during the selected dates. '
                        'One person may own only one awarded lot.'
                    )
                })

            if existing_property_awardee.exists():
                raise serializers.ValidationError({
                    'relationship': 'This property already has an overlapping awardee/owner assignment.'
                })

        # Check whether another primary contact already exists.
        if attrs.get(
            'is_primary_contact',
            self.instance.is_primary_contact if self.instance else False,
        ):

            existing_primary = MembershipAssignment.objects.filter(
                property=property_obj,
                is_primary_contact=True,
            ).filter(overlap)
            if self.instance:
                existing_primary = existing_primary.exclude(pk=self.instance.pk)

            if existing_primary.exists():
                raise serializers.ValidationError({
                    'is_primary_contact': (
                        'This property already has an active primary contact.'
                    )
                })

        return attrs

    def create(self, validated_data):
        assignment = MembershipAssignment(**validated_data)
        assignment.full_clean()
        assignment.save()
        return assignment

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.full_clean()
        instance.save()
        return instance

##==================================================##
class EndMembershipAssignmentSerializer(serializers.Serializer):

    end_date = serializers.DateField(required=False)
##==================================================##

##==================================================##
class OccupantSerializer(serializers.ModelSerializer):

    awardee_display = serializers.SerializerMethodField()

    property_display = serializers.SerializerMethodField()

    is_current = serializers.SerializerMethodField()

    class Meta:
        model = Occupant

        fields = [
            'id',
            'assignment',
            'awardee_display',
            'property_display',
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
            'end_date',
            'is_current',
            'remarks',
            'created_at',
        ]

        read_only_fields = [
            'id',
            'awardee_display',
            'property_display',
            'end_date',
            'is_current',
            'created_at',
        ]

    def get_awardee_display(self, obj):

        member = obj.assignment.member

        return ' '.join(
            item
            for item in [
                member.first_name,
                member.middle_name,
                member.last_name,
                member.suffix,
            ]
            if item
        )

    def get_property_display(self, obj):

        property_obj = obj.assignment.property

        return (
            f"Block {property_obj.block_number}, "
            f"Lot {property_obj.lot_number}"
        )

    def get_is_current(self, obj):
        return obj.is_current

    def validate_assignment(self, value):

        if value.end_date is not None:
            raise serializers.ValidationError(
                'Cannot add an occupant to an ended assignment.'
            )

        return value

    def validate(self, attrs):

        if self.instance:

            assignment = attrs.get(
                'assignment',
                self.instance.assignment
            )

            if assignment.pk != self.instance.assignment_id:
                raise serializers.ValidationError({
                    'assignment': (
                        'An occupant cannot be moved to another '
                        'awardee assignment. End the old occupancy '
                        'and create a new occupant record instead.'
                    )
                })

        is_current_heir = attrs.get(
            'is_current_heir',
            self.instance.is_current_heir if self.instance else False,
        )
        is_family_member = attrs.get(
            'is_family_member',
            self.instance.is_family_member if self.instance else False,
        )
        assignment = attrs.get(
            'assignment',
            self.instance.assignment if self.instance else None,
        )
        if is_current_heir and not is_family_member:
            raise serializers.ValidationError({
                'is_current_heir': 'Only a household/family member can be designated as the current heir.'
            })
        if is_current_heir and assignment:
            occupant_start = attrs.get(
                'start_date',
                self.instance.start_date if self.instance else timezone.localdate(),
            )
            existing_heir = Occupant.objects.filter(
                assignment=assignment,
                is_current_heir=True,
            ).filter(
                Q(start_date__lte=date.max)
                & (Q(end_date__isnull=True) | Q(end_date__gte=occupant_start))
            )
            if self.instance:
                existing_heir = existing_heir.exclude(pk=self.instance.pk)
            if existing_heir.exists():
                raise serializers.ValidationError({
                    'is_current_heir': 'This household already has a current heir during the selected dates.'
                })
        return attrs

    def create(self, validated_data):
        occupant = Occupant(**validated_data)
        occupant.full_clean()
        occupant.save()
        return occupant

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.full_clean()
        instance.save()
        return instance

##==================================================##
class EndOccupantSerializer(serializers.Serializer):

    end_date = serializers.DateField(required=False)

##==================================================##
class AwardeeSuccessionRequestSerializer(serializers.Serializer):

    successor_member = serializers.PrimaryKeyRelatedField(
        queryset=Member.objects.filter(status='ACTIVE')
    )

    effective_date = serializers.DateField()

    document_reference = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150
    )

    notes = serializers.CharField(
        required=False,
        allow_blank=True
    )