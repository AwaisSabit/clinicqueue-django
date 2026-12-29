import csv
import io
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .helpers import make_appointment, make_doctor, make_patient, make_staff


class CsvExportTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.doctor = make_doctor(name="Bilal Ahmed", consultation_fee=1500)
        make_staff()
        self.client.login(username="frontdesk", password="test-pass-123")

    def rows(self, response):
        return list(csv.reader(io.StringIO(response.content.decode())))

    def test_csv_has_header_and_rows_for_today(self):
        make_appointment(doctor=self.doctor, token=1, reason="Fever")
        make_appointment(doctor=self.doctor, token=2, status="waiting", priority="urgent")
        response = self.client.get(reverse("export_appointments_csv"))
        self.assertEqual(response["Content-Type"], "text/csv")
        rows = self.rows(response)
        self.assertEqual(rows[0][0], "token")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][0], "1")
        self.assertIn("Dr. Bilal Ahmed", rows[1])
        self.assertEqual(rows[2][7], "Urgent")

    def test_csv_for_a_specific_date(self):
        yesterday = self.today - timedelta(days=1)
        make_appointment(doctor=self.doctor, token=1, day=yesterday, status="completed")
        make_appointment(doctor=self.doctor, token=1)
        response = self.client.get(
            reverse("export_appointments_csv"), {"date": yesterday.isoformat()}
        )
        rows = self.rows(response)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][5], yesterday.isoformat())

    def test_csv_filename_contains_date(self):
        response = self.client.get(reverse("export_appointments_csv"))
        self.assertIn(f"appointments-{self.today.isoformat()}.csv",
                      response["Content-Disposition"])

    def test_csv_bad_date_redirects_with_message(self):
        response = self.client.get(reverse("export_appointments_csv"), {"date": "not-a-date"})
        self.assertRedirects(response, reverse("appointment_list"))


class AppointmentSearchTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.doctor = make_doctor(name="Ayesha Khan")
        self.other = make_doctor(name="Bilal Ahmed")
        make_staff()
        self.client.login(username="frontdesk", password="test-pass-123")
        make_appointment(
            doctor=self.doctor, token=1, status="waiting",
            patient=make_patient(name="Sana Iqbal", phone="03001110002"),
            reason="Chest pain",
        )
        make_appointment(
            doctor=self.other, token=1, status="completed",
            patient=make_patient(name="Omar Farooq", phone="03001110009"),
            reason="Fever",
        )

    def test_search_by_patient_name(self):
        response = self.client.get(reverse("appointment_list"), {"q": "Sana"})
        self.assertContains(response, "Sana Iqbal")
        self.assertNotContains(response, "Omar Farooq")

    def test_search_by_phone(self):
        response = self.client.get(reverse("appointment_list"), {"q": "03001110009"})
        self.assertContains(response, "Omar Farooq")
        self.assertNotContains(response, "Sana Iqbal")

    def test_filter_by_status(self):
        response = self.client.get(reverse("appointment_list"), {"status": "waiting"})
        self.assertContains(response, "Sana Iqbal")
        self.assertNotContains(response, "Omar Farooq")

    def test_filter_by_doctor(self):
        response = self.client.get(reverse("appointment_list"), {"doctor": self.other.pk})
        self.assertContains(response, "Omar Farooq")
        self.assertNotContains(response, "Sana Iqbal")

    def test_filter_by_date(self):
        response = self.client.get(
            reverse("appointment_list"),
            {"date": (self.today - timedelta(days=3)).isoformat()},
        )
        self.assertNotContains(response, "Sana Iqbal")
        self.assertContains(response, "No appointments match")

    def test_detail_page_shows_patient_and_wait(self):
        from clinic.models import Appointment
        appt = Appointment.objects.get(patient__full_name="Sana Iqbal")
        response = self.client.get(reverse("appointment_detail", args=[appt.pk]))
        self.assertContains(response, "Sana Iqbal")
        self.assertContains(response, "03001110002")
