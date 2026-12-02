import os

BOT_TOKEN = os.environ["BOT_TOKEN"]
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
RENDER_URL = os.environ.get("RENDER_URL", "")

USE_LEVEL_FILTER = os.environ.get("USE_LEVEL_FILTER", "false").lower() == "true"
MIN_LEVEL = int(os.environ.get("MIN_LEVEL", "0"))
MAX_LEVEL = int(os.environ.get("MAX_LEVEL", "3"))
DELAY_BETWEEN_USERS = float(os.environ.get("DELAY_BETWEEN_USERS", "2"))
