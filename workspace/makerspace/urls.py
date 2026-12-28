"""URL routes for the makerspace catalog."""

from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/machines/", views.machine_list_api, name="machine-list-api"),
    path("api/v1/bookings/", views.create_booking_api, name="booking-create-api"),
    path("api/v1/bookings/<int:booking_id>/", views.booking_detail_api, name="booking-detail-api"),
    path(
        "api/v1/bookings/<int:booking_id>/consumables/",
        views.add_consumables_api,
        name="booking-consumables-api",
    ),
    path("api/v1/lockouts/", views.create_lockout_api, name="lockout-create-api"),
    path("machines/", views.machine_list_page, name="machine-list-page"),
    path("schedule/", views.schedule_page, name="schedule-page"),
]
