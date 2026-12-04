# Hands-on 8 Evidence

## Captured pages

- `admin-login.png` shows the live Django Admin sign-in page at `http://127.0.0.1:8085/admin/`. The Devices changelist is behind authentication, so this is not evidence of the CRUD controls themselves.
- `root-default.png` shows `http://127.0.0.1:8085/`. It is Django's default welcome page; this project does not currently have a dashboard view or template.

## Seed and validation output

First seed run:

```text
Created: 0; existing: 15; current total: 16
```

Second seed run:

```text
Created: 0; existing: 15; current total: 16
```

The 15 seed records had already been inserted in the earlier run. The existing learner record is preserved, so the real database currently has 16 devices: 12 Online, 4 Offline, 5 Routers, 6 Switches, 5 Servers, and 6 locations.

`python manage.py check`:

```text
System check identified no issues (0 silenced).
```

`python manage.py test`:

```text
Found 9 test(s).
Ran 9 tests in 1.615s
OK
```

The automated admin tests verify the changelist Add action, search, status/type filters, and successful Add Device form submission in the isolated test database. Browser screenshots of those controls require an authenticated admin session.

## Outstanding visual evidence

- Capture the Devices changelist, Add Device form, and search/status/type filter results after signing in at `/admin/`.
- A dashboard screenshot showing 15 / 11 / 4 / 5 is not available: no dashboard is configured at `/`, and the current database includes the preserved learner device. Do not remove that record merely to match the fresh-database example.
