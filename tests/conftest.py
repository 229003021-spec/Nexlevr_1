"""Shared pytest path configuration and small controlled test datasets."""

from __future__ import annotations

from pathlib import Path
import sys

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def sample_raw_df() -> pd.DataFrame:
    """Small raw dataset exercising duplicates, mixed dates, aliases, and invalid values."""
    return pd.DataFrame(
        [
            {
                "order_id": "ORD-001",
                "order_date": "2026-11-16",
                "customer_id": "CUST-01",
                "product_name": "Mechanical Keyboard",
                "product_category": " electronics ",
                "quantity_sold": 2,
                "unit_price": 50.0,
                "total_sales": 100.0,
                "region": " north ",
                "payment_method": "upi",
                "order_status": "completed",
            },
            # Exact duplicate of ORD-001
            {
                "order_id": "ORD-001",
                "order_date": "2026-11-16",
                "customer_id": "CUST-01",
                "product_name": "Mechanical Keyboard",
                "product_category": " electronics ",
                "quantity_sold": 2,
                "unit_price": 50.0,
                "total_sales": 100.0,
                "region": " north ",
                "payment_method": "upi",
                "order_status": "completed",
            },
            # DD-MM-YYYY date + missing total_sales + COD alias + missing customer_id
            {
                "order_id": "ORD-002",
                "order_date": "24-11-2026",
                "customer_id": None,
                "product_name": "USB-C Hub",
                "product_category": "Electronics",
                "quantity_sold": 3,
                "unit_price": 20.0,
                "total_sales": None,
                "region": None,
                "payment_method": "COD",
                "order_status": "Completed",
            },
            # Cancelled order with mismatched total_sales
            {
                "order_id": "ORD-003",
                "order_date": "2026/11/25",
                "customer_id": "CUST-02",
                "product_name": "Desk Lamp",
                "product_category": "home & kitchen",
                "quantity_sold": 1,
                "unit_price": 40.0,
                "total_sales": 999.0,
                "region": "South",
                "payment_method": "Credit Card",
                "order_status": "Cancelled",
            },
            # Returned order
            {
                "order_id": "ORD-004",
                "order_date": "2026-11-26",
                "customer_id": "CUST-03",
                "product_name": "Yoga Mat",
                "product_category": "Fitness & Outdoors",
                "quantity_sold": 1,
                "unit_price": 30.0,
                "total_sales": 30.0,
                "region": "West",
                "payment_method": None,
                "order_status": "Returned",
            },
            # Invalid date (must be dropped)
            {
                "order_id": "ORD-005",
                "order_date": "2026-13-45",
                "customer_id": "CUST-04",
                "product_name": "Yoga Mat",
                "product_category": "Fitness & Outdoors",
                "quantity_sold": 1,
                "unit_price": 30.0,
                "total_sales": 30.0,
                "region": "East",
                "payment_method": "UPI",
                "order_status": "Completed",
            },
            # Invalid non-numeric quantity (must be dropped)
            {
                "order_id": "ORD-006",
                "order_date": "2026-11-27",
                "customer_id": "CUST-05",
                "product_name": "Yoga Mat",
                "product_category": "Fitness & Outdoors",
                "quantity_sold": "two",
                "unit_price": 30.0,
                "total_sales": 60.0,
                "region": "East",
                "payment_method": "UPI",
                "order_status": "Completed",
            },
            # Invalid negative price (must be dropped)
            {
                "order_id": "ORD-007",
                "order_date": "2026-11-27",
                "customer_id": "CUST-06",
                "product_name": "Yoga Mat",
                "product_category": "Fitness & Outdoors",
                "quantity_sold": 1,
                "unit_price": -10.0,
                "total_sales": -10.0,
                "region": "East",
                "payment_method": "UPI",
                "order_status": "Completed",
            },
        ]
    )


@pytest.fixture
def sample_cleaned_df() -> pd.DataFrame:
    """Controlled cleaned dataset spanning two consecutive Monday-Sunday weeks."""
    df = pd.DataFrame(
        [
            # Week 1: 2026-11-16 to 2026-11-22 (Completed total = 200.0)
            {
                "order_id": "ORD-101",
                "order_date": "2026-11-16",
                "customer_id": "CUST-01",
                "product_name": "Monitor",
                "product_category": "Electronics",
                "quantity_sold": 1,
                "unit_price": 150.0,
                "total_sales": 150.0,
                "region": "North",
                "payment_method": "Credit Card",
                "order_status": "Completed",
                "is_revenue_valid": True,
                "net_revenue": 150.0,
            },
            {
                "order_id": "ORD-102",
                "order_date": "2026-11-18",
                "customer_id": "CUST-02",
                "product_name": "Mouse",
                "product_category": "Electronics",
                "quantity_sold": 2,
                "unit_price": 25.0,
                "total_sales": 50.0,
                "region": "South",
                "payment_method": "UPI",
                "order_status": "Completed",
                "is_revenue_valid": True,
                "net_revenue": 50.0,
            },
            # Week 2: 2026-11-23 to 2026-11-29 (Completed total = 300.0 -> +50% WoW)
            {
                "order_id": "ORD-103",
                "order_date": "2026-11-24",
                "customer_id": "CUST-01",
                "product_name": "Monitor",
                "product_category": "Electronics",
                "quantity_sold": 2,
                "unit_price": 150.0,
                "total_sales": 300.0,
                "region": "North",
                "payment_method": "Credit Card",
                "order_status": "Completed",
                "is_revenue_valid": True,
                "net_revenue": 300.0,
            },
            {
                "order_id": "ORD-104",
                "order_date": "2026-11-25",
                "customer_id": "UNKNOWN",
                "product_name": "Chair",
                "product_category": "Office Supplies",
                "quantity_sold": 1,
                "unit_price": 120.0,
                "total_sales": 120.0,
                "region": "East",
                "payment_method": "Cash on Delivery",
                "order_status": "Cancelled",
                "is_revenue_valid": False,
                "net_revenue": 0.0,
            },
            {
                "order_id": "ORD-105",
                "order_date": "2026-11-26",
                "customer_id": "CUST-03",
                "product_name": "Yoga Mat",
                "product_category": "Fitness & Outdoors",
                "quantity_sold": 1,
                "unit_price": 40.0,
                "total_sales": 40.0,
                "region": "West",
                "payment_method": "Debit Card",
                "order_status": "Returned",
                "is_revenue_valid": False,
                "net_revenue": 0.0,
            },
        ]
    )
    df["order_date"] = pd.to_datetime(df["order_date"])
    return df
