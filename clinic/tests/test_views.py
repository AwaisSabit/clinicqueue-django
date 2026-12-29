from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from clinic.models import Appointment

from .helpers import make_appointment, make_doctor, make_patient, make_staff


class DashboardTests(TestCase):
    def test_dashboard_loads_when_empty(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "waiting room is clear")
        self.assertContains(response, "No consultations have finished yet")

    def test_dashboard_counts_today_only(self):
        doctor = make_doctor()
        make_appointment(doctor=doctor, token=1, status="waiting")
        make_appointment(doctor=doctor, token=2, status="completed")
        from datetime import timedelta
        make_appointment(
            doctor=doctor, token=1, status="waiting",
            day=timezone.localdate() - timedelta(days=1),
        )
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["counts"]["waiting"], 1)
        self.assertEqual(response.context["counts"]["completed"], 1)
        self.assertEqual(response.context["counts"]["total"], 2)

    def test_dashboard_excludes_inactive_doctors(self):
        make_doctor(name="Active One")
        inactive = make_doctor(name="Inactive One", active=False)
        make_appointment(doctor=inactive, token=1, status="waiting")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["doctors_today"], 1)
        self.assertEqual(response.context["counts"]["waiting"], 0)


class DoctorPageTests(TestCase):
    def test_doctor_list_loads_and_shows_fee(self):
        make_doctor(name="Ayesha Khan", consultation_fee=3000)
        response = self.client.get(reverse("doctor_list"))
        self.assertContains(response, "Dr. Ayesha Khan")
        self.assertContains(response, "Rs. 3000")

    def test_doctor_list_search(self):
        make_doctor(name="Ayesha Khan", specialty="Cardiologist")
        make_doctor(name="Bilal Ahmed", specialty="General Physician")
        response = self.client.get(reverse("doctor_list"), {"q": "cardio"})
        self.assertContains(response, "Ayesha Khan")
        self.assertNotContains(response, "Bilal Ahmed")

    def test_doctor_detail_shows_schedule(self):
        doctor = make_doctor(name="Fatima Noor")
        response = self.client.get(reverse("doctor_detail", args=[doctor.pk]))
        self.assertContains(response, "Weekly schedule")
        self.assertContains(response, "Daily capacity")

    def test_missing_doctor_is_404(self):
        response = self.client.get(reverse("doctor_detail", args=[99999]))
        self.assertEqual(response.status_code, 404)


class BookingViewTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor(capacity=5)
        self.today = timezone.localdate()

    def payload(self, **overrides):
        data = {
            "full_name": "Sana Iqbal", "phone": "03001110002", "age": 31,
            "gender": "female", "city": "Lahore", "doctor": self.doctor.pk,
            "appointment_date": self.today.isoformat(),
            "priority": "normal", "reason": "Fever",
        }
        data.update(overrides)
        return data

    def test_booking_page_loads(self):
        self.assertEqual(self.client.get(reverse("book")).status_code, 200)

    def test_public_booking_creates_appointment_with_token(self):
        response = self.client.post(reverse("book"), self.payload())
        appt = Appointment.objects.get()
        self.assertEqual(appt.token_number, 1)
        self.assertRedirects(response, reverse("booking_success", args=[appt.pk]))

    def test_booking_success_shows_token(self):
        self.client.post(reverse("book"), self.payload())
        appt = Appointment.objects.get()
        response = self.client.get(reverse("booking_success", args=[appt.pk]))
        self.assertContains(response, "Booking confirmed")
        self.assertContains(response, "token")

    def test_past_date_is_rejected(self):
        from datetime import timedelta
        past = (self.today - timedelta(days=1)).isoformat()
        response = self.client.post(reverse("book"), self.payload(appointment_date=past))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Appointment.objects.count(), 0)

    def test_full_day_booking_shows_error(self):
        small = make_doctor(capacity=1)
        make_appointment(doctor=small, token=1)
        response = self.client.post(
            reverse("book"), self.payload(doctor=small.pk, phone="03001119999")
        )
        self.assertContains(response, "fully booked")
        self.assertEqual(Appointment.objects.filter(doctor=small).count(), 1)


class StaffPermissionTests(TestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.appt = make_appointment(doctor=self.doctor, token=1)
        self.staff = make_staff()

    def test_appointment_list_redirects_when_logged_out(self):
        response = self.client.get(reverse("appointment_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_appointment_detail_redirects_when_logged_out(self):
        response = self.client.get(reverse("appointment_detail", args=[self.appt.pk]))
        self.assertEqual(response.status_code, 302)

    def test_queue_actions_redirect_when_logged_out(self):
        for name in ("check_in", "start_consultation", "complete_appointment",
                     "cancel_appointment", "no_show_appointment"):
            response = self.client.post(reverse(name, args=[self.appt.pk]))
            self.assertEqual(response.status_code, 302, name)
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, Appointment.Status.BOOKED)

    def test_call_next_redirects_when_logged_out(self):
        response = self.client.post(reverse("call_next", args=[self.doctor.pk]))
        self.assertEqual(response.status_code, 302)

    def test_csv_redirects_when_logged_out(self):
        response = self.client.get(reverse("export_appointments_csv"))
        self.assertEqual(response.status_code, 302)

    def test_non_staff_user_cannot_use_queue_actions(self):
        from django.contrib.auth import get_user_model
        get_user_model().objects.create_user(username="patient1", password="test-pass-123")
        self.client.login(username="patient1", password="test-pass-123")
        response = self.client.post(reverse("check_in", args=[self.appt.pk]))
        self.assertEqual(response.status_code, 302)
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, Appointment.Status.BOOKED)

    def test_staff_can_check_in_and_call_next(self):
        self.client.login(username="frontdesk", password="test-pass-123")
        self.client.post(reverse("check_in", args=[self.appt.pk]))
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, Appointment.Status.WAITING)
        self.client.post(reverse("call_next", args=[self.doctor.pk]))
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, Appointment.Status.IN_CONSULTATION)
        self.client.post(reverse("complete_appointment", args=[self.appt.pk]))
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, Appointment.Status.COMPLETED)

    def test_staff_invalid_transition_shows_error_not_crash(self):
        self.client.login(username="frontdesk", password="test-pass-123")
        response = self.client.post(
            reverse("complete_appointment", args=[self.appt.pk]), follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.appt.refresh_from_db()
        self.assertEqual(self.appt.status, Appointment.Status.BOOKED)

    def test_queue_board_is_public_but_hides_actions(self):
        response = self.client.get(reverse("queue_board", args=[self.doctor.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Call next patient")
        self.assertContains(response, "Staff")

    def test_queue_board_shows_actions_to_staff(self):
        self.client.login(username="frontdesk", password="test-pass-123")
        response = self.client.get(reverse("queue_board", args=[self.doctor.pk]))
        self.assertContains(response, "Call next patient")

    def test_login_page_loads(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "Staff login")

    def test_favicon_route_points_to_svg(self):
        response = self.client.get("/favicon.ico")
        self.assertEqual(response.status_code, 302)
        self.assertIn("favicon.svg", response.url)
