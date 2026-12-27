"""Constants for Spool Label Print."""
DOMAIN = "spool_label_print"
CONF_BASE_URL = "base_url"
CONF_API_KEY = "api_key"
CONF_PRINTER_ENTITY = "printer_entity"
CONF_PRINTER_ENTITIES = "printer_entities"
CONF_PRINTER_CONNECTION_ENTITY = "printer_connection_entity"
CONF_PRINTER_IMAGE_ENTITY = "printer_image_entity"
CONF_PREVIEW_ACTION = "preview_action"
CONF_PRINT_ACTION = "print_action"
SERVICE_PRINT_SPOOL_LABEL = "print_spool_label"
SERVICE_PRINT_PNG = "print_png"
DEFAULT_LABEL_TEMPLATE = "box_40x30"
DEFAULT_LABEL_DPI = 203
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_DATA_URI_CHARS = 12 * 1024 * 1024
NIIMBOT_MAX_WIDTH = 384
WS_TYPE = "spool_label_print"
