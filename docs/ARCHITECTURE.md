# NEXCHAIN AI — System Architecture

## End-to-End Platform Diagram

```mermaid
flowchart LR
    subgraph Raw["1. Raw Data Layer"]
        A["DataCoSupplyChainDataset.csv<br/>180,519 rows · 53 cols (Latin-1)"]
        D["DescriptionDataCoSupplyChain.csv<br/>Data Dictionary"]
    end

    subgraph ETL["2. Data Engineering Pipeline"]
        B["ingestion.py<br/>CSV / DB Loader"]
        C["validation.py<br/>Schema, Dates, Nulls, Anomalies"]
        E["cleaning.py<br/>Normalization, ISO-3 Map, Audit"]
    end

    subgraph Store["3. Analytical Storage Layer"]
        F["orders_clean.parquet<br/>Columnar Analytics"]
        G["SQLite / PostgreSQL<br/>6 Normalized Tables + 9 SQL Views"]
    end

    subgraph AI["4. Intelligence & ML Engines"]
        H["features.py<br/>Leakage-Free Order Features"]
        I["train.py / evaluate.py<br/>Chronological Split: LR, RF, XGB, LGBM"]
        J["explain.py<br/>SHAP TreeExplainer (Global & Local)"]
        K["forecasting.py<br/>SNaive, MA, ETS, SARIMA"]
        L["profitability.py & regional.py<br/>Stats Tests & ISO-3 Intelligence"]
        M["recommendations.py & copilot.py<br/>Evidence Engine & Safe SQL Copilot"]
    end

    subgraph Serving["5. Serving & Presentation Layer"]
        N["FastAPI REST API<br/>/api/v1/* + Pydantic Validation"]
        O["Streamlit Enterprise UI<br/>8 Interactive Pages (Navy/White)"]
        P["Power BI Exports<br/>Star-Schema CSVs + DAX Measures"]
    end

    A --> B --> C --> E
    D --> B
    E --> F
    E --> G
    F --> H --> I --> J
    F --> K
    F --> L
    G --> M
    I --> M
    K --> M
    G --> N
    J --> N
    M --> N
    G --> O
    F --> O
    J --> O
    K --> O
    M --> O
    G --> P
```

## Key Architectural Decisions

1. **Layered Data Governance:** Strict separation of raw (`data/raw/`), cleaned (`data/processed/orders_clean.parquet`), and normalized relational layers (`dim_departments`, `dim_categories`, `dim_products`, `dim_customers`, `dim_orders`, `fact_order_items` + 9 analytical SQL views).
2. **Database Portability:** SQLAlchemy Core/ORM compatible with **SQLite** out of the box and **PostgreSQL** via `DATABASE_URL` without code changes.
3. **Zero-Leakage ML Design:** `days_for_shipping_real`, `shipping_date`, `delivery_status`, `order_status`, `shipping_delay_days`, and realized profit columns are programmatically excluded from feature matrices and enforced by unit tests.
4. **Chronological Validation:** Train (`< 2017-01-01`), Validation (`2017-01-01` to `2017-06-30`), and strictly unseen future Test (`>= 2017-07-01`) prevent temporal leakage.
5. **Safe AI Copilot Architecture:** Natural-language queries are routed exclusively to allowlisted SQL views and verified JSON artifacts — never unrestricted LLM-generated SQL. Works offline without an API key; optionally synthesizes polished prose when `OPENAI_API_KEY` is provided.
6. **Modular Decoupling:** Data pipeline, database layer, ML modeling, analytics engines, REST API, and Streamlit UI are cleanly separated with independent CLI runners and unit/integration tests.
