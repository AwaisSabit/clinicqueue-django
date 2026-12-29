from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from clinic.models import Appointment
from clinic.queue import (
    call_next, estimated_wait_minutes, patients_ahead, queue_position,
    todays_queue, waiting_queue,
)

from .helpers import make_appointment, make_doctor


class QueueOrderingTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.doctor = make_doctor(avg=10)

    def test_urgent_waiting_comes_before_normal(self):
        make_appointment(doctor=self.doctor, token=1, status="waiting")
        urgent = make_appointment(doctor=self.doctor, token=5, status="waiting", priority="urgent")
        self.assertEqual(waiting_queue(self.doctor, self.today).first(), urgent)

    def test_normal_waiting_in_token_order(self):
        make_appointment(doctor=self.doctor, token=3, status="waiting")
        first = make_appointment(doctor=self.doctor, token=2, status="waiting")
        self.assertEqual(waiting_queue(self.doctor, self.today).first(), first)

    def test_todays_queue_excludes_finished(self):
        make_appointment(doctor=self.doctor, token=1, status="completed")
        make_appointment(doctor=self.doctor, token=2, status="cancelled")
        waiting = make_appointment(doctor=self.doctor, token=3, status="waiting")
        self.assertEqual(list(todays_queue(self.doctor, self.today)), [waiting])

    def test_call_next_picks_urgent_first(self):
        make_appointment(doctor=self.doctor, token=1, status="waiting")
        urgent = make_appointment(doctor=self.doctor, token=4, status="waiting", priority="urgent")
        called = call_next(self.doctor, self.today)
        self.assertEqual(called.pk, urgent.pk)
        self.assertEqual(called.status, Appointment.Status.IN_CONSULTATION)

    def test_call_next_ignores_booked_not_checked_in(self):
        make_appointment(doctor=self.doctor, token=1, status="booked", priority="urgent")
        waiting = make_appointment(doctor=self.doctor, token=2, status="waiting")
        self.assertEqual(call_next(self.doctor, self.today).pk, waiting.pk)

    def test_call_next_with_empty_queue_raises(self):
        with self.assertRaises(ValidationError):
            call_next(self.doctor, self.today)

    def test_call_next_refuses_second_consultation(self):
        make_appointment(doctor=self.doctor, token=1, status="in_consultation")
        make_appointment(doctor=self.doctor, token=2, status="waiting")
        with self.assertRaises(ValidationError):
            call_next(self.doctor, self.today)

    def test_call_next_sets_started_timestamp(self):
        make_appointment(doctor=self.doctor, token=1, status="waiting")
        called = call_next(self.doctor, self.today)
        self.assertIsNotNone(called.consultation_started_at)


class WaitEstimateTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.doctor = make_doctor(avg=10)

    def test_first_in_queue_waits_zero(self):
        appt = make_appointment(doctor=self.doctor, token=1, status="waiting")
        self.assertEqual(patients_ahead(appt), 0)
        self.assertEqual(estimated_wait_minutes(appt), 0)
        self.assertEqual(queue_position(appt), 1)

    def test_wait_is_people_ahead_times_average(self):
        make_appointment(doctor=self.doctor, token=1, status="waiting")
        make_appointment(doctor=self.doctor, token=2, status="waiting")
        third = make_appointment(doctor=self.doctor, token=3, status="waiting")
        self.assertEqual(patients_ahead(third), 2)
        self.assertEqual(estimated_wait_minutes(third), 20)
        self.assertEqual(queue_position(third), 3)

    def test_urgent_patient_jumps_normal_queue_in_estimate(self):
        make_appointment(doctor=self.doctor, token=1, status="waiting")
        make_appointment(doctor=self.doctor, token=2, status="waiting")
        urgent = make_appointment(doctor=self.doctor, token=9, status="waiting", priority="urgent")
        self.assertEqual(patients_ahead(urgent), 0)
        self.assertEqual(estimated_wait_minutes(urgent), 0)

    def test_normal_patient_counts_urgent_ahead(self):
        make_appointment(doctor=self.doctor, token=9, status="waiting", priority="urgent")
        normal = make_appointment(doctor=self.doctor, token=1, status="waiting")
        self.assertEqual(patients_ahead(normal), 1)
        self.assertEqual(estimated_wait_minutes(normal), 10)

    def test_finished_patient_has_no_wait_or_position(self):
        appt = make_appointment(doctor=self.doctor, token=1, status="completed")
        self.assertEqual(estimated_wait_minutes(appt), 0)
        self.assertIsNone(queue_position(appt))

    def test_in_consultation_has_no_wait(self):
        make_appointment(doctor=self.doctor, token=1, status="waiting")
        appt = make_appointment(doctor=self.doctor, token=2, status="in_consultation")
        self.assertEqual(estimated_wait_minutes(appt), 0)
        self.assertIsNone(queue_position(appt))

    def test_other_doctor_queue_does_not_count(self):
        other = make_doctor()
        make_appointment(doctor=other, token=1, status="waiting")
        appt = make_appointment(doctor=self.doctor, token=5, status="waiting")
        self.assertEqual(patients_ahead(appt), 0)

    def test_estimate_uses_doctor_average(self):
        slow = make_doctor(avg=25)
        make_appointment(doctor=slow, token=1, status="waiting")
        second = make_appointment(doctor=slow, token=2, status="waiting")
        self.assertEqual(estimated_wait_minutes(second), 25)
