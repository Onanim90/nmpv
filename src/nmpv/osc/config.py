"""OSC server settings."""

from pydantic import BaseModel, ConfigDict, Field


class OscConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    host: str = "0.0.0.0"
    port: int = Field(9000, ge=1, le=65535)
