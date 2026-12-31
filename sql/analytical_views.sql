-- NEXCHAIN AI — Standalone Analytical SQL Views (SQLite & PostgreSQL compatible)
-- Source schema: dim_departments, dim_categories, dim_products, dim_customers, dim_orders, fact_order_items

-- 1. Monthly Delivery Performance
DROP VIEW IF EXISTS vw_monthly_delivery_performance;
CREATE VIEW vw_monthly_delivery_performance AS
SELECT
    f.order_year_month,
    f.order_year,
    f.order_month,
    COUNT(DISTINCT f.order_id) AS unique_orders,
    COUNT(f.order_item_id) AS order_items,
    ROUND(SUM(f.net_sales), 2) AS net_revenue,
    ROUND(SUM(f.gross_sales), 2) AS gross_sales,
    ROUND(SUM(f.order_profit), 2) AS total_profit,
    ROUND(CASE WHEN SUM(f.net_sales) > 0 THEN SUM(f.order_profit) * 100.0 / SUM(f.net_sales) ELSE 0 END, 2) AS profit_margin_pct,
    SUM(f.late_delivery_risk) AS late_items,
    ROUND(AVG(f.late_delivery_risk) * 100.0, 2) AS late_delivery_rate_pct,
    ROUND(AVG(f.days_for_shipping_real), 2) AS avg_shipping_days,
    SUM(f.is_loss_making) AS loss_making_items
FROM fact_order_items f
GROUP BY f.order_year_month, f.order_year, f.order_month
ORDER BY f.order_year_month;

-- 2. Regional Order Performance
DROP VIEW IF EXISTS vw_regional_order_performance;
CREATE VIEW vw_regional_order_performance AS
SELECT
    o.market,
    o.order_region,
    COUNT(DISTINCT f.order_id) AS unique_orders,
    COUNT(f.order_item_id) AS order_items,
    ROUND(SUM(f.net_sales), 2) AS net_revenue,
    ROUND(SUM(f.order_profit), 2) AS total_profit,
    ROUND(CASE WHEN SUM(f.net_sales) > 0 THEN SUM(f.order_profit) * 100.0 / SUM(f.net_sales) ELSE 0 END, 2) AS profit_margin_pct,
    ROUND(AVG(f.late_delivery_risk) * 100.0, 2) AS late_delivery_rate_pct,
    ROUND(AVG(f.days_for_shipping_real), 2) AS avg_shipping_days,
    ROUND(AVG(f.shipping_delay_days), 2) AS avg_delay_days,
    SUM(f.is_loss_making) AS loss_making_items
FROM fact_order_items f
JOIN dim_orders o ON f.order_id = o.order_id
GROUP BY o.market, o.order_region
ORDER BY net_revenue DESC;

-- 3. Shipping Mode Comparison
DROP VIEW IF EXISTS vw_shipping_mode_comparison;
CREATE VIEW vw_shipping_mode_comparison AS
SELECT
    o.shipping_mode,
    COUNT(DISTINCT f.order_id) AS unique_orders,
    COUNT(f.order_item_id) AS order_items,
    ROUND(SUM(f.net_sales), 2) AS net_revenue,
    ROUND(SUM(f.order_profit), 2) AS total_profit,
    ROUND(AVG(f.days_for_shipment_scheduled), 2) AS avg_scheduled_days,
    ROUND(AVG(f.days_for_shipping_real), 2) AS avg_actual_days,
    ROUND(AVG(f.shipping_delay_days), 2) AS avg_delay_days,
    ROUND(AVG(f.late_delivery_risk) * 100.0, 2) AS late_delivery_rate_pct,
    SUM(f.is_canceled_or_fraud) AS canceled_or_fraud_items
FROM fact_order_items f
JOIN dim_orders o ON f.order_id = o.order_id
GROUP BY o.shipping_mode
ORDER BY late_delivery_rate_pct DESC;

-- 4. Product Category Profitability
DROP VIEW IF EXISTS vw_product_category_profitability;
CREATE VIEW vw_product_category_profitability AS
SELECT
    d.department_name,
    p.category_name,
    COUNT(DISTINCT p.product_card_id) AS distinct_products,
    SUM(f.quantity) AS units_sold,
    ROUND(SUM(f.net_sales), 2) AS net_revenue,
    ROUND(SUM(f.order_profit), 2) AS total_profit,
    ROUND(CASE WHEN SUM(f.net_sales) > 0 THEN SUM(f.order_profit) * 100.0 / SUM(f.net_sales) ELSE 0 END, 2) AS profit_margin_pct,
    ROUND(AVG(f.discount_rate) * 100.0, 2) AS avg_discount_pct,
    SUM(f.is_loss_making) AS loss_making_items,
    ROUND(SUM(CASE WHEN f.order_profit < 0 THEN f.order_profit ELSE 0 END), 2) AS total_loss_amount
