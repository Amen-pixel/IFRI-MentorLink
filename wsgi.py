import os

import eventlet
eventlet.monkey_patch()

os.environ.setdefault("SEANCE_RAPPELS_LOOP", "1")

from app import create_app

app = create_app()
