import csv
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .booking import book_appointment, get_or_create_patient, places_left
from .forms import AppointmentFilterForm, BookingForm
from .models import Appointment, Doctor
from .queue import call_next, estimated_wait_minutes, queue_position, todays_queue

staff_required = user_passes_test(lambda user: user.is_staff, login_url="login")


def dashboard(request):
    """Today at a glance. Every number is for today and for active
    doctors only, so the cards are directly comparable."""
    today = timezone.localdate()
    scheduled_today = Doctor.objects.filter(
        is_active=True, schedules__weekday=today.weekday(), schedules__is_active=True
    ).distinct()
    todays = Appointment.objects.filter(
        appointment_date=today, doctor__is_active=True
    )
    counts = todays.aggregate(
        booked=Count("id", filter=Q(status=Appointment.Status.BOOKED)),
        waiting=Count("id", filter=Q(status=Appointment.Status.WAITING)),
        in_consultation=Count("id", filter=Q(status=Appointment.Status.IN_CONSULTATION)),
        completed=Count("id", filter=Q(status=Appointment.Status.COMPLETED)),
        cancelled=Count("id", filter=Q(status=Appointment.Status.CANCELLED)),
        no_show=Count("id", filter=Q(status=Appointment.Status.NO_SHOW)),
        urgent_waiting=Count(
            "id",
            filter=Q(status=Appointment.Status.WAITING, priority=Appointment.Priority.URGENT),
        ),
        total=Count("id"),
    )
    doctor_rows = []
    for doctor in scheduled_today.order_by("full_name"):
        queue = list(todays_queue(doctor, today))
        doctor_rows.append({
            "doctor": doctor,
            "waiting": sum(1 for a in queue if a.status == Appointment.Status.WAITING),
            "in_consultation": [a for a in queue if a.status == Appointment.Status.IN_CONSULTATION],
            "next_waiting": next((a for a in queue if a.status == Appointment.Status.WAITING), None),
            "places_left": places_left(doctor, today),
            "capacity": doctor.daily_capacity_on(today),
        })
    recent = (
        todays.select_related("patient", "doctor")
        .order_by("-created_at")[:8]
    )
    return render(request, "clinic/dashboard.html", {
        "today": today,
        "doctors_today": scheduled_today.count(),
        "counts": counts,
        "doctor_rows": doctor_rows,
        "recent": recent,
    })


def doctor_list(request):
    doctors = Doctor.objects.prefetch_related("schedules").order_by("-is_active", "full_name")
    query = request.GET.get("q", "").strip()
    department = request.GET.get("department", "").strip()
    if query:
        doctors = doctors.filter(
            Q(full_name__icontains=query) | Q(specialty__icontains=query)
            | Q(department__icontains=query)
        )
    if department:
        doctors = doctors.filter(department=department)
    departments = (
        Doctor.objects.filter(is_active=True)
        .values_list("department", flat=True).distinct().order_by("department")
    )
    today = timezone.localdate()
    rows = [
        {"doctor": d, "scheduled_today": d.is_scheduled_on(today),
         "places_left": places_left(d, today) if d.is_scheduled_on(today) else None}
        for d in doctors
    ]
    return render(request, "clinic/doctor_list.html", {
        "rows": rows, "departments": departments,
        "query": query, "department": department, "today": today,
    })


def doctor_detail(request, pk):
    doctor = get_object_or_404(Doctor.objects.prefetch_related("schedules"), pk=pk)
    today = timezone.localdate()
    queue = [
        {"appointment": a, "position": queue_position(a),
         "wait_minutes": estimated_wait_minutes(a)}
        for a in todays_queue(doctor, today)
    ]
    return render(request, "clinic/doctor_detail.html", {
        "doctor": doctor, "schedules": doctor.schedules.all(),
        "today": today, "queue": queue,
        "scheduled_today": doctor.is_scheduled_on(today),
        "places_left": places_left(doctor, today) if doctor.is_scheduled_on(today) else None,
    })
