"""python -m parcelproof.worker [--once]   (--once: process queued jobs, then exit)"""

import sys

from parcelproof.core.config import settings
from parcelproof.core.logs import setup_logging
from parcelproof.worker.main import run_forever

if __name__ == "__main__":
    setup_logging("worker", settings().logs_dir)
    try:
        run_forever(once="--once" in sys.argv)
    except KeyboardInterrupt:
        pass
