import ipaddress
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


DeviceType = Literal["router", "switch", "server"]
DeviceStatus = Literal["online", "offline"]


class DeviceCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Core Router",
                    "device_type": "router",
                    "ip_address": "192.168.1.1",
                    "status": "online",
                }
            ]
        }
    )

    name: str = Field(min_length=1, max_length=100)
    device_type: DeviceType
    ip_address: str
    status: DeviceStatus = "online"

    @field_validator("ip_address")
    @classmethod
    def validate_ipv4(cls, value: str) -> str:
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ValueError("ip_address must be a valid IPv4 address") from exc
        if address.version != 4:
            raise ValueError("ip_address must be a valid IPv4 address")
        return str(address)


class DeviceResponse(BaseModel):
    device_id: int
    name: str
    device_type: DeviceType
    ip_address: str
    status: DeviceStatus


class StatusUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"status": "offline"},
                {"status": "online"},
            ]
        }
    )

    status: DeviceStatus


class AlertResponse(BaseModel):
    device_id: int
    message: str
    timestamp: datetime


class DeviceSummary(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[DeviceType]
