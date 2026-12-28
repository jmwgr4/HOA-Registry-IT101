from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone

from rest_framework import viewsets, filters, mixins, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response

from accounts.permissions import HasHOAPermission
from .serializers import PropertySerializer
from .api_serializers import (
    MembershipAssignmentSerializer,
    EndMembershipAssignmentSerializer,
    OccupantSerializer,
    EndOccupantSerializer,
    AwardeeSuccessionRequestSerializer,
)
from .models import Property, MembershipAssignment, Occupant
from .services import record_awardee_succession


class MembershipAssignmentViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin,
    mixins.CreateModelMixin, viewsets.GenericViewSet,):

    queryset = MembershipAssignment.objects.select_related('member', 'property')
    serializer_class = MembershipAssignmentSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [HasHOAPermission]
    permission_map = {
        'list': 'properties.view_property',
        'retrieve': 'properties.view_property',
        'create': 'properties.assign_lot',
        'end': 'properties.end_lot_assignment',
        'succession': 'properties.manage_awardee_succession',
    }
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]

    search_fields = [
        'property__block_number',
        'property__lot_number',
        'property__address_house_number',
        'property__address_street',
        'property__address_purok',
        'property__address_barangay',
        'property__address_city',
        'property__address_postal_code',
        'member__first_name',
        'member__last_name',
    ]
    ordering_fields = ['start_date', 'created_at', 'relationship']
    
    ordering = ['-start_date']
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        queryset = super().get_queryset()
        active = self.request.query_params.get('active')
        if active == 'true':
            queryset = queryset.filter(end_date__isnull=True)
        elif active == 'false':
            queryset = queryset.filter(end_date__isnull=False)
        return queryset

    @action(detail=True, methods=['post'], url_path='end')
    def end(self, request, pk=None):
        assignment = self.get_object()
        if assignment.end_date is not None:
            return Response({'error': 'This assignment has already ended.'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = EndMembershipAssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        end_date = serializer.validated_data.get('end_date', timezone.localdate())
        if end_date < assignment.start_date:
            return Response({'error': 'End date cannot be earlier than start date.'}, status=status.HTTP_400_BAD_REQUEST)

        assignment.end_date = end_date
        assignment.save(update_fields=['end_date'])
        return Response(self.get_serializer(assignment).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='succession')
    def succession(self, request, pk=None):
        previous_assignment = self.get_object()
        serializer = AwardeeSuccessionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            succession = record_awardee_succession(
                previous_assignment_id=previous_assignment.pk,
                successor_member=serializer.validated_data['successor_member'],
                effective_date=serializer.validated_data['effective_date'],
                recorded_by=request.user,
                document_reference=serializer.validated_data.get('document_reference', ''),
                notes=serializer.validated_data.get('notes', ''),
            )
        except DjangoValidationError as error:
            raise DRFValidationError(getattr(error, 'messages', [str(error)]))
        return Response(
            {
                'message': 'Awardee succession recorded successfully.',
                'succession_id': succession.pk,
                'property_id': succession.property_id,
                'previous_assignment_id': succession.previous_assignment_id,
                'successor_assignment_id': succession.successor_assignment_id,
                'effective_date': succession.effective_date,
            },
            status=status.HTTP_201_CREATED,
        )


class PropertyViewSet(viewsets.ModelViewSet):
    queryset = Property.objects.all()
    serializer_class = PropertySerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [HasHOAPermission]
    permission_map = {
        'list': 'properties.view_property',
        'retrieve': 'properties.view_property',
        'create': 'properties.add_property',
        'update': 'properties.change_property',
        'partial_update': 'properties.change_property',
        'destroy': 'properties.delete_property',
    }
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = [
        'block_number',
        'lot_number',
        'address_house_number',
        'address_street',
        'address_purok',
        'address_barangay',
        'address_city',
        'address_postal_code',
    ]
    ordering_fields = ['block_number', 'lot_number', 'occupancy_status', 'created_at']
    ordering = ['block_number', 'lot_number']
    http_method_names = ['get', 'post', 'put', 'patch', 'delete', 'head', 'options']

    def perform_destroy(self, instance):
        # A lot with assignment or financial history must never be erased.
        linked_records = (
            instance.member_assignments.exists()
            or instance.assessments.exists()
            or instance.payments.exists()
            or instance.ledger_entries.exists()
            or instance.financial_adjustments.exists()
        )
        if linked_records:
            raise DRFValidationError(
                'This lot has assignment or financial history and cannot be deleted. '
                'Keep the record for audit purposes.'
            )
        instance.delete()


class OccupantViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Occupant.objects.select_related('assignment__member', 'assignment__property')
    serializer_class = OccupantSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [HasHOAPermission]
    permission_map = {
        'list': 'properties.view_occupants',
        'retrieve': 'properties.view_occupants',
        'create': 'properties.manage_occupants',
        'update': 'properties.manage_occupants',
        'partial_update': 'properties.manage_occupants',
        'end_occupancy': 'properties.manage_occupants',
    }
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = [
        'first_name', 'last_name', 'contact_number', 'relationship_to_awardee',
        'assignment__member__first_name', 'assignment__member__last_name',
        'assignment__property__block_number', 'assignment__property__lot_number',
    ]
    ordering_fields = ['first_name', 'last_name', 'start_date', 'created_at']
    ordering = ['last_name', 'first_name']
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']

    def get_queryset(self):
        queryset = super().get_queryset()
        active = self.request.query_params.get('active')
        if active == 'true':
            queryset = queryset.filter(end_date__isnull=True)
        elif active == 'false':
            queryset = queryset.filter(end_date__isnull=False)
        return queryset

    @action(detail=True, methods=['post'], url_path='end')
    def end_occupancy(self, request, pk=None):
        occupant = self.get_object()
        if occupant.end_date is not None:
            return Response({'error': 'This occupant record has already ended.'}, status=status.HTTP_400_BAD_REQUEST)
        serializer = EndOccupantSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        end_date = serializer.validated_data.get('end_date', timezone.localdate())
        if end_date < occupant.start_date:
            return Response({'error': 'End date cannot be earlier than start date.'}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            occupant.end_date = end_date
            occupant.save(update_fields=['end_date'])
        return Response(self.get_serializer(occupant).data, status=status.HTTP_200_OK)
