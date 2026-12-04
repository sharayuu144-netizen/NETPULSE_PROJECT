from django.core.management.base import BaseCommand
from django.db import transaction

from devices.models import Device


DEVICES = (
	{
		"device_id": "RTR-CHN-001",
		"device_name": "Chennai Core Router",
		"device_type": Device.DeviceType.ROUTER,
		"ip_address": "10.20.1.1",
		"status": Device.Status.ONLINE,
		"location": "Chennai",
	},
	{
		"device_id": "RTR-BLR-002",
		"device_name": "Bengaluru Branch Gateway",
		"device_type": Device.DeviceType.ROUTER,
		"ip_address": "10.20.1.2",
		"status": Device.Status.ONLINE,
		"location": "Bengaluru",
	},
	{
		"device_id": "RTR-HYD-003",
		"device_name": "Hyderabad Distribution Router",
		"device_type": Device.DeviceType.ROUTER,
		"ip_address": "10.20.1.3",
		"status": Device.Status.OFFLINE,
		"location": "Hyderabad",
	},
	{
		"device_id": "RTR-CBE-004",
		"device_name": "Coimbatore WAN Router",
		"device_type": Device.DeviceType.ROUTER,
		"ip_address": "10.20.1.4",
		"status": Device.Status.ONLINE,
		"location": "Coimbatore",
	},
	{
		"device_id": "RTR-MUM-005",
		"device_name": "Mumbai Transit Router",
		"device_type": Device.DeviceType.ROUTER,
		"ip_address": "10.20.1.5",
		"status": Device.Status.ONLINE,
		"location": "Mumbai",
	},
	{
		"device_id": "SWR-CHN-006",
		"device_name": "Chennai Core Switch",
		"device_type": Device.DeviceType.SWITCH,
		"ip_address": "10.20.2.1",
		"status": Device.Status.ONLINE,
		"location": "Chennai",
	},
	{
		"device_id": "SWR-BLR-007",
		"device_name": "Bengaluru Access Switch",
		"device_type": Device.DeviceType.SWITCH,
		"ip_address": "10.20.2.2",
		"status": Device.Status.ONLINE,
		"location": "Bengaluru",
	},
	{
		"device_id": "SWR-HYD-008",
		"device_name": "Hyderabad Aggregation Switch",
		"device_type": Device.DeviceType.SWITCH,
		"ip_address": "10.20.2.3",
		"status": Device.Status.ONLINE,
		"location": "Hyderabad",
	},
	{
		"device_id": "SWR-CBE-009",
		"device_name": "Coimbatore Floor Switch",
		"device_type": Device.DeviceType.SWITCH,
		"ip_address": "10.20.2.4",
		"status": Device.Status.OFFLINE,
		"location": "Coimbatore",
	},
	{
		"device_id": "SWR-MUM-010",
		"device_name": "Mumbai Edge Switch",
		"device_type": Device.DeviceType.SWITCH,
		"ip_address": "10.20.2.5",
		"status": Device.Status.ONLINE,
		"location": "Mumbai",
	},
	{
		"device_id": "SRV-CHN-011",
		"device_name": "Chennai Application Server",
		"device_type": Device.DeviceType.SERVER,
		"ip_address": "10.20.3.1",
		"status": Device.Status.ONLINE,
		"location": "Chennai",
	},
	{
		"device_id": "SRV-BLR-012",
		"device_name": "Bengaluru Database Server",
		"device_type": Device.DeviceType.SERVER,
		"ip_address": "10.20.3.2",
		"status": Device.Status.ONLINE,
		"location": "Bengaluru",
	},
	{
		"device_id": "SRV-HYD-013",
		"device_name": "Hyderabad Monitoring Server",
		"device_type": Device.DeviceType.SERVER,
		"ip_address": "10.20.3.3",
		"status": Device.Status.ONLINE,
		"location": "Hyderabad",
	},
	{
		"device_id": "SRV-CBE-014",
		"device_name": "Coimbatore Backup Server",
		"device_type": Device.DeviceType.SERVER,
		"ip_address": "10.20.3.4",
		"status": Device.Status.OFFLINE,
		"location": "Coimbatore",
	},
	{
		"device_id": "SRV-MUM-015",
		"device_name": "Mumbai File Server",
		"device_type": Device.DeviceType.SERVER,
		"ip_address": "10.20.3.5",
		"status": Device.Status.OFFLINE,
		"location": "Mumbai",
	},
)


class Command(BaseCommand):
	help = "Add the predefined NetPulse demo devices without changing existing rows."

	def handle(self, *args, **options):
		created_count = 0
		existing_count = 0

		with transaction.atomic():
			for device_data in DEVICES:
				defaults = {
					field: value
					for field, value in device_data.items()
					if field != "device_id"
				}
				_, created = Device.objects.get_or_create(
					device_id=device_data["device_id"],
					defaults=defaults,
				)
				if created:
					created_count += 1
				else:
					existing_count += 1

		current_total = Device.objects.count()
		self.stdout.write(
			self.style.SUCCESS(
				f"Created: {created_count}; existing: {existing_count}; "
				f"current total: {current_total}"
			)
		)