"""Production WSGI entry point, served behind an HTTPS reverse proxy."""
import os

from publisher import data_dir
from webapp import Application, Config

os.umask(0o077)
config = Config.load(os.environ,data_dir())
if config.mode != "live":
    raise RuntimeError("Public WSGI requires PUBLISHER_MODE=live.")
application = Application(config)
