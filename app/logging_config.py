import logging
import sys

import structlog


CONFIGURED = False
SENSITIVE_FIELDS = {"password", "token", "api_key", "authorization", "secret"}


def redact_sensitive_fields(logger, method_name, event_dict):
    def redact(value):
        if isinstance(value, dict):
            return {
                key: "***" if str(key).lower() in SENSITIVE_FIELDS else redact(nested)
                for key, nested in value.items()
            }
        if isinstance(value, list):
            return [redact(item) for item in value]
        return value

    redacted = redact(event_dict)
    event_dict.clear()
    event_dict.update(redacted)
    event_dict.pop("exc_info", None)
    event_dict.pop("exception", None)
    return event_dict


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
            redact_sensitive_fields,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    processor_formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            redact_sensitive_fields,
            structlog.processors.JSONRenderer(),
        ],
    )
    for handler in netpulse_logger.handlers:
        handler.setFormatter(processor_formatter)

    CONFIGURED = True
