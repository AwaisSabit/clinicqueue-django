from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Doctor(models.Model):
    full_name = models.CharField(max_length=120)
    specialty = models.CharField(max_length=120)
    department = models.CharField(max_length=120)
    room = models.CharField(max_length=40, blank=True)
    consultation_fee = models.PositiveIntegerField(
        default=1500, help_text="Fee in rupees (PKR)."
    )
    average_consultation_minutes = models.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(1), MaxValueValidator(120)]
    )
    bio = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"Dr. {self.full_name} ({self.specialty})"

    @property
    def display_name(self):
        return f"Dr. {self.full_name}"

    def schedules_for_weekday(self, weekday):
        return self.schedules.filter(weekday=weekday, is_active=True)

    def is_scheduled_on(self, day):
        return self.is_active and self.schedules_for_weekday(day.weekday()).exists()

    def daily_capacity_on(self, day):
        total = self.schedules_for_weekday(day.weekday()).aggregate(
            total=models.Sum("daily_capacity")
        )["total"]
        return total or 0


class DoctorSchedule(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="schedules")
    weekday = models.IntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(
        default=15, validators=[MinValueValidator(1), MaxValueValidator(240)]
    )
    daily_capacity = models.PositiveSmallIntegerField(
        default=20, validators=[MinValueValidator(1), MaxValueValidator(500)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["weekday", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "weekday", "start_time"],
                name="unique_doctor_weekday_start",
            ),
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="schedule_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.doctor} - {self.get_weekday_display()} {self.start_time:%H:%M}-{self.end_time:%H:%M}"

    @property
    def session_minutes(self):
        start = self.start_time.hour * 60 + self.start_time.minute
        end = self.end_time.hour * 60 + self.end_time.minute
        return end - start

    @property
    def slot_count(self):
        if not self.slot_minutes:
            return 0
        return self.session_minutes // self.slot_minutes

    def clean(self):
        super().clean()
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "End time must be after start time."})
        if self.slot_minutes and self.session_minutes and self.slot_minutes > self.session_minutes:
            raise ValidationError({"slot_minutes": "A slot cannot be longer than the whole session."})
        if self.doctor_id and self.weekday is not None and self.start_time and self.end_time:
            overlapping = DoctorSchedule.objects.filter(
                doctor=self.doctor, weekday=self.weekday,
                start_time__lt=self.end_time, end_time__gt=self.start_time,
            ).exclude(pk=self.pk)
            if overlapping.exists():
                raise ValidationError("This session overlaps another session for the same doctor that day.")


import re


class Patient(models.Model):
    class Gender(models.TextChoices):
        FEMALE = "female", "Female"
        MALE = "male", "Male"
        OTHER = "other", "Other"

    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, unique=True)
    age = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(130)]
    )
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True)
    city = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} ({self.phone})"

    def clean(self):
        super().clean()
        cleaned = re.sub(r"[\s\-()]", "", self.phone or "")
        if cleaned and not re.fullmatch(r"\+?\d{10,15}", cleaned):
            raise ValidationError({"phone": "Enter a valid phone number with 10 to 15 digits."})
        self.phone = cleaned


class Appointment(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        WAITING = "waiting", "Waiting"
        IN_CONSULTATION = "in_consultation", "In consultation"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No-show"

    class Priority(models.TextChoices):
        NORMAL = "normal", "Normal"
        URGENT = "urgent", "Urgent"

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="appointments")
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="appointments")
    appointment_date = models.DateField(default=timezone.localdate)
    token_number = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.BOOKED)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    reason = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    consultation_started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["appointment_date", "doctor", "token_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "appointment_date", "token_number"],
                name="unique_token_per_doctor_day",
            )
        ]
        indexes = [
            models.Index(fields=["appointment_date", "status"]),
            models.Index(fields=["doctor", "appointment_date", "status"]),
        ]

    def __str__(self):
        return f"Token {self.token_number} - {self.patient.full_name} with {self.doctor} on {self.appointment_date}"

    @property
    def is_urgent(self):
        return self.priority == self.Priority.URGENT

    @property
    def is_active_queue(self):
        return self.status in {self.Status.BOOKED, self.Status.WAITING, self.Status.IN_CONSULTATION}

    ALLOWED_TRANSITIONS = {
        Status.BOOKED: {Status.WAITING, Status.CANCELLED, Status.NO_SHOW},
        Status.WAITING: {Status.IN_CONSULTATION, Status.CANCELLED, Status.NO_SHOW},
        Status.IN_CONSULTATION: {Status.COMPLETED},
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
        Status.NO_SHOW: set(),
    }

    def can_transition_to(self, new_status):
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    def transition_to(self, new_status, save=True):
        if not self.can_transition_to(new_status):
            raise ValidationError(
                f"An appointment that is {self.get_status_display().lower()} cannot move to "
                f"{self.Status(new_status).label.lower()}."
            )
        now = timezone.now()
        self.status = new_status
        if new_status == self.Status.WAITING and not self.checked_in_at:
            self.checked_in_at = now
        elif new_status == self.Status.IN_CONSULTATION:
            self.consultation_started_at = now
            if not self.checked_in_at:
                self.checked_in_at = now
        elif new_status == self.Status.COMPLETED:
            self.completed_at = now
        if save:
            self.save(update_fields=[
                "status", "checked_in_at", "consultation_started_at",
                "completed_at", "updated_at",
            ])
        return self

    def check_in(self):
        return self.transition_to(self.Status.WAITING)

    def start_consultation(self):
        return self.transition_to(self.Status.IN_CONSULTATION)

    def complete(self):
        return self.transition_to(self.Status.COMPLETED)

    def cancel(self):
        return self.transition_to(self.Status.CANCELLED)

    def mark_no_show(self):
        return self.transition_to(self.Status.NO_SHOW)
