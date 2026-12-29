"""Booking rules: schedule, daily capacity and token numbers."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max

from .models import Appointment, Doctor, Patient


def next_token_number(doctor, day):
    highest = Appointment.objects.filter(
        doctor=doctor, appointment_date=day
    ).aggregate(highest=Max("token_number"))["highest"]
    return (highest or 0) + 1


def booked_count(doctor, day):
    """Appointments counting toward capacity (cancelled ones free a place)."""
    return Appointment.objects.filter(
        doctor=doctor, appointment_date=day
    ).exclude(status=Appointment.Status.CANCELLED).count()


def places_left(doctor, day):
    return max(doctor.daily_capacity_on(day) - booked_count(doctor, day), 0)


@transaction.atomic
def book_appointment(patient, doctor, day, priority=Appointment.Priority.NORMAL, reason=""):
    # Lock the doctor row so two bookings at the same moment cannot
    # take the same token or both slip past the capacity check.
    doctor = Doctor.objects.select_for_update().get(pk=doctor.pk)
    if not doctor.is_active:
        raise ValidationError(f"{doctor.display_name} is not taking appointments right now.")
    if not doctor.is_scheduled_on(day):
        raise ValidationError(
            f"{doctor.display_name} has no clinic session on {day:%A} {day:%d %b %Y}."
        )
    capacity = doctor.daily_capacity_on(day)
    if booked_count(doctor, day) >= capacity:
        raise ValidationError(
            f"{doctor.display_name} is fully booked on {day:%d %b %Y} "
            f"(daily capacity {capacity}). Please pick another day or doctor."
        )
    duplicate = Appointment.objects.filter(
        patient=patient, doctor=doctor, appointment_date=day,
        status__in=[
            Appointment.Status.BOOKED,
            Appointment.Status.WAITING,
            Appointment.Status.IN_CONSULTATION,
        ],
    ).exists()
    if duplicate:
        raise ValidationError("This patient already has an active appointment with this doctor that day.")
    return Appointment.objects.create(
        patient=patient,
        doctor=doctor,
        appointment_date=day,
        token_number=next_token_number(doctor, day),
        priority=priority,
        reason=reason,
    )


def get_or_create_patient(full_name, phone, age=None, gender="", city=""):
    patient = Patient(full_name=full_name, phone=phone, age=age, gender=gender, city=city)
    # clean() normalises and validates the phone format. full_clean()
    # would also reject the phone for already existing, which is the
    # returning-patient case this function exists to handle.
    patient.clean()
    if age is not None and not 0 <= age <= 130:
        raise ValidationError({"age": "Enter a realistic age."})
    existing = Patient.objects.filter(phone=patient.phone).first()
    if existing:
        return existing, False
    patient.save()
    return patient, True
