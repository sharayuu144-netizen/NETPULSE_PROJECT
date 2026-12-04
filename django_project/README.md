# NetPulse Django

An independent Django implementation of the NetPulse device inventory scenario. It uses Django's default SQLite database and does not connect to the separate FastAPI project.

## Setup

Python 3.12 or newer is recommended. From the project root, create and activate a virtual environment in Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use the Python executable directly as `.venv\Scripts\python.exe` for the commands below.

Apply database migrations and start the development server:

```powershell
python manage.py migrate
python manage.py runserver
```

Open the admin site at http://127.0.0.1:8000/admin/.

## Device model and Django ORM

The `devices.Device` model stores a unique device ID, name, type, IP address, online/offline status, location, and creation timestamp. Status defaults to `Online`; device types are `Router`, `Switch`, and `Server`.

Use the Django shell to create and query records through the ORM:

```powershell
python manage.py shell
```

```python
from devices.models import Device

device = Device.objects.create(
    device_id="RTR-001",
    device_name="Core Router",
    device_type=Device.DeviceType.ROUTER,
    ip_address="192.0.2.1",
    location="Server room",
)
Device.objects.filter(status=Device.Status.ONLINE)
Device.objects.all()
Device.objects.count()
Device.objects.filter(device_type=Device.DeviceType.ROUTER)
Device.objects.filter(location="Chennai")
Device.objects.filter(device_name__icontains="core")
```

`all()` maps to a SQL `SELECT`, `count()` to `COUNT(*)`, and `filter()` to a SQL `WHERE` condition. Exact filters use equality; `device_name__icontains` performs a case-insensitive substring match (typically SQL `LIKE` with a case-insensitive comparison).

## Seed demo inventory

Run the idempotent seed command to add the 15 predefined devices:

```powershell
python manage.py seed_devices
```

The command uses `get_or_create` keyed by `device_id`, so it never overwrites an existing record. It reports created, already-existing, and current total counts. With a fresh database, expect 15 devices: 5 Routers, 5 Switches, 5 Servers; 11 Online and 4 Offline across 5 locations. Existing learner records are preserved, so totals can be higher or seeded records with matching IDs retain their current values.

## Inventory dashboard

Open http://127.0.0.1:8000/ to see global device totals and the inventory. Search matches device ID, name, IP address, or location; status and device-type filters can be combined with search. Summary cards always show global totals, while filters apply to the inventory list. Use **Add Device** to open Django Admin's add form; Django Admin authentication is required.

## Django MTV

Django follows Model-Template-View (MTV): the Model defines data and ORM behavior, a Template renders HTML, and a View selects data and returns a response. Django's URL configuration routes the dashboard and admin requests to their views.

## Migrations and checks

After changing a model, create and apply migrations:

```powershell
python manage.py makemigrations devices
python manage.py migrate
```

Verify the project, migration state, and app tests with:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations devices
python manage.py test devices
```

## Admin access

Create an administrator interactively; Django will prompt for the username, email, and password. Do not put credentials in source files or command arguments.

```powershell
python manage.py createsuperuser
```

Sign in at `/admin/` to add, view, change, or delete devices. The device list supports searching by ID, name, or IP address and filtering by device type or status.

## Verification and screenshots

Run the checks and isolated app tests:

```powershell
python manage.py check
python manage.py test devices
```

Screenshot checklist:

- Capture `/admin/` after signing in, showing the Devices changelist and Add device action.
- Capture an admin search and a device-type/status filter result.
- Capture the Add device form or a saved device row if demonstrating CRUD.
- Capture `/` showing the summary cards and inventory. With a fresh database after seeding, expect 15 total, 11 Online, 4 Offline, and 5 locations.