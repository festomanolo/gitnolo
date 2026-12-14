"""Update check: asks PyPI (at most once a day, in the background) whether a newer gitnolo exists.

Community build only (the personal build is not on PyPI). Sends a plain GET to pypi.org with no
identifying data. Disable with config `update_check: false` or env GITNOLO_NO_UPDATE_CHECK=1.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from typing import Optional, Tuple

from . import __version__, edition
from .config import CONFIG_DIR

URL = "https://pypi.org/pypi/gitnolo/json"
