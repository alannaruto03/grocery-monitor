"""CLI entry point: load config + .env, then run the web server and poller.

Usage:
    python -m grocery_monitor.main [--config config.yaml]
"""

from __future__ import annotations

import argparse
import logging

import uvicorn
from dotenv import load_dotenv

from .app import create_app
from .config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Grocery Monitor")
    parser.add_argument(
        "--config", default="config.yaml", help="path to config YAML (default: config.yaml)"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    load_dotenv()  # read SMTP_PASSWORD etc. from .env if present
    config = load_config(args.config)
    app = create_app(config)

    uvicorn.run(app, host=config.web.host, port=config.web.port)


if __name__ == "__main__":
    main()
