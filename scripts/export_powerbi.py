"""Export normalized star-schema CSVs and Excel summary workbook for Power BI."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import settings
from src.database.queries import get_engine, query_view


def main() -> None:
    settings.ensure_dirs()
    out_dir = settings.powerbi_export_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    engine = get_engine()

    # Export clean star-schema tables for direct Power BI Desktop import
    tables = [
        "dim_departments",
        "dim_categories",
        "dim_products",
        "dim_customers",
        "dim_orders",
        "fact_order_items",
    ]
    with engine.connect() as conn:
        for tbl in tables:
            df = pd.read_sql_query(text(f"SELECT * FROM {tbl}"), conn)
            df.to_csv(out_dir / f"{tbl}.csv", index=False)
            print(f"Exported {tbl}.csv ({len(df):,} rows)")

    # Export executive Excel workbook containing all analytical summary views
    xlsx_path = out_dir / "NEXCHAIN_PowerBI_Views.xlsx"
    views_to_sheet = {
        "Monthly_Performance": "vw_monthly_delivery_performance",
        "Regional_Performance": "vw_regional_order_performance",
        "Shipping_Modes": "vw_shipping_mode_comparison",
        "Category_Profit": "vw_product_category_profitability",
        "Delivery_Status": "vw_late_delivery_rate",
        "Customer_Segments": "vw_customer_segment_performance",
        "High_Risk_Lanes": "vw_high_risk_shipment_analysis",
    }
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        for sheet_name, view_name in views_to_sheet.items():
            vdf = query_view(view_name, limit=5000)
            vdf.to_excel(writer, sheet_name=sheet_name, index=False)

        # Include ML evaluation table if available
        meta_path = settings.model_artifacts_dir / "model_metadata.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            ml_rows = []
            for mname, mres in meta.get("model_results", {}).items():
                tm = mres["test_metrics_05"]
                ml_rows.append({"model": mname, **{k: v for k, v in tm.items() if isinstance(v, (int, float, str))}})
            pd.DataFrame(ml_rows).to_excel(writer, sheet_name="ML_Model_Metrics", index=False)

    print(f"Exported Excel workbook: {xlsx_path}")


if __name__ == "__main__":
    main()
