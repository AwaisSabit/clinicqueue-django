from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from clinic.booking import book_appointment, get_or_create_patient, next_token_number, places_left
from clinic.models import Appointment, Patient

from .helpers import make_appointment, make_doctor, make_patient


class BookingTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.doctor = make_doctor(capacity=3)

    def test_first_booking_gets_token_one(self):
        appt = book_appointment(make_patient(), self.doctor, self.today)
        self.assertEqual(appt.token_number, 1)
        self.assertEqual(appt.status, Appointment.Status.BOOKED)

    def test_tokens_increase_per_doctor_day(self):
        tokens = [
            book_appointment(make_patient(), self.doctor, self.today).token_number
            for _ in range(3)
        ]
        self.assertEqual(tokens, [1, 2, 3])

    def test_tokens_are_separate_per_doctor(self):
        other = make_doctor(capacity=3)
        book_appointment(make_patient(), self.doctor, self.today)
        appt = book_appointment(make_patient(), other, self.today)
        self.assertEqual(appt.token_number, 1)

    def test_capacity_limit_is_enforced(self):
        for _ in range(3):
            book_appointment(make_patient(), self.doctor, self.today)
        with self.assertRaises(ValidationError):
            book_appointment(make_patient(), self.doctor, self.today)

    def test_cancelled_appointment_frees_a_place(self):
        appts = [book_appointment(make_patient(), self.doctor, self.today) for _ in range(3)]
        appts[0].cancel()
        self.assertEqual(places_left(self.doctor, self.today), 1)
        appt = book_appointment(make_patient(), self.doctor, self.today)
        self.assertEqual(appt.token_number, 4)

    def test_booking_inactive_doctor_is_rejected(self):
        inactive = make_doctor(active=False)
        with self.assertRaises(ValidationError):
            book_appointment(make_patient(), inactive, self.today)

    def test_booking_day_without_session_is_rejected(self):
        day = self.today + timedelta(days=1)
        while day.weekday() == self.today.weekday():
            day += timedelta(days=1)
        with self.assertRaises(ValidationError):
            book_appointment(make_patient(), self.doctor, day)

    def test_duplicate_active_booking_is_rejected(self):
        patient = make_patient()
        book_appointment(patient, self.doctor, self.today)
        with self.assertRaises(ValidationError):
            book_appointment(patient, self.doctor, self.today)

    def test_rebooking_after_cancellation_is_allowed(self):
        patient = make_patient()
        first = book_appointment(patient, self.doctor, self.today)
        first.cancel()
        second = book_appointment(patient, self.doctor, self.today)
        self.assertEqual(second.token_number, 2)

    def test_urgent_priority_is_stored(self):
        appt = book_appointment(
            make_patient(), self.doctor, self.today,
            priority=Appointment.Priority.URGENT, reason="High fever",
        )
        self.assertTrue(appt.is_urgent)
        self.assertEqual(appt.reason, "High fever")

    def test_next_token_after_existing_appointments(self):
        make_appointment(doctor=self.doctor, token=7)
        self.assertEqual(next_token_number(self.doctor, self.today), 8)

    def test_places_left_never_negative(self):
        for token in range(1, 6):
            make_appointment(doctor=self.doctor, token=token)
        self.assertEqual(places_left(self.doctor, self.today), 0)


class PatientLookupTests(TestCase):
    def test_creates_new_patient(self):
        patient, created = get_or_create_patient("Sana Iqbal", "03001110002", age=31)
        self.assertTrue(created)
        self.assertEqual(Patient.objects.count(), 1)
        self.assertEqual(patient.full_name, "Sana Iqbal")

    def test_same_phone_returns_existing_patient(self):
        first, _ = get_or_create_patient("Sana Iqbal", "03001110002")
        second, created = get_or_create_patient("Sana I.", "0300 111-0002")
        self.assertFalse(created)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Patient.objects.count(), 1)

    def test_invalid_phone_is_rejected(self):
        with self.assertRaises(ValidationError):
            get_or_create_patient("Bad Phone", "123")
