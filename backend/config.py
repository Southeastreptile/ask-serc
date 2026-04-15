import json
import os

from google.oauth2 import service_account

GCP_PROJECT_ID = os.environ.get("GCP_PROJECT_ID", "")
VERTEX_SEARCH_DATA_STORE_ID = os.environ.get("VERTEX_SEARCH_DATA_STORE_ID", "")
VERTEX_SEARCH_LOCATION = os.environ.get("VERTEX_SEARCH_LOCATION", "global")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
RELEVANCE_THRESHOLD = float(os.environ.get("RELEVANCE_THRESHOLD", "0.5"))
MAX_CONVERSATION_TURNS = int(os.environ.get("MAX_CONVERSATION_TURNS", "10"))


def get_credentials() -> service_account.Credentials | None:
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    if not raw:
        return None
    info = json.loads(raw)
    return service_account.Credentials.from_service_account_info(info)
