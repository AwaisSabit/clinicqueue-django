# ClinicQueue

A small clinic appointment and waiting-room queue system built with Django.
Patients book with a doctor and get a token number for that date; front-desk
staff check them in, call the next patient (urgent first, then token order),
and move each appointment through to completion.

Built as part of a 30-day portfolio challenge, Nov–Dec 2026.

## Features

- Doctors with specialty, department, room, consultation fee in rupees and
  an average consultation length used for wait estimates.
- Weekly doctor schedules: weekday sessions with start and end times, slot
  length in minutes and a daily capacity. Overlapping sessions and sessions
  that end before they start are rejected.
- Public booking form. Booking checks the doctor is active, has a session on
  the chosen date, and still has capacity; each booking gets the next token
  number for that doctor and date. A cancelled appointment frees its place.
- Appointment flow: booked, then checked in (waiting), then in consultation,
  then completed, plus cancelled and no-show. Invalid moves, such as
  completing an appointment that never started, are rejected.
- Priority flag (normal or urgent). The queue always orders urgent patients
  first, then by token number, and "call next" follows the same rule. Only
  checked-in patients can be called, and a doctor cannot have two patients
  in consultation at once through call-next.
- Wait-time estimate for every booked or waiting patient: patients ahead
  multiplied by the doctor average consultation minutes, shown with the
  queue position on the doctor page, queue board and booking confirmation.
- Dashboard for today only: doctors in clinic, waiting (with urgent count),
  in consultation, completed, booked and total appointments, all for active
  doctors, plus a per-doctor summary and the latest bookings.
- Doctor list with search and department filter, and a doctor detail page
  with the weekly schedule and the current queue.
- Queue board per doctor for today, with staff-only actions behind login:
  check in, start, complete, cancel, no-show and call next.
- Staff appointment search and filters (patient, phone, reason, status,
  doctor, date), an appointment detail page, and CSV export of one date of
  appointments.
- Django admin for doctors (with schedules inline), patients and
  appointments.
- Idempotent `seed_demo` command with generic demo doctors, patients and a
  realistic queue for today, plus a demo staff login.

## Tech

- Python and Django 5.1.4
- SQLite for local development
- Server-rendered templates with plain CSS, no JavaScript framework

## Setup and run

```bash
python -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then open http://127.0.0.1:8000/ for the dashboard.

Demo staff login created by `seed_demo`:

- Username: `staff`
- Password: `clinic1234`

Use it for the queue board actions, the appointment list and CSV export, and
the Django admin at http://127.0.0.1:8000/admin/. Change this password before
using the app anywhere real.

`seed_demo` is safe to run again: it matches doctors, patients, schedules
and appointments on natural keys, so a second run creates nothing new.

## Tests

```bash
python manage.py test
```

The suite covers schedule validation, token sequencing, capacity limits,
queue ordering and call-next priority, wait-estimate maths, status
transitions (including invalid ones), the dashboard scope, public booking,
staff-only permissions, appointment search and filters, CSV export, and
seed idempotency.

## Honest limits

- SQLite and the development server are for local use and teaching; a real
  clinic should use PostgreSQL, a proper web server, HTTPS and backups.
- No SMS, WhatsApp or email reminders, and no online payment for the
  consultation fee.
- Wait times are estimates from queue position and the doctor average; they
  are not promised appointment times, and urgent cases can change the order.
- Booking is token-based for a date, not fixed clock-time slots, even though
  schedules record slot length.
- One clinic only: no multi-branch or multi-tenant support, and patient
  records are a simple contact list, not a medical record system.
- The demo staff password above is public in this README; never reuse it in
  production.
- Pages were verified with automated tests and by fetching them from the
  development server; no browser visual check was available while building.
