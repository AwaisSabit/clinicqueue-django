from datetime import time

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from clinic.models import Appointment, DoctorSchedule, Patient

from .helpers import make_appointment, make_doctor, make_patient


class DoctorTests(TestCase):
    def test_display_name_adds_dr_prefix(self):
        self.assertEqual(make_doctor(name="Ayesha Khan").display_name, "Dr. Ayesha Khan")

    def test_str_includes_specialty(self):
        self.assertIn("General Physician", str(make_doctor()))

    def test_scheduled_today_when_session_exists(self):
        self.assertTrue(make_doctor().is_scheduled_on(timezone.localdate()))

    def test_not_scheduled_on_other_weekday(self):
        doctor = make_doctor(weekday=(timezone.localdate().weekday() + 1) % 7)
        self.assertFalse(doctor.is_scheduled_on(timezone.localdate()))

    def test_inactive_doctor_is_not_scheduled(self):
        self.assertFalse(make_doctor(active=False).is_scheduled_on(timezone.localdate()))

    def test_daily_capacity_comes_from_schedule(self):
        self.assertEqual(make_doctor(capacity=17).daily_capacity_on(timezone.localdate()), 17)

    def test_daily_capacity_zero_without_session(self):
        doctor = make_doctor(weekday=(timezone.localdate().weekday() + 2) % 7)
        self.assertEqual(doctor.daily_capacity_on(timezone.localdate()), 0)


class ScheduleTests(TestCase):
    def test_slot_count_divides_session(self):
        schedule = make_doctor().schedules.first()  # 09:00-14:00, 15 minute slots
        self.assertEqual(schedule.session_minutes, 300)
        self.assertEqual(schedule.slot_count, 20)

    def test_end_before_start_is_invalid(self):
        doctor = make_doctor()
        schedule = DoctorSchedule(
            doctor=doctor, weekday=0, start_time=time(12, 0),
            end_time=time(11, 0), slot_minutes=15, daily_capacity=10,
        )
        with self.assertRaises(ValidationError):
            schedule.full_clean()

    def test_slot_longer_than_session_is_invalid(self):
        doctor = make_doctor()
        schedule = DoctorSchedule(
            doctor=doctor, weekday=1, start_time=time(9, 0),
            end_time=time(9, 30), slot_minutes=60, daily_capacity=10,
        )
        with self.assertRaises(ValidationError):
            schedule.full_clean()

    def test_overlapping_session_is_invalid(self):
        doctor = make_doctor()
        schedule = DoctorSchedule(
            doctor=doctor, weekday=timezone.localdate().weekday(),
            start_time=time(10, 0), end_time=time(12, 0),
            slot_minutes=15, daily_capacity=10,
        )
        with self.assertRaises(ValidationError):
            schedule.full_clean()

    def test_same_start_twice_breaks_unique_constraint(self):
        doctor = make_doctor()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DoctorSchedule.objects.create(
                    doctor=doctor, weekday=timezone.localdate().weekday(),
                    start_time=time(9, 0), end_time=time(10, 0),
                    slot_minutes=15, daily_capacity=5,
                )


class PatientTests(TestCase):
    def test_phone_is_cleaned_of_spaces_and_dashes(self):
        patient = Patient(full_name="Test", phone="0300 123-4567")
        patient.full_clean()
        self.assertEqual(patient.phone, "03001234567")

    def test_short_phone_is_invalid(self):
        patient = Patient(full_name="Test", phone="12345")
        with self.assertRaises(ValidationError):
            patient.full_clean()

    def test_phone_must_be_unique(self):
        make_patient(phone="03001112222")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_patient(phone="03001112222")


class AppointmentModelTests(TestCase):
    def test_token_unique_per_doctor_and_day(self):
        doctor = make_doctor()
        make_appointment(doctor=doctor, token=1)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_appointment(doctor=doctor, token=1)

    def test_same_token_allowed_for_different_doctors(self):
        make_appointment(token=1)
        make_appointment(token=1)
        self.assertEqual(Appointment.objects.count(), 2)

    def test_is_urgent_flag(self):
        appt = make_appointment(priority=Appointment.Priority.URGENT)
        self.assertTrue(appt.is_urgent)

    def test_check_in_sets_timestamp(self):
        appt = make_appointment()
        appt.check_in()
        appt.refresh_from_db()
        self.assertEqual(appt.status, Appointment.Status.WAITING)
        self.assertIsNotNone(appt.checked_in_at)

    def test_full_happy_path(self):
        appt = make_appointment()
        appt.check_in()
        appt.start_consultation()
        appt.complete()
        self.assertEqual(appt.status, Appointment.Status.COMPLETED)
        self.assertIsNotNone(appt.consultation_started_at)
        self.assertIsNotNone(appt.completed_at)

    def test_cannot_complete_before_consultation(self):
        appt = make_appointment()
        with self.assertRaises(ValidationError):
            appt.complete()

    def test_cannot_check_in_twice(self):
        appt = make_appointment()
        appt.check_in()
        with self.assertRaises(ValidationError):
            appt.check_in()

    def test_cannot_cancel_during_consultation(self):
        appt = make_appointment(status=Appointment.Status.IN_CONSULTATION)
        with self.assertRaises(ValidationError):
            appt.cancel()

    def test_completed_is_final(self):
        appt = make_appointment(status=Appointment.Status.COMPLETED)
        for action in (appt.check_in, appt.cancel, appt.mark_no_show, appt.complete):
            with self.assertRaises(ValidationError):
                action()

    def test_cancel_from_booked_and_waiting(self):
        first = make_appointment(token=1)
        first.cancel()
        self.assertEqual(first.status, Appointment.Status.CANCELLED)
        second = make_appointment(token=2, status=Appointment.Status.WAITING)
        second.cancel()
        self.assertEqual(second.status, Appointment.Status.CANCELLED)

    def test_no_show_from_waiting(self):
        appt = make_appointment(status=Appointment.Status.WAITING)
        appt.mark_no_show()
        self.assertEqual(appt.status, Appointment.Status.NO_SHOW)
