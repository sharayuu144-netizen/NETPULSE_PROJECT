# Hands-on 8 Evidence

## Captured pages

- `dashboard-totals.png` shows the responsive summary cards with 15 total, 11 Online, 4 Offline, and 5 locations.
- `dashboard-filter-controls.png` shows the search query `core` with Online and Switch selected.
- `dashboard-filtered.png` shows the matching Chennai Core Switch result.
- `dashboard-add-device-link.png` captures the Add Device button, which links to `/admin/devices/device/add/`.
- `admin-login.png` shows the Django Admin sign-in page. Login is required to use the Add Device form.

The dashboard screenshots above are from the consolidated app at `http://127.0.0.1:8086/`; the standard `runserver` URL in README is port 8000.

## Seed and validation output

First seed run:

```text
Created: 15; existing: 0; current total: 15
```

Second seed run:

```text
Created: 0; existing: 15; current total: 15
```

The consolidated Django project's fresh local database now contains the 15 demo devices: 11 Online, 4 Offline, and 5 locations. Its database file is ignored by Git.

`python manage.py check`:

```text
System check identified no issues (0 silenced).
```

`python manage.py test`:

```text
Found 12 test(s).
Ran 12 tests in 1.580s
OK
```

The automated tests verify dashboard totals, combined search/status/type filters, the Admin Add Device link, and the admin changelist's Add/search/filter/submit behavior using isolated test databases.

## Remaining visual evidence

- A signed-in Admin Devices screenshot is still needed to show the CRUD controls visually. The Admin login page is available at `http://127.0.0.1:8086/admin/`.
