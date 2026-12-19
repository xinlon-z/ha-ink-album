"""Start the local preview or Supervisor-managed app."""

import logging

from aiohttp import web

from .config import TOKEN
from .web import create_app

logging.basicConfig(level=logging.INFO)
web.run_app(create_app(), host="0.0.0.0" if TOKEN else "127.0.0.1", port=8099, access_log=None)
