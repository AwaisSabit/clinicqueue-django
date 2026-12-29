from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from clinic.models import Appointment, Doctor, DoctorSchedule, Patient


class SeedDemoTests(TestCase):
    def run_seed(self):
        out = StringIO()
        call_command("seed_demo", stdout=out)
        return out.getvalue()

    def test_seed_creates_demo_data(self):
        output = self.run_seed()
        self.assertEqual(Doctor.objects.count(), 6)
        self.assertEqual(Patient.objects.count(), 12)
        self.assertGreater(Appointment.objects.count(), 10)
        self.assertIn("staff / clinic1234", output)

    def test_seed_creates_staff_user_who_can_log_in(self):
        self.run_seed()
        user = get_user_model().objects.get(username="staff")
        self.assertTrue(user.is_staff)
        self.assertTrue(self.client.login(username="staff", password="clinic1234"))

    def test_seed_is_idempotent(self):
        self.run_seed()
        counts = (
            Doctor.objects.count(), Patient.objects.count(),
            Appointment.objects.count(), DoctorSchedule.objects.count(),
            get_user_model().objects.count(),
        )
        self.run_seed()
        self.assertEqual(counts, (
            Doctor.objects.count(), Patient.objects.count(),
            Appointment.objects.count(), DoctorSchedule.objects.count(),
            get_user_model().objects.count(),
        ))

    def test_seed_has_one_inactive_doctor(self):
        self.run_seed()
        self.assertEqual(Doctor.objects.filter(is_active=False).count(), 1)
        self.assertEqual(Doctor.objects.filter(is_active=True).count(), 5)

    def test_seed_today_queue_has_every_main_status(self):
        self.run_seed()
        statuses = set(
            Appointment.objects.filter(appointment_date=timezone.localdate())
            .values_list("status", flat=True)
        )
        self.assertTrue(
            {"booked", "waiting", "in_consultation", "completed", "cancelled", "no_show"}
            <= statuses
        )

    def test_seeded_dashboard_shows_today_numbers(self):
        self.run_seed()
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        # Five active doctors, all with Monday-Saturday sessions. On a
        # Sunday none are scheduled, so only assert the queue numbers
        # that hold on the seeded day itself.
        if timezone.localdate().weekday() != 6:
            self.assertEqual(response.context["doctors_today"], 5)
        self.assertEqual(response.context["counts"]["waiting"], 6)
        self.assertEqual(response.context["counts"]["in_consultation"], 2)
        self.assertEqual(response.context["counts"]["completed"], 4)
