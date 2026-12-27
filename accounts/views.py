from django.shortcuts import render
from accounts.permissions import hoa_permission_required


@hoa_permission_required('accounts.access_dashboard')
def dashboard(request):


    return render(request, 'accounts/dashboard.html')