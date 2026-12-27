from django.db import models


class Member(models.Model):

    # Member status
    STATUS_CHOICES = [ ('ACTIVE', 'Active'), ('INACTIVE', 'Inactive'),]

    # Personal Information
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100)
    suffix = models.CharField(max_length=20, blank=True)

    # Contact Information
    contact_number = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)

    # Structured Residential Address
    address_purok = models.CharField(max_length=100,blank=True)
    address_barangay = models.CharField(max_length=100,blank=True)
    address_city = models.CharField(max_length=100,blank=True)
    address_postal_code = models.CharField( max_length=10,blank=True)

    # Membership Status
    status = models.CharField(max_length=10,choices=STATUS_CHOICES,default='ACTIVE')

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    class Meta:
        ordering = ['last_name', 'first_name']


    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def formatted_address(self):
        parts = [
            self.address_purok,
            self.address_barangay,
            self.address_city,
            self.address_postal_code,
        ]

        structured_address = ', '.join(
            part.strip()
            for part in parts
            if part and part.strip())

        if structured_address:
            return structured_address

        return (self.address or '').strip()