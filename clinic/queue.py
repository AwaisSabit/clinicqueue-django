"""Queue ordering, call-next and wait estimates.

Ordering rule everywhere in the app: urgent patients first, then the
lowest token number. Booked patients keep their place in the estimate,
but only checked-in (waiting) patients can actually be called next.
"""
from django.core.exceptions import ValidationError
from django.db.models import Case, IntegerField, Value, When

from .models import Appointment

ACTIVE_STATUSES = [
    Appointment.Status.BOOKED,
    Appointment.Status.WAITING,
    Appointment.Status.IN_CONSULTATION,
]


def queue_order(queryset):
    """Order a queryset the way patients are called: urgent, then token."""
    return queryset.annotate(
        _priority_rank=Case(
            When(priority=Appointment.Priority.URGENT, then=Value(0)),
            default=Value(1),
            output_field=IntegerField(),
        )
    ).order_by("_priority_rank", "token_number")


def todays_queue(doctor, day):
    return queue_order(
        Appointment.objects.filter(
            doctor=doctor, appointment_date=day, status__in=ACTIVE_STATUSES
        ).select_related("patient", "doctor")
    )


def waiting_queue(doctor, day):
    return queue_order(
        Appointment.objects.filter(
            doctor=doctor, appointment_date=day, status=Appointment.Status.WAITING
        ).select_related("patient", "doctor")
    )


def _order_key(appointment):
    return (0 if appointment.is_urgent else 1, appointment.token_number)


def patients_ahead(appointment):
    """Active patients for the same doctor and day who would be seen first."""
    if appointment.status not in (Appointment.Status.BOOKED, Appointment.Status.WAITING):
        return 0
    others = Appointment.objects.filter(
        doctor=appointment.doctor,
        appointment_date=appointment.appointment_date,
        status__in=ACTIVE_STATUSES,
    ).exclude(pk=appointment.pk)
    return sum(1 for other in others if _order_key(other) < _order_key(appointment))


def queue_position(appointment):
    """1-based position for booked/waiting patients, otherwise None."""
    if appointment.status not in (Appointment.Status.BOOKED, Appointment.Status.WAITING):
        return None
    return patients_ahead(appointment) + 1


def estimated_wait_minutes(appointment):
    """Rough wait: patients ahead multiplied by the doctor average.

    A patient already in consultation, finished, cancelled or marked
    no-show has no remaining wait. This is an estimate for the waiting
    room board, not a promised time.
    """
    if appointment.status not in (Appointment.Status.BOOKED, Appointment.Status.WAITING):
        return 0
    return patients_ahead(appointment) * appointment.doctor.average_consultation_minutes


def call_next(doctor, day):
    """Move the next waiting patient into consultation.

    Urgent waiting patients go first, then the lowest token. Refuses to
    start a second consultation while one is already running for the
    same doctor that day.
    """
    already = Appointment.objects.filter(
        doctor=doctor, appointment_date=day,
        status=Appointment.Status.IN_CONSULTATION,
    ).first()
    if already:
        raise ValidationError(
            f"Token {already.token_number} is already in consultation with {doctor.display_name}."
        )
    nxt = waiting_queue(doctor, day).first()
    if nxt is None:
        raise ValidationError(f"Nobody is waiting for {doctor.display_name} right now.")
    return nxt.start_consultation()
