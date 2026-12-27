from django.urls import path
from . import views


app_name = 'properties'


urlpatterns = [

    # Property list
    path(
        '',
        views.property_list,
        name='list'
    ),

    # Register property
    path(
        'add/',
        views.property_create,
        name='create'
    ),

    # View property
    path(
        '<int:pk>/',
        views.property_detail,
        name='detail'
    ),

    # Edit property
    path(
        '<int:pk>/edit/',
        views.property_update,
        name='update'
    ),

    # Assign member to property
    path(
        '<int:pk>/assign/',
        views.assignment_create,
        name='assign'
    ),

    # End an assignment
    path(
        'assignments/<int:assignment_id>/end/',
        views.assignment_end,
        name='end_assignment'
    ),
    path(
        '<int:pk>/household/add/',
        views.occupant_create,
        name='occupant_add'
    ),
    path(
        'household/<int:occupant_id>/edit/',
        views.occupant_update,
        name='occupant_edit'
    ),
    path(
        'household/<int:occupant_id>/remove/',
        views.occupant_end,
        name='occupant_remove'
    ),

]