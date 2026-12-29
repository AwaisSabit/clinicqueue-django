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


def book(request):
    if request.method == "POST":
        form = BookingForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                patient, _created = get_or_create_patient(
                    full_name=data["full_name"], phone=data["phone"],
                    age=data["age"], gender=data["gender"], city=data["city"],
                )
                appointment = book_appointment(
                    patient=patient, doctor=data["doctor"],
                    day=data["appointment_date"], priority=data["priority"],
                    reason=data["reason"],
                )
            except ValidationError as exc:
                for message in exc.messages:
                    form.add_error(None, message)
            else:
                messages.success(
                    request,
                    f"Booked. Your token number is {appointment.token_number} "
                    f"for {appointment.doctor.display_name} on {appointment.appointment_date:%d %b %Y}.",
                )
                return redirect("booking_success", pk=appointment.pk)
    else:
        initial = {}
        doctor_id = request.GET.get("doctor")
        if doctor_id and Doctor.objects.filter(pk=doctor_id, is_active=True).exists():
            initial["doctor"] = doctor_id
        form = BookingForm(initial=initial)
    return render(request, "clinic/book.html", {"form": form})


def booking_success(request, pk):
    appointment = get_object_or_404(
        Appointment.objects.select_related("doctor"), pk=pk
    )
    return render(request, "clinic/booking_success.html", {
        "appointment": appointment,
        "position": queue_position(appointment),
        "wait_minutes": estimated_wait_minutes(appointment),
    })


@login_required
@staff_required
def appointment_list(request):
    form = AppointmentFilterForm(request.GET or None)
    appointments = Appointment.objects.select_related("patient", "doctor")
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            appointments = appointments.filter(
                Q(patient__full_name__icontains=data["q"])
                | Q(patient__phone__icontains=data["q"])
                | Q(reason__icontains=data["q"])
            )
        if data["status"]:
            appointments = appointments.filter(status=data["status"])
        if data["doctor"]:
            appointments = appointments.filter(doctor=data["doctor"])
        if data["date"]:
            appointments = appointments.filter(appointment_date=data["date"])
    appointments = appointments.order_by("-appointment_date", "doctor__full_name", "token_number")[:200]
    return render(request, "clinic/appointment_list.html", {
        "form": form, "appointments": appointments,
    })


@login_required
@staff_required
def appointment_detail(request, pk):
    appointment = get_object_or_404(
        Appointment.objects.select_related("patient", "doctor"), pk=pk
    )
    return render(request, "clinic/appointment_detail.html", {
        "appointment": appointment,
        "position": queue_position(appointment),
        "wait_minutes": estimated_wait_minutes(appointment),
    })


def queue_board(request, doctor_pk):
    doctor = get_object_or_404(Doctor, pk=doctor_pk)
    today = timezone.localdate()
    rows = [
        {"appointment": a, "position": queue_position(a),
         "wait_minutes": estimated_wait_minutes(a)}
        for a in todays_queue(doctor, today)
    ]
    finished = Appointment.objects.filter(
        doctor=doctor, appointment_date=today,
        status__in=[Appointment.Status.COMPLETED, Appointment.Status.CANCELLED,
                    Appointment.Status.NO_SHOW],
    ).select_related("patient").order_by("token_number")
    return render(request, "clinic/queue_board.html", {
        "doctor": doctor, "today": today, "rows": rows, "finished": finished,
        "scheduled_today": doctor.is_scheduled_on(today),
    })


def _staff_action(request, pk, action, success_text):
    appointment = get_object_or_404(Appointment, pk=pk)
    try:
        getattr(appointment, action)()
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, success_text.format(token=appointment.token_number))
    return redirect("queue_board", doctor_pk=appointment.doctor_id)


@login_required
@staff_required
@require_POST
def check_in(request, pk):
    return _staff_action(request, pk, "check_in", "Token {token} checked in and waiting.")


@login_required
@staff_required
@require_POST
def start_consultation(request, pk):
    return _staff_action(request, pk, "start_consultation", "Token {token} is now in consultation.")


@login_required
@staff_required
@require_POST
def complete_appointment(request, pk):
    return _staff_action(request, pk, "complete", "Token {token} marked completed.")


@login_required
@staff_required
@require_POST
def cancel_appointment(request, pk):
    return _staff_action(request, pk, "cancel", "Token {token} cancelled.")


@login_required
@staff_required
@require_POST
def no_show_appointment(request, pk):
    return _staff_action(request, pk, "mark_no_show", "Token {token} marked as no-show.")


@login_required
@staff_required
@require_POST
def call_next_patient(request, doctor_pk):
    doctor = get_object_or_404(Doctor, pk=doctor_pk)
    try:
        appointment = call_next(doctor, timezone.localdate())
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(
            request,
            f"Called token {appointment.token_number} ({appointment.patient.full_name}) "
            f"in to {doctor.display_name}.",
        )
    return redirect("queue_board", doctor_pk=doctor.pk)


@login_required
@staff_required
def export_appointments_csv(request):
    raw = request.GET.get("date", "")
    try:
        day = date.fromisoformat(raw) if raw else timezone.localdate()
    except ValueError:
        messages.error(request, "Use a date like 2026-12-29 for the CSV export.")
        return redirect("appointment_list")
    appointments = (
        Appointment.objects.filter(appointment_date=day)
        .select_related("patient", "doctor")
        .order_by("doctor__full_name", "token_number")
    )
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="appointments-{day.isoformat()}.csv"'
    writer = csv.writer(response)
    writer.writerow(["token", "patient", "phone", "doctor", "specialty", "date",
                     "status", "priority", "reason", "fee_pkr"])
    for a in appointments:
        writer.writerow([
            a.token_number, a.patient.full_name, a.patient.phone,
            a.doctor.display_name, a.doctor.specialty, a.appointment_date.isoformat(),
            a.get_status_display(), a.get_priority_display(), a.reason,
            a.doctor.consultation_fee,
        ])
    return response
