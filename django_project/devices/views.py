from django.db.models import Count, Q
from django.shortcuts import render

from .models import Device


def dashboard(request):
	devices = Device.objects.all().order_by("device_id")
	search_query = request.GET.get("q", "").strip()
	selected_status = request.GET.get("status", "")
	selected_type = request.GET.get("device_type", "")

	if search_query:
		devices = devices.filter(
			Q(device_id__icontains=search_query)
			| Q(device_name__icontains=search_query)
			| Q(ip_address__icontains=search_query)
			| Q(location__icontains=search_query)
		)
	if selected_status in Device.Status.values:
		devices = devices.filter(status=selected_status)
	else:
		selected_status = ""
	if selected_type in Device.DeviceType.values:
		devices = devices.filter(device_type=selected_type)
	else:
		selected_type = ""

	summary = Device.objects.aggregate(
		total=Count("pk"),
		online=Count("pk", filter=Q(status=Device.Status.ONLINE)),
		offline=Count("pk", filter=Q(status=Device.Status.OFFLINE)),
		locations=Count("location", distinct=True),
	)

	return render(
		request,
		"devices/dashboard.html",
		{
			"devices": devices,
			"summary": summary,
			"search_query": search_query,
			"selected_status": selected_status,
			"selected_type": selected_type,
			"status_choices": Device.Status.choices,
			"type_choices": Device.DeviceType.choices,
			"filters_active": bool(search_query or selected_status or selected_type),
		},
	)
