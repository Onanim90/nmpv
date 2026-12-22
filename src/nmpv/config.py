"""Loading config.yml with player, osc and mpv sections."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from nmpv.osc import OscConfig
from nmpv.player import MpvConfig, PlayerConfig

DEFAULT_CONFIG_PATH = "/etc/nmpv/config.yml"


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    player: PlayerConfig = PlayerConfig()
    osc: OscConfig = OscConfig()
    mpv: MpvConfig = MpvConfig()


def load_config(path: Path) -> Config:
    """Read and validate the config.

    Errors: OSError (file), yaml.YAMLError (syntax), pydantic.ValidationError
    (contents; a subclass of ValueError).
    """
    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    return Config.model_validate(raw)
