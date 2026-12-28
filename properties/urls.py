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

    # Edit an active assignment
    path(
        'assignments/<int:assignment_id>/edit/',
        views.assignment_update,
        name='edit_assignment'
    ),

    # End an assignment
    path(
        'assignments/<int:assignment_id>/end/',
        views.assignment_end,
        name='end_assignment'
    ),

    # Add occupant to an active assignment
    path(
        '<int:pk>/occupants/add/',
        views.occupant_create,
        name='add_occupant'
    ),

    # Designate current heir
    path(
        '<int:pk>/occupants/<int:occupant_id>/designate-heir/',
        views.designate_heir,
        name='designate_heir'
    ),

    # Remove current heir designation
    path(
        '<int:pk>/occupants/<int:occupant_id>/remove-heir/',
        views.remove_heir,
        name='remove_heir'
    ),

    # Complete awardee succession
    path(
        '<int:pk>/succession/',
        views.record_succession,
        name='record_succession'
    ),

]
