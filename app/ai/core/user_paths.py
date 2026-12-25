import os
from pathlib import Path

APP_DIR_NAME = "OmegaNexusPrime"


def get_user_data_dir() -> Path:
    app_data = os.getenv('LOCALAPPDATA', os.path.expanduser('~'))
    d = Path(app_data) / APP_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d
