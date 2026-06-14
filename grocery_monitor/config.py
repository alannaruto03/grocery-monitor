"""Load and validate the YAML config, injecting secrets from the environment."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from .models import AppConfig


def load_config(path: str | Path, *, env: dict[str, str] | None = None) -> AppConfig:
    """Read `path`, validate it into an AppConfig, and inject SMTP_PASSWORD.

    The SMTP password is intentionally never read from the YAML file — it comes
    from the SMTP_PASSWORD environment variable so secrets stay out of the repo.
    """
    env = os.environ if env is None else env

    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(
            f"config file not found: {config_path}. "
            f"Copy config.example.yaml to {config_path} and edit it."
        )

    with config_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    config = AppConfig.model_validate(raw)

    if config.alerts.email is not None:
        config.alerts.email.password = env.get("SMTP_PASSWORD")

    return config
