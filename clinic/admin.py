from django.contrib import admin

from .models import Appointment, Doctor, DoctorSchedule, Patient


class DoctorScheduleInline(admin.TabularInline):
    model = DoctorSchedule
    extra = 1


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ["full_name", "specialty", "department", "room", "consultation_fee", "is_active"]
    list_filter = ["is_active", "department", "specialty"]
    search_fields = ["full_name", "specialty", "department"]
    inlines = [DoctorScheduleInline]


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ["full_name", "phone", "age", "city"]
    search_fields = ["full_name", "phone", "city"]


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ["token_number", "patient", "doctor", "appointment_date", "status", "priority"]
    list_filter = ["status", "priority", "appointment_date", "doctor"]
    search_fields = ["patient__full_name", "patient__phone", "reason"]
    date_hierarchy = "appointment_date"
    readonly_fields = ["token_number", "checked_in_at", "consultation_started_at", "completed_at", "created_at", "updated_at"]
