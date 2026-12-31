# NEXCHAIN AI — Power BI Executive Dashboard Guide

This directory provides ready-to-import star-schema exports, analytical views, and DAX measures so you can build or refresh the **NEXCHAIN AI Executive Power BI Report** with exact metric parity to SQLite/PostgreSQL, FastAPI, and Streamlit.

> **Important Transparency Note:** A binary `.pbix` file must be saved inside Power BI Desktop on Windows. Run `python scripts/export_powerbi.py` to generate fresh CSV star-schema tables and `NEXCHAIN_PowerBI_Views.xlsx` from the verified DataCo dataset, then follow the 5-step setup below.

## 1. Export Fresh Star-Schema Data

```bash
python scripts/export_powerbi.py
```

This creates `powerbi/exports/` containing:
- `fact_order_items.csv` (180,519 line items)
- `dim_orders.csv` (65,752 unique orders)
- `dim_customers.csv` (20,652 customers)
- `dim_products.csv` (118 products)
- `dim_categories.csv` (51 category IDs)
- `dim_departments.csv` (11 departments)
- `NEXCHAIN_PowerBI_Views.xlsx` (all analytical views + ML model evaluation table)

## 2. Star-Schema Relationships (Model View)

Create single-direction (`Many → One`) relationships:
- `fact_order_items[order_id]` → `dim_orders[order_id]`
- `fact_order_items[product_card_id]` → `dim_products[product_card_id]`
- `dim_orders[customer_id]` → `dim_customers[customer_id]`
- `dim_products[category_id]` → `dim_categories[category_id]`
- `dim_categories[department_id]` → `dim_departments[department_id]`

## 3. Add DAX Measures

Open **Modeling → New Table** (`_Measures`) and paste measures from [`dax_measures.dax`](dax_measures.dax).

## 4. Recommended 4-Page Executive Report Layout

| Page | Visuals | Slicers |
|---|---|---|
| **1. Executive Overview** | KPI cards (Orders, Net Revenue, Profit, Margin %, Active Late %, AOV), Monthly Revenue & Profit combo line/column chart, Delivery Status donut | Date, Market, Region, Shipping Mode, Segment |
| **2. Delivery & SLA Risk** | Active Late Rate by Shipping Mode (actual vs. scheduled days bar), Region delay heatmap, Delivery status breakdown matrix | Market, Shipping Mode, Category |
| **3. Profit Leakage** | Category Net Revenue vs. Profit Margin scatter, Discount Band vs. Loss Rate column chart, Loss-Making Orders table (sorted ascending by profit) | Department, Category, Shipping Mode |
| **4. Regional Intelligence** | Filled Map using `dim_orders[order_country]` (English normalized names), Market KPI table, Shipping Mode mix 100% stacked bar | Market, Region |

## 5. Design Theme

- Canvas background: `#F8FAFC` (crisp off-white)
- Header / Sidebar accent: `#0B1F3A` (deep enterprise navy)
- Primary series: `#1D4ED8` (royal blue)
- Positive / On-time: `#0F766E` (teal)
- Warning / Delay: `#D97706` (amber)
- Loss / Critical Risk: `#DC2626` (crimson)