FROM fact_order_items f
JOIN dim_products p ON f.product_card_id = p.product_card_id
JOIN dim_departments d ON p.department_id = d.department_id
GROUP BY d.department_name, p.category_name
ORDER BY net_revenue DESC;

-- 5. Late Delivery Status Breakdown
DROP VIEW IF EXISTS vw_late_delivery_rate;
CREATE VIEW vw_late_delivery_rate AS
SELECT
    o.delivery_status,
    COUNT(f.order_item_id) AS order_items,
    ROUND(COUNT(f.order_item_id) * 100.0 / (SELECT COUNT(*) FROM fact_order_items), 2) AS share_pct,
    ROUND(AVG(f.days_for_shipping_real), 2) AS avg_actual_days,
    ROUND(AVG(f.days_for_shipment_scheduled), 2) AS avg_scheduled_days,
    ROUND(SUM(f.net_sales), 2) AS net_revenue
FROM fact_order_items f
JOIN dim_orders o ON f.order_id = o.order_id
GROUP BY o.delivery_status
ORDER BY order_items DESC;

-- 6. Order-Level Profit and Loss
DROP VIEW IF EXISTS vw_order_level_profit_loss;
CREATE VIEW vw_order_level_profit_loss AS
SELECT
    o.order_id,
    o.order_date,
    o.market,
    o.order_region,
    o.shipping_mode,
    o.delivery_status,
    c.customer_segment,
    COUNT(f.order_item_id) AS item_count,
    ROUND(SUM(f.net_sales), 2) AS net_revenue,
    ROUND(SUM(f.order_profit), 2) AS order_profit,
    CASE WHEN SUM(f.order_profit) < 0 THEN 1 ELSE 0 END AS is_loss_making_order
FROM dim_orders o
JOIN fact_order_items f ON o.order_id = f.order_id
JOIN dim_customers c ON o.customer_id = c.customer_id
GROUP BY o.order_id, o.order_date, o.market, o.order_region, o.shipping_mode, o.delivery_status, c.customer_segment;

-- 7. Customer Segment Performance
DROP VIEW IF EXISTS vw_customer_segment_performance;
CREATE VIEW vw_customer_segment_performance AS
SELECT
    c.customer_segment,
    COUNT(DISTINCT c.customer_id) AS unique_customers,
    COUNT(DISTINCT f.order_id) AS unique_orders,
    ROUND(SUM(f.net_sales), 2) AS net_revenue,
    ROUND(SUM(f.order_profit), 2) AS total_profit,
    ROUND(SUM(f.net_sales) * 1.0 / COUNT(DISTINCT f.order_id), 2) AS avg_order_value,
    ROUND(AVG(f.late_delivery_risk) * 100.0, 2) AS late_delivery_rate_pct
FROM fact_order_items f
JOIN dim_orders o ON f.order_id = o.order_id
JOIN dim_customers c ON o.customer_id = c.customer_id
GROUP BY c.customer_segment;

-- 8. Monthly Demand Trends by Category
DROP VIEW IF EXISTS vw_demand_trends;
CREATE VIEW vw_demand_trends AS
SELECT
    f.order_year_month,
    p.category_name,
    d.department_name,
    COUNT(f.order_item_id) AS order_items,
    SUM(f.quantity) AS units_demanded,
    ROUND(SUM(f.net_sales), 2) AS net_revenue
FROM fact_order_items f
JOIN dim_products p ON f.product_card_id = p.product_card_id
JOIN dim_departments d ON p.department_id = d.department_id
GROUP BY f.order_year_month, p.category_name, d.department_name
ORDER BY f.order_year_month, p.category_name;

-- 9. High-Risk Shipment Lanes (Active Orders, n >= 25)
DROP VIEW IF EXISTS vw_high_risk_shipment_analysis;
CREATE VIEW vw_high_risk_shipment_analysis AS
SELECT
    o.shipping_mode,
    o.order_region,
    o.market,
    p.category_name,
    COUNT(f.order_item_id) AS active_items,
    SUM(f.late_delivery_risk) AS late_items,
    ROUND(AVG(f.late_delivery_risk) * 100.0, 2) AS late_rate_pct,
    ROUND(SUM(f.net_sales), 2) AS net_revenue_at_risk
FROM fact_order_items f
JOIN dim_orders o ON f.order_id = o.order_id
JOIN dim_products p ON f.product_card_id = p.product_card_id
WHERE f.is_canceled_or_fraud = 0
GROUP BY o.shipping_mode, o.order_region, o.market, p.category_name
HAVING COUNT(f.order_item_id) >= 25
ORDER BY late_rate_pct DESC, net_revenue_at_risk DESC;
