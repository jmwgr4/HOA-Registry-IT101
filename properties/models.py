from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.conf import settings

import builtins
from datetime import date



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

    # New exact dates. Legacy year-only fields are retained below so old
    # records are not silently converted into invented month/day values.
    date_first_occupied = models.DateField(null=True, blank=True)
    date_constructed = models.DateField(null=True, blank=True)

    # Legacy year-only values retained for historical compatibility.
    year_first_occupied = models.PositiveSmallIntegerField(null=True, blank=True)
    year_constructed = models.PositiveSmallIntegerField(null=True, blank=True)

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
        ('CO_OWNER', 'Co-owner'),
        ('HOUSEHOLD', 'Household Member'),
        ('TENANT', 'Tenant / Resident'),
    ]

    # Relationship to existing records
    member = models.ForeignKey(
        'members.Member', on_delete=models.PROTECT, related_name='property_assignments' )

    property = models.ForeignKey(
        Property, on_delete = models.PROTECT, related_name='member_assignments')

    year_first_occupied = models.PositiveSmallIntegerField( null=True, blank=True)

    year_constructed = models.PositiveSmallIntegerField( null=True, blank=True)

    number_of_families = models.PositiveSmallIntegerField( null=True, blank=True )

    # Relationship Information
    relationship = models.CharField(
        max_length=20, choices=RELATIONSHIP_CHOICES, default='AWARDEE'
    )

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
                fields=['member', 'property'],
                condition=Q(end_date__isnull=True),
                name='uniq_active_member_property'
            ),
            models.UniqueConstraint(
                fields=['member'],
                condition=Q(end_date__isnull=True, relationship='AWARDEE'),
                name='uniq_active_awardee_member'
            ),
            models.UniqueConstraint(
                fields=['property'],
                condition=Q(end_date__isnull=True, relationship='AWARDEE'),
                name='uniq_active_awardee_property'
            ),
            models.UniqueConstraint(
                fields=['property'],
                condition=Q(end_date__isnull=True, is_primary_contact=True),
                name='uniq_primary_contact_property'
            ),

        ]


    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()

        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot be earlier than start date.'})

        if not self.member_id or not self.property_id or not self.start_date:
            return

        # Validate overlapping date ranges rather than checking only NULL
        # end dates. An AWARDEE/owner assignment ending in the future still
        # prevents the member from owning a second lot during the overlap.
        assignment_end = self.end_date or date.max
        overlapping_period = Q(start_date__lte=assignment_end) & (
            Q(end_date__isnull=True) | Q(end_date__gte=self.start_date)
        )

        # A member can have a household/resident relationship with another
        # property without becoming its owner. Prevent duplicate overlapping
        # assignments for the same member/property pair.
        same_property_assignment = MembershipAssignment.objects.filter(
            member_id=self.member_id,
            property_id=self.property_id,
        ).filter(overlapping_period).exclude(pk=self.pk)

        if same_property_assignment.exists():
            raise ValidationError({
                'member': (
                    'This member already has an overlapping assignment to this property.'
                )
            })

        if self.relationship == 'AWARDEE':
            # Awardee and Owner are the same role: one person may own only
            # one awarded lot during any overlapping date period.
            other_awardee_for_member = MembershipAssignment.objects.filter(
                member_id=self.member_id,
                relationship='AWARDEE',
            ).filter(overlapping_period).exclude(pk=self.pk)
            if other_awardee_for_member.exists():
                raise ValidationError({
                    'member': (
                        'This member is already an awardee/owner of another lot '
                        'during the selected dates. One person may own only one awarded lot.'
                    )
                })

            other_awardee_for_property = MembershipAssignment.objects.filter(
                property_id=self.property_id,
                relationship='AWARDEE',
            ).filter(overlapping_period).exclude(pk=self.pk)
            if other_awardee_for_property.exists():
                raise ValidationError({
                    'property': (
                        'This property already has an overlapping awardee/owner assignment.'
                    )
                })

        if self.is_primary_contact:
            existing_primary = MembershipAssignment.objects.filter(
                property_id=self.property_id,
                is_primary_contact=True,
            ).filter(overlapping_period).exclude(pk=self.pk)
            if existing_primary.exists():
                raise ValidationError({
                    'is_primary_contact': 'This property already has an overlapping primary contact.'
                })

    def __str__(self):
        return f"{self.member} - {self.property} ({self.get_relationship_display()})"

    @builtins.property
    def is_active(self):
        today = timezone.localdate()
        return (
            self.start_date <= today
            and (self.end_date is None or self.end_date >= today)
        )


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

    is_current_heir = models.BooleanField(
        default=False,
        help_text='Identifies the household member recorded as the current heir.'
    )

    can_pay_dues = models.BooleanField(default=False)

    start_date = models.DateField(
        default=timezone.localdate )

    end_date = models.DateField( null=True, blank=True)

    remarks = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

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

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot be earlier than start date.'})

        if self.is_current_heir and not self.is_family_member:
            raise ValidationError({
                'is_current_heir': 'Only a household/family member can be designated as the current heir.'
            })

        if self.is_current_heir and self.assignment_id and self.start_date:
            occupant_end = self.end_date or date.max
            overlapping_period = Q(start_date__lte=occupant_end) & (
                Q(end_date__isnull=True) | Q(end_date__gte=self.start_date)
            )
            existing = Occupant.objects.filter(
                assignment_id=self.assignment_id,
                is_current_heir=True,
            ).filter(overlapping_period).exclude(pk=self.pk)
            if existing.exists():
                raise ValidationError({
                    'is_current_heir': 'This household already has a current heir during the selected dates.'
                })

    @property
    def is_current(self):
        today = timezone.localdate()
        return (
            self.start_date <= today
            and (self.end_date is None or self.end_date >= today)
        )

    class Meta:
        ordering = ['last_name', 'first_name']
        constraints = [
            models.UniqueConstraint(
                fields=['assignment'],
                condition=Q(is_current_heir=True, end_date__isnull=True),
                name='uniq_current_heir_per_assignment',
            ),
            models.CheckConstraint(
                condition=Q(is_current_heir=False) | Q(is_family_member=True),
                name='current_heir_must_be_family_member',
            ),
        ]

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
        