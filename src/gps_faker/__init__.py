"""iOS USB GPS location simulator."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("gps-faker")
except PackageNotFoundError:  # running from a source checkout without installation
    __version__ = "0.1.0"
