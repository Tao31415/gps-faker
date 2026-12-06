"""Shared fakes for device-side dependencies, so tests never touch real USB hardware."""

import importlib
import sys
import types
from unittest.mock import patch


def fake_device_modules() -> dict[str, types.ModuleType]:
    pymobiledevice3 = types.ModuleType("pymobiledevice3")
    pymobiledevice3.usbmux = types.SimpleNamespace()

    exceptions = types.ModuleType("pymobiledevice3.exceptions")
    exceptions.InvalidServiceError = type("InvalidServiceError", (Exception,), {})
    exceptions.MissingValueError = type("MissingValueError", (Exception,), {})

    lockdown = types.ModuleType("pymobiledevice3.lockdown")
    lockdown.create_using_usbmux = lambda *args, **kwargs: None

    packaging = types.ModuleType("packaging")
    version = types.ModuleType("packaging.version")
    version.Version = lambda value: types.SimpleNamespace(major=int(value.split(".")[0]))

    return {
        "pymobiledevice3": pymobiledevice3,
        "pymobiledevice3.exceptions": exceptions,
        "pymobiledevice3.lockdown": lockdown,
        "packaging": packaging,
        "packaging.version": version,
    }


def import_bridge_with_fakes():
    """Import a fresh gps_faker.location_bridge against the fake modules."""
    sys.modules.pop("gps_faker.location_bridge", None)
    return importlib.import_module("gps_faker.location_bridge")
