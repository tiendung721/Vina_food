import json, os, ipaddress
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv
from pydantic import Field, model_validator
from shared.models import StrictModel

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env", override=False)

class Config(StrictModel):
    schema_version: int = 1
    collector_id: str = "vinafood-win-01"
    group_id: str = "pws_demo"
    group_name: str = "Nhóm kiểm soát issue PWS (Tạm thời)"
    root_dir: str = str(ROOT)
    zalo_url: str = "https://chat.zalo.me"
    poll_seconds: int = Field(default=5, ge=1, le=300)
    schedule_seconds: int = Field(default=120, ge=1, le=86400)
    pad_flow_name: str = Field(default='Zalo_Multi_Group_Common', min_length=1, max_length=200)
    pad_flow_id: str | None = Field(default=None, pattern=r'^[0-9a-fA-F-]{36}$')
    pad_auto_launch: bool = True
    pad_launch_timeout_seconds: int = Field(default=60, ge=10, le=300)
    pad_batch_timeout_seconds: int = Field(default=900, ge=60, le=7200)
    history_target: int = Field(default=50, ge=1, le=50)
    history_max_scrolls: int = Field(default=12, ge=1, le=100)
    api_base_url: str = "http://127.0.0.1:8080"
    collector_token_env: str = "VINAFOOD_COLLECTOR_TOKEN"
    batch_size: int = Field(default=50, ge=1, le=100)
    request_timeout_seconds: int = Field(default=15, ge=1, le=120)
    heartbeat_seconds: int = Field(default=15, ge=5, le=120)
    local_acked_retention_days: int = Field(default=30, ge=1)
    runtime_mode: str = Field(default='managed', pattern=r'^(managed|legacy)$')
    config_sync_seconds: int = Field(default=2, ge=1, le=60)
    runtime_report_seconds: int = Field(default=5, ge=1, le=60)
    pad_job_timeout_seconds: int = Field(default=20, ge=5, le=120)
    catchup_max_scrolls: int = Field(default=1000, ge=1, le=10000)
    @model_validator(mode="after")
    def valid_url(self):
        u=urlsplit(self.api_base_url)
        local=u.hostname=="localhost"
        try: local=local or ipaddress.ip_address(u.hostname or "").is_loopback
        except ValueError: pass
        if u.username or u.password or u.query or u.fragment or u.path not in ("","/"):
            raise ValueError("API_URL_MUST_BE_ORIGIN")
        if u.scheme != "https" and not (u.scheme=="http" and local):
            raise ValueError("HTTPS_REQUIRED")
        self.api_base_url=self.api_base_url.rstrip("/")
        self.root_dir=str(Path(self.root_dir).resolve())
        return self
    @property
    def root(self): return Path(self.root_dir)
    @property
    def token(self): return os.getenv(self.collector_token_env,"")
    def folders(self):
        for name in ("spool","archive","quarantine","exports","logs"):
            (self.root/"data"/name).mkdir(parents=True,exist_ok=True)

def load(path=None):
    path=Path(path).resolve() if path else ROOT/"collector_windows/config/collector.json"
    if not path.is_file():
        raise RuntimeError("Missing collector.json. Run scripts/setup_local.ps1 first.")
    return Config.model_validate_json(path.read_text(encoding="utf-8-sig"))
