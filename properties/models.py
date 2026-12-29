from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.conf import settings

import builtins



class Property(models.Model):

    OCCUPANCY_CHOICES = [
        ('OCCUPIED', 'Occupied'),
        ('VACANT', 'Vacant'),
    ]

    TITLE_STATUS_CHOICES = [
        ('UNVERIFIED', 'Not yet verified'),
        ('UNTITLED', 'Untitled'),
        ('PENDING', 'Title processing'),
        ('TITLED', 'Titled'),
    ]

    STRUCTURE_TYPE_CHOICES = [
        ('UNRECORDED', 'Not yet recorded'),
        ('NONE', 'No structure'),
        ('LIGHT', 'Light materials'),
        ('SEMI_CONCRETE', 'Semi-concrete'),
        ('CONCRETE', 'Concrete'),
        ('OTHER', 'Other'),
    ]

    RELATIONSHIP_CHOICES = [
        ('AWARDEE', 'Awardee'),
        ('OWNER', 'Owner'),
        ('CO_OWNER', 'Co-owner'),
        ('HOUSEHOLD', 'Household Member'),
        ('TENANT', 'Tenant / Resident'),
        ('REPRESENTATIVE', 'Authorized Representative'),
    ]

    # Property Information
    block_number = models.CharField(max_length=20)
    lot_number = models.CharField(max_length=20)

    address_house_number = models.CharField( max_length=50, blank=True)
    address_street = models.CharField( max_length=100, blank=True)
    address_purok = models.CharField( max_length=100,blank=True)
    address_barangay = models.CharField( max_length=100, blank=True)
    address_city = models.CharField( max_length=100, blank=True)
    address_postal_code = models.CharField( max_length=10, blank=True )

    # Occupancy Information
    occupancy_status = models.CharField( max_length = 10, choices = OCCUPANCY_CHOICES, default='VACANT')
    title_status = models.CharField( max_length=20, choices=TITLE_STATUS_CHOICES, default='UNVERIFIED')
    title_date = models.DateField(null=True, blank=True)
    structure_type = models.CharField(max_length=20, choices=STRUCTURE_TYPE_CHOICES, default='UNRECORDED')

    year_first_occupied = models.DateField(null=True, blank=True)
    year_constructed = models.DateField(null=True, blank=True)

    legacy_year_first_occupied = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        editable=False,
    )
    legacy_year_constructed = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        editable=False,
    )

    number_of_families = models.PositiveSmallIntegerField( null=True, blank=True)
    notes = models.TextField(blank=True)

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_assessment_eligible(self):
        return self.title_status == 'TITLED'


    @property
    def formatted_address(self):
        parts = [
            self.address_house_number,
            self.address_street,
            self.address_purok,
            self.address_barangay,
            self.address_city,
            self.address_postal_code,
        ]

        structured_address = ', '.join(
            part.strip()
            for part in parts
            if part and part.strip())

        return structured_address


    class Meta:

        ordering = ['block_number', 'lot_number']

        constraints = [
            models.UniqueConstraint(
                fields=['block_number', 'lot_number'],  name='unique_block_lot')]


    def __str__(self):
        return f"Block {self.block_number} - Lot {self.lot_number}"

class MembershipAssignment(models.Model):

    RELATIONSHIP_CHOICES = [
        ('AWARDEE', 'Awardee'),
        ('OWNER', 'Owner'),
        ('CO_OWNER', 'Conjugal Co-Owner'),
        ('HOUSEHOLD', 'Household Member'),
        ('TENANT', 'Tenant / Resident'),
        ('REPRESENTATIVE', 'Authorized Representative'),
    ]

    # Relationship to existing records
    member = models.ForeignKey(
        'members.Member', on_delete=models.PROTECT, related_name='property_assignments' )

    property = models.ForeignKey(
        Property, on_delete = models.PROTECT, related_name='member_assignments')

    number_of_families = models.PositiveSmallIntegerField( null=True, blank=True )

    # Relationship Information
    relationship = models.CharField(
        max_length=20, choices=RELATIONSHIP_CHOICES, default='OWNER' )

    is_primary_contact = models.BooleanField(default=False)

    # Assignment Dates
    start_date = models.DateField(default=timezone.localdate)

    end_date = models.DateField(null=True, blank=True)

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)


    class Meta:

        ordering = ['property', 'member']

        constraints = [

            models.UniqueConstraint(
                fields=['member', 'property'], condition=Q(end_date__isnull=True), name='uniq_active_member_property' ),

            models.UniqueConstraint(
                fields=['property'],
                condition=Q( end_date__isnull=True, is_primary_contact=True ),
                name='uniq_primary_contact_property'
            ),

        ]


    def __str__(self):

        return ( f"{self.member} - {self.property} " f"({self.get_relationship_display()})")

    @builtins.property
    def is_active(self):
        return self.end_date is None


