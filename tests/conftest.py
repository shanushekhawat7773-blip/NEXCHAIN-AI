"""Shared pytest fixtures using real synthetic-minimal DataCo-shaped records."""

from __future__ import annotations

import pandas as pd
import pytest


@pytest.fixture
def sample_raw_df() -> pd.DataFrame:
    """Create a realistic mini DataCo raw dataframe matching all 53 schema columns."""
    rows = []
    base_dates = [
        ("1/10/2016 10:00", "1/12/2016 10:00", 2, 1, "First Class", "Late delivery", 1, "COMPLETE", 200.0, 20.0, 0.10, 180.0, 40.0),
        ("1/15/2016 11:30", "1/18/2016 11:30", 3, 4, "Standard Class", "Advance shipping", 0, "COMPLETE", 100.0, 0.0, 0.00, 100.0, -25.0),
        ("2/05/2016 09:00", "2/09/2016 09:00", 4, 2, "Second Class", "Late delivery", 1, "PENDING", 150.0, 15.0, 0.10, 135.0, 12.0),
        ("2/12/2016 15:00", "2/14/2016 15:00", 2, 1, "First Class", "Shipping canceled", 0, "CANCELED", 300.0, 30.0, 0.10, 270.0, -10.0),
        ("3/01/2016 08:00", "3/01/2016 20:00", 0, 0, "Same Day", "Shipping on time", 0, "CLOSED", 80.0, 4.0, 0.05, 76.0, 22.0),
        ("3/20/2016 14:00", "3/25/2016 14:00", 5, 4, "Standard Class", "Late delivery", 1, "COMPLETE", 250.0, 25.0, 0.10, 225.0, 3.0),
    ]
    for i, (od, sd, real_d, sched_d, mode, dstat, late, ostat, sales, disc, drate, total, profit) in enumerate(base_dates, start=1):
        rows.append(
            {
                "Type": "DEBIT" if i % 2 == 0 else "TRANSFER",
                "Days for shipping (real)": real_d,
                "Days for shipment (scheduled)": sched_d,
                "Benefit per order": profit,
                "Sales per customer": total,
                "Delivery Status": dstat,
                "Late_delivery_risk": late,
                "Category Id": 17,
                "Category Name": "Cleats ",
                "Customer City": "Caguas",
                "Customer Country": "EE. UU." if i % 2 == 0 else "Puerto Rico",
                "Customer Email": "XXXXXXXXX",
                "Customer Fname": "Test",
                "Customer Id": 100 + i,
                "Customer Lname": None if i == 1 else f"User{i}",
                "Customer Password": "XXXXXXXXX",
                "Customer Segment": "Consumer" if i <= 3 else "Corporate",
                "Customer State": "95758" if i == 2 else "PR",
                "Customer Street": "123 Main St",
                "Customer Zipcode": None if i == 1 else 95758.0,
                "Department Id": 4,
                "Department Name": "Apparel",
                "Latitude": 18.25,
                "Longitude": -66.03,
                "Market": "Europe" if i <= 3 else "LATAM",
                "Order City": "Paris" if i <= 3 else "Mexico City",
                "Order Country": "Francia" if i <= 3 else "México",
                "Order Customer Id": 100 + i,
                "order date (DateOrders)": od,
                "Order Id": 1000 + i,
                "Order Item Cardprod Id": 500 + (i % 2),
                "Order Item Discount": disc,
                "Order Item Discount Rate": drate,
                "Order Item Id": 2000 + i,
                "Order Item Product Price": sales,
                "Order Item Profit Ratio": round(profit / total, 4),
                "Order Item Quantity": 1,
                "Sales": sales,
                "Order Item Total": total,
                "Order Profit Per Order": profit,
                "Order Region": "South of  USA" if i == 1 else "Western Europe",
                "Order State": "Ile-de-France",
                "Order Status": ostat,
                "Order Zipcode": None,
                "Product Card Id": 500 + (i % 2),
                "Product Category Id": 17,
                "Product Description": None,
                "Product Image": "http://example.com/img",
                "Product Name": " Test Product ",
                "Product Price": sales,
                "Product Status": 0,
                "shipping date (DateOrders)": sd,
                "Shipping Mode": mode,
            }
        )
    return pd.DataFrame(rows)
