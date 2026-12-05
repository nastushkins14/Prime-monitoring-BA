import logging
from pathlib import Path


LOG_PATH = (
    Path(__file__).resolve().parents[2]
    / "logs"
    / "prime.log"
)


def setup_logging():
    """Настроить журналирование в файл и терминал."""

    LOG_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    to_file = logging.FileHandler(
        LOG_PATH, encoding="utf-8"
    )
    to_file.setLevel(logging.INFO)

    to_screen = logging.StreamHandler()
    to_screen.setLevel(logging.WARNING)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s "
               "%(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[to_file, to_screen],
        force=True,
    )

    logging.getLogger("urllib3").setLevel(
        logging.WARNING
    )