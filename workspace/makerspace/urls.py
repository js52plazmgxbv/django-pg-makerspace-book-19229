"""URL routes for the makerspace catalog and staff console."""

from django.urls import path

from . import views

urlpatterns = [
    path("api/v1/machines/", views.machine_list_api, name="machine-list-api"),
    path(
        "api/v1/machines/<int:machine_id>/",
        views.machine_detail_api,
        name="machine-detail-api",
    ),
    path("api/v1/catalog/", views.catalog_api, name="catalog-api"),
    path("api/v1/members/", views.member_list_api, name="member-list-api"),
    path(
        "api/v1/members/<int:member_id>/",
        views.member_detail_api,
        name="member-detail-api",
    ),
    path("api/v1/bookings/", views.create_booking_api, name="booking-create-api"),
    path("api/v1/bookings/list/", views.booking_list_api, name="booking-list-api"),
    path(
        "api/v1/bookings/quote/", views.quote_booking_api, name="booking-quote-api"
    ),
    path("api/v1/bookings/<int:booking_id>/", views.booking_detail_api, name="booking-detail-api"),
    path(
        "api/v1/bookings/<int:booking_id>/consumables/",
        views.add_consumables_api,
        name="booking-consumables-api",
    ),
    path("api/v1/consumables/", views.consumable_list_api, name="consumable-list-api"),
    path(
        "api/v1/consumables/quote/",
        views.quote_consumables_api,
        name="consumable-quote-api",
    ),
    path("api/v1/lockouts/", views.create_lockout_api, name="lockout-create-api"),
    path("api/v1/lockouts/list/", views.lockout_list_api, name="lockout-list-api"),
    path(
        "api/v1/lockouts/preview/",
        views.preview_lockout_api,
        name="lockout-preview-api",
    ),
    path("api/v1/agenda/", views.agenda_api, name="agenda-api"),
    path("api/v1/reports/", views.report_api, name="report-api"),
    path("api/v1/search/", views.search_api, name="search-api"),
    path("api/v1/notices/", views.notices_api, name="notices-api"),
    path("api/v1/activity/", views.activity_api, name="activity-api"),
    path("api/v1/health/", views.health_api, name="health-api"),
    path("exports/<str:name>/", views.export_download, name="export-download"),
    path("machines/", views.machine_list_page, name="machine-list-page"),
    path("schedule/", views.schedule_page, name="schedule-page"),
    path("dashboard/", views.dashboard_page, name="dashboard-page"),
    path("members/", views.member_directory_page, name="member-directory-page"),
]
