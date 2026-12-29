from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from clinic.models import Appointment, Doctor, DoctorSchedule, Patient

_counter = [0]


def make_doctor(name=None, active=True, avg=10, capacity=3, weekday=None, **kwargs):
    _counter[0] += 1
    doctor = Doctor.objects.create(
        full_name=name or f"Doctor {_counter[0]}",
        specialty=kwargs.pop("specialty", "General Physician"),
        department=kwargs.pop("department", "General Medicine"),
        consultation_fee=kwargs.pop("consultation_fee", 1500),
        average_consultation_minutes=avg,
        is_active=active,
        **kwargs,
    )
    today = timezone.localdate()
    DoctorSchedule.objects.create(
        doctor=doctor,
        weekday=today.weekday() if weekday is None else weekday,
        start_time=time(9, 0), end_time=time(14, 0),
        slot_minutes=15, daily_capacity=capacity,
    )
    return doctor


def make_patient(name=None, phone=None, **kwargs):
    _counter[0] += 1
    return Patient.objects.create(
        full_name=name or f"Patient {_counter[0]}",
        phone=phone or f"0300999{_counter[0]:04d}",
        age=kwargs.pop("age", 30), city=kwargs.pop("city", "Lahore"),
        **kwargs,
    )


def make_appointment(doctor=None, patient=None, day=None, token=1,
                     status=Appointment.Status.BOOKED,
                     priority=Appointment.Priority.NORMAL, **kwargs):
    return Appointment.objects.create(
        doctor=doctor or make_doctor(),
        patient=patient or make_patient(),
        appointment_date=day or timezone.localdate(),
        token_number=token, status=status, priority=priority,
        **kwargs,
    )


def make_staff(username="frontdesk", password="test-pass-123"):
    return get_user_model().objects.create_user(
        username=username, password=password, is_staff=True
    )


def tomorrow():
    return timezone.localdate() + timedelta(days=1)
