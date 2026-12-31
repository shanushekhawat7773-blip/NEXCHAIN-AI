"""Centralized configuration for NEXCHAIN AI."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_if_present() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv_if_present()


@dataclass(frozen=True)
class Settings:
    app_name: str = "NEXCHAIN AI"
    app_version: str = "1.0.0"
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    raw_data_path: Path = field(
        default_factory=lambda: _resolve_path(
            os.getenv("RAW_DATA_PATH", "data/raw/DataCoSupplyChainDataset.csv")
        )
    )
    data_dict_path: Path = field(
        default_factory=lambda: _resolve_path(
            os.getenv("DATA_DICT_PATH", "data/raw/DescriptionDataCoSupplyChain.csv")
        )
    )
    processed_dir: Path = field(
        default_factory=lambda: _resolve_path(
            os.getenv("PROCESSED_DATA_DIR", "data/processed")
        )
    )
    db_dir: Path = field(default_factory=lambda: BASE_DIR / "data" / "db")
    db_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite:///{(BASE_DIR / 'data' / 'db' / 'nexchain.db').as_posix()}"
        )
    )
    model_artifacts_dir: Path = field(
        default_factory=lambda: _resolve_path(
            os.getenv("MODEL_ARTIFACTS_DIR", "models/artifacts")
        )
    )
    powerbi_export_dir: Path = field(
        default_factory=lambda: BASE_DIR / "powerbi" / "exports"
    )

    api_host: str = field(default_factory=lambda: os.getenv("API_HOST", "127.0.0.1"))
    api_port: int = field(default_factory=lambda: int(os.getenv("API_PORT", "8000")))
    api_base_url: str = field(
        default_factory=lambda: os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
    )
    api_key: str = field(default_factory=lambda: os.getenv("NEXCHAIN_API_KEY", ""))
    rate_limit_per_minute: int = field(
        default_factory=lambda: max(10, int(os.getenv("RATE_LIMIT_PER_MINUTE", "120")))
    )
    max_request_body_bytes: int = field(
        default_factory=lambda: max(1024, int(os.getenv("MAX_REQUEST_BODY_BYTES", "65536")))
    )
    allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip()
            for o in os.getenv(
                "CORS_ALLOWED_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501"
            ).split(",")
            if o.strip()
        )
    )

    # Optional LLM credentials (never hardcoded)
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))

    # Structural regime shift identified in EDA (Oct 2017 assortment change)
    regime_shift_date: str = "2017-10-01"
    min_forecast_months: int = 24

    def ensure_dirs(self) -> None:
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.model_artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.powerbi_export_dir.mkdir(parents=True, exist_ok=True)
        (BASE_DIR / "logs").mkdir(parents=True, exist_ok=True)


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (BASE_DIR / p).resolve()


settings = Settings()

# Leakage & column governance constants
TARGET_COLUMN = "late_delivery_risk"

# Columns unavailable at order-placement time (strictly excluded from ML features)
LEAKAGE_COLUMNS = [
    "days_for_shipping_real",
    "shipping_date",
    "delivery_status",
    "order_status",
    "late_delivery_risk",
    "shipping_delay_days",
]

# Columns dropped during cleaning (100% null, masked constants, or redundant duplicates)
DROPPED_RAW_COLUMNS = {
    "Product Description": "100% null (180,519 missing values)",
    "Customer Email": "Masked constant value ('XXXXXXXXX')",
    "Customer Password": "Masked constant value ('XXXXXXXXX')",
    "Product Status": "Zero-variance constant (0)",
    "Benefit per order": "Exact duplicate of Order Profit Per Order (max diff = 0.0)",
    "Sales per customer": "Exact duplicate of Order Item Total (max diff = 0.0)",
    "Order Customer Id": "Exact duplicate of Customer Id",
    "Order Item Cardprod Id": "Exact duplicate of Product Card Id",
    "Product Category Id": "Exact duplicate of Category Id",
    "Product Price": "Exact duplicate of Order Item Product Price",
}

EXPECTED_RAW_COLUMNS = [
    "Type",
    "Days for shipping (real)",
    "Days for shipment (scheduled)",
    "Benefit per order",
    "Sales per customer",
    "Delivery Status",
    "Late_delivery_risk",
    "Category Id",
    "Category Name",
    "Customer City",
    "Customer Country",
    "Customer Email",
    "Customer Fname",
    "Customer Id",
    "Customer Lname",
    "Customer Password",
    "Customer Segment",
    "Customer State",
    "Customer Street",
    "Customer Zipcode",
    "Department Id",
    "Department Name",
    "Latitude",
    "Longitude",
    "Market",
    "Order City",
    "Order Country",
    "Order Customer Id",
    "order date (DateOrders)",
    "Order Id",
    "Order Item Cardprod Id",
    "Order Item Discount",
    "Order Item Discount Rate",
    "Order Item Id",
    "Order Item Product Price",
    "Order Item Profit Ratio",
    "Order Item Quantity",
    "Sales",
    "Order Item Total",
    "Order Profit Per Order",
    "Order Region",
    "Order State",
    "Order Status",
    "Order Zipcode",
    "Product Card Id",
    "Product Category Id",
    "Product Description",
    "Product Image",
    "Product Name",
    "Product Price",
    "Product Status",
    "shipping date (DateOrders)",
    "Shipping Mode",
]
