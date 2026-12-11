import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

@dataclass
class Settings:
    env: str = os.getenv("APP_ENV", "development")
    base_url: str = os.getenv("APP_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
    mongo_uri: str = os.getenv("MONGO_URI", "")
    mongo_db: str = os.getenv("MONGO_DB", "vinafood_zalo")
    admin_username: str = os.getenv("ADMIN_USERNAME", "admin")
    admin_password: str = os.getenv("ADMIN_BOOTSTRAP_PASSWORD", "")
    collector_id: str = os.getenv("COLLECTOR_ID", "vinafood-win-01")
    collector_token: str = os.getenv("VINAFOOD_COLLECTOR_TOKEN", "")
    cookie_secure: bool = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    session_hours: int = int(os.getenv("SESSION_TTL_HOURS", "8"))
    search_enabled: bool = os.getenv("SEARCH_ENABLED", "false").lower() == "true"
    elasticsearch_url: str = os.getenv("ELASTICSEARCH_URL", "http://elasticsearch:9200")
    elasticsearch_index: str = os.getenv("ELASTICSEARCH_INDEX", "vinafood-messages-v1")
    elasticsearch_alias: str = os.getenv("ELASTICSEARCH_ALIAS", "vinafood-messages")
    group_id: str = "pws_demo"
    group_name: str = "Nhóm kiểm soát issue PWS (Tạm thời)"

    def validate(self):
        if not self.mongo_uri or len(self.admin_password) < 14 or len(self.collector_token) < 32:
            raise RuntimeError("Configure Mongo and strong bootstrap secrets before startup")
        if self.env == "production" and (not self.cookie_secure or urlsplit(self.base_url).scheme != "https"):
            raise RuntimeError("Production requires HTTPS and secure cookies")
        if any(v.startswith(("replace_", "change_me")) for v in (self.admin_password, self.collector_token)):
            raise RuntimeError("Placeholder secrets are not allowed")
