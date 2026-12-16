# SQL

Ecommerce_Delivery_CX_Risk_Analytics.sql is a SQLite-compatible query library. scripts/reproduce.py creates outputs/reproduced/olist_analytics.sqlite with olist_orders_dataset, olist_order_reviews_dataset and order_level_analytics, then executes all eight SELECT statements. The analytical table uses one row per delivered/reviewed order; category is the highest-value primary category.

The database is generated locally and ignored by Git.
