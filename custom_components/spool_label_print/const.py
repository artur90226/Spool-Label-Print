"""Constants for Spool Label Print."""

DOMAIN = "spool_label_print"

CONF_BASE_URL = "base_url"
CONF_API_KEY = "api_key"

SERVICE_PRINT_SPOOL_LABEL = "print_spool_label"
SERVICE_PRINT_PNG = "print_png"

DEFAULT_LABEL_TEMPLATE = "box_40x30"
DEFAULT_LABEL_DPI = 203
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_DATA_URI_CHARS = 12 * 1024 * 1024
NIIMBOT_MAX_WIDTH = 384  # NIIMBOT B1 printhead, at 203 dpi
