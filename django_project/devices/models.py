from django.db import models


class Device(models.Model):
	class DeviceType(models.TextChoices):
		ROUTER = "Router", "Router"
		SWITCH = "Switch", "Switch"
		SERVER = "Server", "Server"

	class Status(models.TextChoices):
		ONLINE = "Online", "Online"
		OFFLINE = "Offline", "Offline"

	device_id = models.CharField(max_length=20, unique=True)
	device_name = models.CharField(max_length=100)
	device_type = models.CharField(max_length=10, choices=DeviceType.choices)
	ip_address = models.GenericIPAddressField()
	status = models.CharField(
		max_length=7,
		choices=Status.choices,
		default=Status.ONLINE,
	)
	location = models.CharField(max_length=100)
	created_at = models.DateTimeField(auto_now_add=True)

	def __str__(self):
		return f"{self.device_id} - {self.device_name}"
