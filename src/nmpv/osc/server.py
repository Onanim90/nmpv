"""OSC UDP server."""

import logging

from pythonosc.osc_server import BlockingOSCUDPServer

from nmpv.osc.commands import build_dispatcher
from nmpv.osc.config import OscConfig
from nmpv.player import Player

log = logging.getLogger(__name__)


def create_server(cfg: OscConfig, player: Player) -> BlockingOSCUDPServer:
    server = BlockingOSCUDPServer((cfg.host, cfg.port), build_dispatcher(player))
    log.info("OSC listening on %s:%d", cfg.host, cfg.port)
    return server
