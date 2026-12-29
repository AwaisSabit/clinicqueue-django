from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("doctors/", views.doctor_list, name="doctor_list"),
    path("doctors/<int:pk>/", views.doctor_detail, name="doctor_detail"),
    path("doctors/<int:doctor_pk>/queue/", views.queue_board, name="queue_board"),
    path("doctors/<int:doctor_pk>/call-next/", views.call_next_patient, name="call_next"),
    path("book/", views.book, name="book"),
    path("booked/<int:pk>/", views.booking_success, name="booking_success"),
    path("appointments/", views.appointment_list, name="appointment_list"),
    path("appointments/<int:pk>/", views.appointment_detail, name="appointment_detail"),
    path("appointments/<int:pk>/check-in/", views.check_in, name="check_in"),
    path("appointments/<int:pk>/start/", views.start_consultation, name="start_consultation"),
    path("appointments/<int:pk>/complete/", views.complete_appointment, name="complete_appointment"),
    path("appointments/<int:pk>/cancel/", views.cancel_appointment, name="cancel_appointment"),
    path("appointments/<int:pk>/no-show/", views.no_show_appointment, name="no_show_appointment"),
    path("export/appointments.csv", views.export_appointments_csv, name="export_appointments_csv"),
]
