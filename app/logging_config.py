import logging
import sys

import structlog


CONFIGURED = False


def configure_logging() -> None:
    global CONFIGURED
    if CONFIGURED:
        return

    netpulse_logger = logging.getLogger("netpulse")
    if not netpulse_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        netpulse_logger.addHandler(handler)
    netpulse_logger.setLevel(logging.INFO)
    netpulse_logger.propagate = False

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    processor_formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )
    for handler in netpulse_logger.handlers:
        handler.setFormatter(processor_formatter)

    CONFIGURED = True
