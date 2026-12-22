"""OSC interface: server, commands and settings."""

from nmpv.osc.config import OscConfig
from nmpv.osc.server import create_server

__all__ = ["OscConfig", "create_server"]
