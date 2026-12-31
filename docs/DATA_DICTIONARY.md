# NEXCHAIN AI — Data Dictionary & Leakage Governance

**Verified Primary Source:** DataCo Smart Supply Chain for Big Data Analysis
- **Original Official Host:** Mendeley Data — Constante, Silva & Pereira (2019), DOI `10.17632/8gx2fvg2k6.5`
- **Verified Kaggle Mirror:** `shashwatwork/dataco-smart-supply-chain-for-big-data-analysis` (CC0: Public Domain)
- *(Note: `shashwatnegi25/dataco-smart-supply-chain-for-big-data-analysis` returned HTTP 404 during verification.)*
- **Shape:** 180,519 order line items · 65,752 unique orders · 53 raw columns · Jan 2015 – Jan 2018

## ML Feature Governance Classification

| Raw Column | Clean Column | Role / Governance | Notes |
|---|---|---|---|
| `Late_delivery_risk` | `late_delivery_risk` | **TARGET (y)** | 1 if late delivery, 0 otherwise. Active cohort excludes CANCELED/SUSPECTED_FRAUD. |
| `Days for shipping (real)` | `days_for_shipping_real` | **EXCLUDED (Leakage)** | Post-shipment outcome. `real > scheduled` deterministically equals target on active orders. |
| `shipping date (DateOrders)` | `shipping_date` | **EXCLUDED (Leakage)** | Post-order timestamp; subtracting `order_date` leaks transit time. |
| `Delivery Status` | `delivery_status` | **EXCLUDED (Leakage)** | Direct label mapping of target. |
| `Order Status` | `order_status` | **EXCLUDED (Leakage)** | Post-order lifecycle state (used only to define active ML cohort). |
| `Order Profit Per Order` | `order_profit` | **Analytics Only** | Excluded from early prediction model to prevent realized fulfillment cost leakage. |
| `Benefit per order` | *(dropped)* | **Dropped (Duplicate)** | Exact duplicate of `Order Profit Per Order` (max abs diff = `0.0`). |
| `Sales per customer` | *(dropped)* | **Dropped (Duplicate)** | Exact duplicate of `Order Item Total` (max abs diff = `0.0`). |
| `Product Description` | *(dropped)* | **Dropped (Null)** | 100% null (180,519 missing). |
| `Customer Email` / `Password` | *(dropped)* | **Dropped (Constant)** | Masked `'XXXXXXXXX'`. |
| `Product Status` | *(dropped)* | **Dropped (Constant)** | Zero-variance `0`. |
| `Days for shipment (scheduled)` | `days_for_shipment_scheduled` | **ML Feature** | Known at order placement (0, 1, 2, or 4 days). |
| `Shipping Mode` | `shipping_mode` | **ML Feature** | Known at checkout (Same Day, First, Second, Standard Class). |
| `order date (DateOrders)` | `order_date` | **ML Feature (derived)** | Calendar features only (`month`, `dow`, `hour`, cyclical sin/cos). |
| `Order Region` / `Market` | `order_region` / `market` | **ML Feature** | Whitespace normalized (e.g., `'South of  USA'` → `'South of USA'`). |
| `Order Country` | `order_country` / `order_country_iso3` | **Analytics & Map** | Spanish country names normalized to English & ISO-3166 alpha-3. |
| `Latitude` / `Longitude` | `customer_latitude` / `customer_longitude` | **Caveat** | Customer billing location (US/PR), **NOT** destination `Order City`. |
| `Customer State` | `customer_state_clean` | **ML Feature** | Numeric zip-entry anomalies (`95758`, `91732`) flagged as `'CA (zip-entry)'`. |
| `Order Zipcode` | `order_zipcode` | **Flagged Missing** | 86.24% null (155,679); filled with `'Unknown'` + `order_zipcode_missing` flag. |
