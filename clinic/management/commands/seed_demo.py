"""Create generic demo data. Safe to run more than once.

Doctors, schedules, patients and appointments are matched on natural
keys (name, phone, doctor + date + token), so a second run creates
nothing new. Demo dates are relative to today so the dashboard and
queue boards always show a realistic clinic day.
"""
from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from clinic.models import Appointment, Doctor, DoctorSchedule, Patient

DOCTORS = [
    # name, specialty, department, room, fee, avg minutes, active, capacity, start, end, slot
    ("Ayesha Khan", "Cardiologist", "Cardiology", "101", 3000, 12, True, 24, time(9, 0), time(14, 0), 15),
    ("Bilal Ahmed", "General Physician", "General Medicine", "102", 1500, 10, True, 30, time(9, 0), time(15, 0), 10),
    ("Fatima Noor", "Paediatrician", "Paediatrics", "103", 2000, 10, True, 26, time(10, 0), time(15, 0), 15),
    ("Hassan Raza", "Orthopaedic Surgeon", "Orthopaedics", "104", 3500, 15, True, 18, time(11, 0), time(16, 0), 20),
    ("Maryam Tariq", "Dermatologist", "Dermatology", "105", 2500, 10, True, 22, time(12, 0), time(17, 0), 15),
    ("Usman Ali", "ENT Specialist", "ENT", "106", 2200, 10, False, 20, time(9, 0), time(13, 0), 15),
]

PATIENTS = [
    ("Ahmed Raza", "03001110001", 42, "male", "Lahore"),
    ("Sana Iqbal", "03001110002", 31, "female", "Lahore"),
    ("Ali Hamza", "03001110003", 8, "male", "Kasur"),
    ("Zainab Bibi", "03001110004", 56, "female", "Sheikhupura"),
    ("Usman Ghani", "03001110005", 35, "male", "Lahore"),
    ("Hira Shahid", "03001110006", 27, "female", "Gujranwala"),
    ("Bilal Hussain", "03001110007", 63, "male", "Lahore"),
    ("Mahnoor Fatima", "03001110008", 19, "female", "Lahore"),
    ("Omar Farooq", "03001110009", 48, "male", "Faisalabad"),
    ("Iqra Aslam", "03001110010", 24, "female", "Lahore"),
    ("Hamza Tariq", "03001110011", 15, "male", "Lahore"),
    ("Noor Jahan", "03001110012", 70, "female", "Multan"),
]

# doctor name -> list of (patient phone, status, priority, reason) for today, in token order
TODAY = {
    "Ayesha Khan": [
        ("03001110001", "completed", "normal", "Chest pain follow-up"),
        ("03001110004", "completed", "normal", "Blood pressure review"),
        ("03001110007", "in_consultation", "normal", "ECG report discussion"),
        ("03001110009", "waiting", "urgent", "Severe palpitations"),
        ("03001110002", "waiting", "normal", "Routine heart check"),
        ("03001110005", "booked", "normal", "Cholesterol review"),
    ],
    "Bilal Ahmed": [
        ("03001110006", "completed", "normal", "Fever and flu"),
        ("03001110010", "in_consultation", "normal", "Stomach pain"),
        ("03001110008", "waiting", "normal", "Sore throat"),
        ("03001110011", "waiting", "urgent", "High fever since morning"),
        ("03001110003", "booked", "normal", "General check-up"),
        ("03001110012", "cancelled", "normal", "Weakness and dizziness"),
    ],
    "Fatima Noor": [
        ("03001110003", "completed", "normal", "Vaccination visit"),
        ("03001110008", "waiting", "normal", "Cough for three days"),
        ("03001110011", "booked", "normal", "Growth check"),
        ("03001110010", "no_show", "normal", "Ear pain"),
    ],
    "Hassan Raza": [
        ("03001110009", "waiting", "normal", "Knee pain"),
        ("03001110001", "booked", "normal", "Back pain review"),
    ],
    "Maryam Tariq": [
        ("03001110006", "booked", "normal", "Skin rash"),
    ],
}


class Command(BaseCommand):
    help = "Create generic demo doctors, patients, appointments and a demo staff user."

    def handle(self, *args, **options):
        today = timezone.localdate()
        now = timezone.now()
        doctors = {}
        for name, specialty, dept, room, fee, avg, active, capacity, start, end, slot in DOCTORS:
            doctor, _ = Doctor.objects.get_or_create(
                full_name=name,
                defaults={
                    "specialty": specialty, "department": dept, "room": room,
                    "consultation_fee": fee, "average_consultation_minutes": avg,
                    "is_active": active,
                    "bio": f"{specialty} in the {dept} department.",
                },
            )
            doctors[name] = doctor
            for weekday in range(6):  # Monday to Saturday sessions
                DoctorSchedule.objects.get_or_create(
                    doctor=doctor, weekday=weekday, start_time=start,
                    defaults={
                        "end_time": end, "slot_minutes": slot,
                        "daily_capacity": capacity, "is_active": True,
                    },
                )

        patients = {}
        for name, phone, age, gender, city in PATIENTS:
            patient, _ = Patient.objects.get_or_create(
                phone=phone,
                defaults={"full_name": name, "age": age, "gender": gender, "city": city},
            )
            patients[phone] = patient

        def add_appointment(doctor_name, day, token, phone, status, priority, reason):
            defaults = {
                "patient": patients[phone], "status": status,
                "priority": priority, "reason": reason,
            }
            if status in ("waiting", "in_consultation", "completed"):
                defaults["checked_in_at"] = now
            if status in ("in_consultation", "completed"):
                defaults["consultation_started_at"] = now
            if status == "completed":
                defaults["completed_at"] = now
            Appointment.objects.get_or_create(
                doctor=doctors[doctor_name], appointment_date=day,
                token_number=token, defaults=defaults,
            )

        for doctor_name, entries in TODAY.items():
            for index, (phone, status, priority, reason) in enumerate(entries, start=1):
                add_appointment(doctor_name, today, index, phone, status, priority, reason)

        # A little history and a booking for tomorrow, for search and filters.
        add_appointment("Bilal Ahmed", today - timedelta(days=1), 1,
                        "03001110002", "completed", "normal", "Seasonal allergy")
        add_appointment("Ayesha Khan", today - timedelta(days=1), 1,
                        "03001110012", "completed", "normal", "Heart check-up")
        add_appointment("Fatima Noor", today + timedelta(days=1), 1,
                        "03001110003", "booked", "normal", "Follow-up visit")

        User = get_user_model()
        staff, created = User.objects.get_or_create(
            username="staff",
            defaults={"email": "staff@example.com", "is_staff": True},
        )
        staff.is_staff = True
        staff.set_password("clinic1234")
        staff.save()

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {Doctor.objects.count()} doctors, "
            f"{Patient.objects.count()} patients, "
            f"{Appointment.objects.count()} appointments. "
            "Staff login: staff / clinic1234"
        ))
