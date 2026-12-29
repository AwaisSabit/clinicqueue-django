from django import forms
from django.utils import timezone

from .models import Appointment, Doctor, Patient


class BookingForm(forms.Form):
    full_name = forms.CharField(label="Patient full name", max_length=120)
    phone = forms.CharField(label="Mobile number", max_length=20, help_text="Used to find your record again, for example 03001234567.")
    age = forms.IntegerField(label="Age", min_value=0, max_value=130, required=False)
    gender = forms.ChoiceField(choices=[("", "Prefer not to say")] + list(Patient.Gender.choices), required=False)
    city = forms.CharField(max_length=80, required=False)
    doctor = forms.ModelChoiceField(queryset=Doctor.objects.filter(is_active=True))
    appointment_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        initial=timezone.localdate,
    )
    priority = forms.ChoiceField(
        choices=Appointment.Priority.choices,
        initial=Appointment.Priority.NORMAL,
        help_text="Urgent is for patients staff have triaged as needing to be seen sooner.",
    )
    reason = forms.CharField(label="Reason for visit", max_length=200, required=False)

    def clean_appointment_date(self):
        day = self.cleaned_data["appointment_date"]
        if day < timezone.localdate():
            raise forms.ValidationError("Appointment date cannot be in the past.")
        return day

    def clean_phone(self):
        patient = Patient(full_name="check", phone=self.cleaned_data["phone"])
        try:
            patient.clean()
        except Exception as exc:
            raise forms.ValidationError(exc.messages)
        return patient.phone


class AppointmentFilterForm(forms.Form):
    q = forms.CharField(label="Search", required=False, widget=forms.TextInput(attrs={"placeholder": "Patient, phone or reason"}))
    status = forms.ChoiceField(choices=[("", "All statuses")] + list(Appointment.Status.choices), required=False)
    doctor = forms.ModelChoiceField(queryset=Doctor.objects.all(), required=False, empty_label="All doctors")
    date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
