"""Network control of the mpv player."""

import logging
import os

__version__ = "0.1.0"

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    level=os.getenv("NMPV_STARTUP_LOG_LEVEL", "WARNING"),
)
