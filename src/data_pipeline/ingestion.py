"""Data ingestion layer supporting CSV files and extensible SQLAlchemy database sources."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

from src.config import BASE_DIR, settings
from src.logger import get_logger

logger = get_logger(__name__)

_FORBIDDEN_SQL_TOKENS = (
    ";",
    "--",
    "/*",
    "*/",
    "DROP ",
    "DELETE ",
    "INSERT ",
    "UPDATE ",
    "ALTER ",
    "ATTACH ",
    "PRAGMA ",
    "EXEC ",
)


def validate_csv_path(raw_path: Path | str, allow_outside_base: bool = False) -> Path:
    """Validate CSV path against null bytes, non-CSV extensions, and traversal."""
    raw_str = str(raw_path)
    if "\x00" in raw_str:
        raise ValueError("Invalid file path containing null byte.")
    if ".." in Path(raw_str).parts and not allow_outside_base:
        raise ValueError("Path traversal ('..') is not allowed.")
    resolved = Path(raw_str).expanduser().resolve()
    if resolved.suffix.lower() != ".csv":
        raise ValueError(f"Unsupported file extension '{resolved.suffix}'. Only .csv files are accepted.")
    if not allow_outside_base:
        try:
            resolved.relative_to(BASE_DIR.resolve())
        except ValueError as exc:
            raise ValueError(f"CSV path must reside within project directory ({BASE_DIR}).") from exc
    return resolved


def load_raw_csv(
    path: Path | str | None = None,
    encoding: str = "latin-1",
    nrows: int | None = None,
    allow_outside_base: bool = False,
) -> pd.DataFrame:
    """Load the raw DataCo CSV with path safety, encoding fallback, and corruption checks."""
    if path is None:
        csv_path = settings.raw_data_path
    else:
        csv_path = validate_csv_path(path, allow_outside_base=allow_outside_base)

    if not csv_path.exists():
        raise FileNotFoundError(
            f"Raw dataset not found at {csv_path.name}. "
            "Place DataCoSupplyChainDataset.csv in data/raw/ or set RAW_DATA_PATH."
        )
    if csv_path.stat().st_size == 0:
        raise ValueError(f"Input file {csv_path.name} is empty (0 bytes).")

    try:
        df = pd.read_csv(csv_path, encoding=encoding, low_memory=False, nrows=nrows)
    except UnicodeDecodeError:
        logger.warning("Failed decoding %s with %s; retrying with cp1252.", csv_path.name, encoding)
        df = pd.read_csv(csv_path, encoding="cp1252", low_memory=False, nrows=nrows)
    except pd.errors.EmptyDataError as exc:
        raise ValueError(f"CSV file {csv_path.name} contains no parseable data.") from exc
    except pd.errors.ParserError as exc:
        raise ValueError(f"CSV file {csv_path.name} is malformed or corrupted: {exc}") from exc

    if df.empty:
        raise ValueError(f"Loaded dataset from {csv_path.name} is empty (0 rows).")

    logger.info("Loaded raw CSV %s | rows=%d | cols=%d", csv_path.name, len(df), len(df.columns))
    return df


def load_data_dictionary(path: Path | str | None = None) -> pd.DataFrame:
    """Load DescriptionDataCoSupplyChain.csv if present."""
    dict_path = Path(path) if path is not None else settings.data_dict_path
    if not dict_path.exists():
        logger.warning("Data dictionary not found at %s", dict_path.name)
        return pd.DataFrame(columns=["FIELDS", "DESCRIPTION"])
    dd = pd.read_csv(dict_path, encoding="latin-1")
    dd.columns = [c.strip() for c in dd.columns]
    for col in dd.columns:
        if dd[col].dtype == object:
            dd[col] = dd[col].astype(str).str.strip().str.lstrip(":").str.strip()
    return dd


def load_from_database(db_url: str, query: str) -> pd.DataFrame:
    """Extensible loader for future relational database sources (strict read-only SELECT)."""
    stripped = query.strip()
    upper = stripped.upper()
    if not upper.startswith("SELECT "):
        raise ValueError("Only single read-only SELECT queries are permitted in load_from_database.")
    for tok in _FORBIDDEN_SQL_TOKENS:
        if tok in upper:
            raise ValueError(f"Disallowed SQL token detected in query: {tok.strip()!r}")
    engine = create_engine(db_url, future=True)
    with engine.connect() as conn:
        df = pd.read_sql_query(text(stripped), conn)
    logger.info("Loaded %d rows from database source.", len(df))
    return df
