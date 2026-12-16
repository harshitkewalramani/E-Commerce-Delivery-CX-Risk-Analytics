# Public Olist source

Original publisher: Olist. [Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), distributed under CC BY-NC-SA 4.0; keep attribution and applicable non-commercial/share-alike terms.

Download the official archive and extract into data/raw before running analysis. Required CSVs:
- olist_orders_dataset.csv (99,441 rows)
- olist_order_items_dataset.csv (112,650)
- olist_order_reviews_dataset.csv (99,224)
- olist_customers_dataset.csv (99,441)
- olist_sellers_dataset.csv (3,095)
- olist_geolocation_dataset.csv (1,000,163)
- olist_products_dataset.csv (32,951)
- product_category_name_translation.csv

The correction initially downloaded an [attributed mirror](https://github.com/infobarbosa/dataset-olist); every working CSV was subsequently verified byte-for-byte against the official Kaggle archive. Source hashes are in outputs/reproduced/verification.json. Raw files, order-level scores and the generated SQLite database are ignored by Git.

The analytical cohort comprises 95,832 delivered, reviewed orders with item records. Original review text and identifiers are not needed in public aggregate outputs.

Published derived tables, charts and the existing workbook sample retain [Olist attribution and CC BY-NC-SA terms](../DATA_LICENSE.md). No operational deployment is asserted.
