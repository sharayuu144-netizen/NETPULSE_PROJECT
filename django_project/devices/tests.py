from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.test import TestCase
from django.urls import reverse

from .admin import DeviceAdmin
from .models import Device
from .management.commands.seed_devices import DEVICES


class DeviceModelTests(TestCase):
	def make_device(self, **overrides):
		values = {
			"device_id": "RTR-001",
			"device_name": "Core Router",
			"device_type": Device.DeviceType.ROUTER,
			"ip_address": "192.0.2.1",
			"location": "Server room",
		}
		values.update(overrides)
		return Device.objects.create(**values)

	def test_status_defaults_to_online(self):
		device = self.make_device()

		self.assertEqual(device.status, Device.Status.ONLINE)
		self.assertIsNotNone(device.created_at)

	def test_device_id_must_be_unique(self):
		self.make_device()

		with self.assertRaises(IntegrityError):
			with transaction.atomic():
				self.make_device(device_name="Duplicate ID")

	def test_string_representation_includes_id_and_name(self):
		device = self.make_device()

		self.assertEqual(str(device), "RTR-001 - Core Router")


class DeviceAdminTests(TestCase):
	def setUp(self):
		user = get_user_model().objects.create_superuser(
			username="test-admin",
			email="admin@example.test",
			password="test-only-password",
		)
		self.client.force_login(user)

	def test_device_is_registered_with_requested_admin_options(self):
		self.assertIsInstance(admin.site._registry[Device], DeviceAdmin)
		device_admin = admin.site._registry[Device]
		self.assertEqual(
			device_admin.list_display,
			("device_id", "device_name", "device_type", "ip_address", "status", "location"),
		)
		self.assertEqual(device_admin.search_fields, ("device_id", "device_name", "ip_address"))
		self.assertEqual(device_admin.list_filter, ("device_type", "status"))
		self.assertEqual(device_admin.ordering, ("device_id",))

	def test_changelist_has_add_action_and_supports_search_and_filters(self):
		Device.objects.create(
			device_id="RTR-ADMIN-1",
			device_name="Chennai Core Router",
			device_type=Device.DeviceType.ROUTER,
			ip_address="10.99.1.1",
			status=Device.Status.OFFLINE,
			location="Chennai",
		)
		Device.objects.create(
			device_id="SWR-ADMIN-1",
			device_name="Mumbai Access Switch",
			device_type=Device.DeviceType.SWITCH,
			ip_address="10.99.2.1",
			status=Device.Status.ONLINE,
			location="Mumbai",
		)
		url = reverse("admin:devices_device_changelist")

		response = self.client.get(url)
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, reverse("admin:devices_device_add"))

		search_response = self.client.get(url, {"q": "Chennai Core"})
		self.assertContains(search_response, "Chennai Core Router")
		self.assertNotContains(search_response, "Mumbai Access Switch")

		filter_response = self.client.get(
			url,
			{"device_type__exact": Device.DeviceType.ROUTER, "status__exact": Device.Status.OFFLINE},
		)
		self.assertContains(filter_response, "Chennai Core Router")
		self.assertNotContains(filter_response, "Mumbai Access Switch")

	def test_add_device_action_creates_a_device(self):
		response = self.client.post(
			reverse("admin:devices_device_add"),
			{
				"device_id": "RTR-NEW-1",
				"device_name": "New Admin Router",
				"device_type": Device.DeviceType.ROUTER,
				"ip_address": "10.99.4.1",
				"status": Device.Status.ONLINE,
				"location": "Chennai",
			},
		)

		self.assertEqual(response.status_code, 302)
		self.assertTrue(Device.objects.filter(device_id="RTR-NEW-1").exists())


class SeedDevicesCommandTests(TestCase):
	def run_seed(self):
		from django.core.management import call_command
		from io import StringIO

		output = StringIO()
		call_command("seed_devices", stdout=output)
		return output.getvalue()

	def test_seed_creates_expected_counts_and_supports_orm_filters(self):
		output = self.run_seed()

		self.assertIn("Created: 15; existing: 0; current total: 15", output)
		self.assertEqual(Device.objects.count(), 15)
		self.assertEqual(
			dict(Device.objects.values_list("status").annotate(count=Count("pk"))),
			{Device.Status.ONLINE: 11, Device.Status.OFFLINE: 4},
		)
		self.assertEqual(
			dict(Device.objects.values_list("device_type").annotate(count=Count("pk"))),
			{
				Device.DeviceType.ROUTER: 5,
				Device.DeviceType.SWITCH: 5,
				Device.DeviceType.SERVER: 5,
			},
		)
		self.assertEqual(Device.objects.values("location").distinct().count(), 5)
		self.assertEqual(Device.objects.filter(status=Device.Status.OFFLINE).count(), 4)
		self.assertEqual(Device.objects.filter(device_type=Device.DeviceType.ROUTER).count(), 5)
		self.assertEqual(Device.objects.filter(location="Chennai").count(), 3)
		self.assertEqual(Device.objects.filter(device_name__icontains="core").count(), 2)

	def test_seed_is_idempotent(self):
		self.run_seed()

		output = self.run_seed()

		self.assertIn("Created: 0; existing: 15; current total: 15", output)
		self.assertEqual(Device.objects.count(), 15)

	def test_seed_preserves_existing_seed_id_and_unrelated_learner_record(self):
		seed_device = DEVICES[0]
		existing_seed_id = Device.objects.create(
			device_id=seed_device["device_id"],
			device_name="Learner-owned replacement name",
			device_type=Device.DeviceType.SERVER,
			ip_address="10.99.3.1",
			status=Device.Status.OFFLINE,
			location="Learner location",
		)
		unrelated = Device.objects.create(
			device_id="LEARNER-1",
			device_name="Learner-only device",
			device_type=Device.DeviceType.SWITCH,
			ip_address="10.99.3.2",
			location="Learner location",
		)

		output = self.run_seed()

		self.assertIn("Created: 14; existing: 1; current total: 16", output)
		existing_seed_id.refresh_from_db()
		unrelated.refresh_from_db()
		self.assertEqual(existing_seed_id.device_name, "Learner-owned replacement name")
		self.assertEqual(existing_seed_id.status, Device.Status.OFFLINE)
		self.assertEqual(unrelated.device_name, "Learner-only device")
		self.assertEqual(Device.objects.count(), 16)


class DashboardTests(TestCase):
	def setUp(self):
		from django.core.management import call_command

		call_command("seed_devices", verbosity=0)

	def test_dashboard_shows_global_totals_and_add_device_link(self):
		response = self.client.get(reverse("dashboard"))

		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			response.context["summary"],
			{"total": 15, "online": 11, "offline": 4, "locations": 5},
		)
		self.assertContains(response, reverse("admin:devices_device_add"))
		self.assertContains(response, "Add Device")

	def test_dashboard_search_status_and_type_filters_combine(self):
		response = self.client.get(
			reverse("dashboard"),
			{"q": "core", "status": Device.Status.ONLINE, "device_type": Device.DeviceType.SWITCH},
		)

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "Chennai Core Switch")
		self.assertNotContains(response, "Chennai Core Router")
		self.assertEqual(response.context["devices"].count(), 1)

	def test_dashboard_status_filter_shows_matching_inventory_only(self):
		response = self.client.get(
			reverse("dashboard"),
			{"status": Device.Status.OFFLINE},
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.context["devices"].count(), 4)
		self.assertContains(response, "Offline")
		self.assertNotContains(response, "Bengaluru Branch Gateway")
