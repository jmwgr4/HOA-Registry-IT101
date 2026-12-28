from rest_framework import viewsets, filters, status
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import HasHOAPermission
from .models import Member
from .serializers import MemberSerializer


class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.all()
    serializer_class = MemberSerializer
    permission_classes = [HasHOAPermission]
    permission_map = {
        'list': 'members.view_member',
        'retrieve': 'members.view_member',
        'create': 'members.add_member',
        'update': 'members.change_member',
        'partial_update': 'members.change_member',
        'deactivate': 'members.deactivate_member',
    }

    # Permanent deletion is intentionally unavailable. Deactivation preserves
    # property, payment, receipt, and ledger history.
    http_method_names = ['get', 'post', 'put', 'patch', 'head', 'options']

    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['first_name', 'middle_name', 'last_name', 'contact_number', 'email']
    ordering_fields = ['first_name', 'last_name', 'created_at']
    ordering = ['last_name', 'first_name']

    @action(detail=True, methods=['post'], url_path='deactivate')
    def deactivate(self, request, pk=None):
        member = self.get_object()
        if member.status == 'INACTIVE':
            return Response({'detail': 'This member is already inactive.'}, status=status.HTTP_200_OK)
        member.status = 'INACTIVE'
        member.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(member).data, status=status.HTTP_200_OK)