class Occupant(models.Model):

    assignment = models.ForeignKey(
        MembershipAssignment, on_delete=models.PROTECT, related_name='occupants')

    first_name = models.CharField(max_length=100)

    middle_name = models.CharField( max_length=100, blank=True )

    last_name = models.CharField(max_length=100)

    suffix = models.CharField( max_length=20, blank=True )

    contact_number = models.CharField( max_length=30, blank=True )

    relationship_to_awardee = models.CharField( max_length=100, blank=True)

    # Kept as free text until the client confirms classifications.
    classification = models.CharField( max_length = 50 , blank=True)

    is_actual_occupant = models.BooleanField(default=True)

    is_family_member = models.BooleanField(default=False)

    can_pay_dues = models.BooleanField(default=False)

    is_current_heir = models.BooleanField(default=False)

    heir_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='verified_heir_designations',
        null=True,
        blank=True,
    )

    heir_verified_at = models.DateTimeField(null=True, blank=True)

    start_date = models.DateField(
        default=timezone.localdate )

    end_date = models.DateField( null=True, blank=True)

    remarks = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()

        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot be earlier than start date.'})

        if self.is_current_heir:
            if self.end_date is not None:
                raise ValidationError({
                    'is_current_heir': 'A historical or ended occupant cannot be designated as the current heir.'
                })

            if self.assignment_id:
                if self.assignment.end_date is not None:
                    raise ValidationError({
                        'is_current_heir': 'An occupant under an ended assignment cannot be designated as the current heir.'
                    })

                other_heirs = Occupant.objects.filter(
                    assignment__property_id=self.assignment.property_id,
                    end_date__isnull=True,
                    is_current_heir=True,
                )
                if self.pk:
                    other_heirs = other_heirs.exclude(pk=self.pk)
                if other_heirs.exists():
                    raise ValidationError({
                        'is_current_heir': (
                            'Another current heir is already designated for this property. '
                            'Remove the existing heir designation before assigning a new one.'
                        )
                    })

            if not self.heir_verified_by_id or not self.heir_verified_at:
                raise ValidationError({
                    'is_current_heir': (
                        'A current heir designation requires President verification.'
                    )
                })

    def __str__(self):

        full_name = ' '.join(
            item
            for item in [
                self.first_name,
                self.middle_name,
                self.last_name,
                self.suffix
            ]
            if item
        )

        return full_name

    @property
    def is_current(self):
        return self.end_date is None

    class Meta:
        ordering = ['last_name', 'first_name']

class AwardeeSuccession(models.Model):

    property = models.ForeignKey(
        Property,
        on_delete=models.PROTECT,
        related_name='awardee_successions'
    )

    previous_assignment = models.OneToOneField(
        MembershipAssignment,
        on_delete=models.PROTECT,
        related_name='succession_from'
    )

    successor_assignment = models.OneToOneField(
        MembershipAssignment,
        on_delete=models.PROTECT,
        related_name='succession_to'
    )

    effective_date = models.DateField()

    basis = models.CharField(
        max_length=30,
        default='INHERITANCE'
    )

    document_reference = models.CharField(
        max_length=150,
        blank=True
    )

    notes = models.TextField(blank=True)

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recorded_awardee_successions'
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='approved_awardee_successions'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-effective_date', '-created_at']

    def __str__(self):

        return (
            f"Block {self.property.block_number}, "
            f"Lot {self.property.lot_number} succession"
        )

    def clean(self):

        from django.core.exceptions import ValidationError

        if (
            self.previous_assignment.property_id
            != self.successor_assignment.property_id
        ):
            raise ValidationError(
                'Both assignments must belong to the same property.'
            )

        if (
            self.previous_assignment.member_id
            == self.successor_assignment.member_id
        ):
            raise ValidationError(
                'The previous and successor awardees must be different.'
            )

        if self.effective_date < self.previous_assignment.start_date:
            raise ValidationError(
                'Succession cannot take effect before the previous assignment.'
            )
        