import os

API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
SESSION_STRING = os.environ.get("SESSION_STRING", "")

# URL твоего сервиса на Render (для self-ping)
RENDER_URL = os.environ.get("RENDER_URL", "")

# Фильтр уровня TG (0-1, 0-2, 0-3)
USE_LEVEL_FILTER = os.environ.get("USE_LEVEL_FILTER", "false").lower() == "true"
MIN_LEVEL = int(os.environ.get("MIN_LEVEL", "0"))
MAX_LEVEL = int(os.environ.get("MAX_LEVEL", "3"))

# Пауза между проверками пользователей (сек)
DELAY_BETWEEN_USERS = float(os.environ.get("DELAY_BETWEEN_USERS", "2"))
