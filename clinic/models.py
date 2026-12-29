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
