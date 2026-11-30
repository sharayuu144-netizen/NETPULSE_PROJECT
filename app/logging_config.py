import logging
import sys


CONFIGURED = False


def configure_logging() -> None:
    global CONFIGURED
    if CONFIGURED:
        return

    formatter = logging.Formatter("%(levelname)s %(name)s %(message)s")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    netpulse_logger = logging.getLogger("netpulse")
    netpulse_logger.setLevel(logging.INFO)
    netpulse_logger.addHandler(handler)
    netpulse_logger.propagate = False

    service_logger = logging.getLogger("netpulse.service")
    service_logger.setLevel(logging.INFO)
    service_logger.propagate = False

    CONFIGURED = True
