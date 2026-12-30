PriceSense - India E-Commerce Price & Review Dataset
====================================================

38 popular Indian-market products across 9 categories, with 120 days of daily
prices (2026-07-07 to 2026-11-04), festive sale events and customer reviews.
This is the same dataset shown in the PriceSense price & sentiment tracker website.

IMPORTANT - DATA ORIGIN
-----------------------
This is a DEMO / SYNTHETIC dataset, not scraped live data.
  * MRPs and current prices are approximate typical Indian selling prices
    (Amazon.in / Flipkart style), entered by hand.
  * Price history is SIMULATED: prices drift and dip during Indian sale events
    (Diwali, Independence Day, Navratri, etc.), with category-specific sale depth.
  * Reviews are hand-written samples in Indian English / Hinglish; reviewer
    names are fictional.
Use it for learning, data analysis practice, dashboards and demos - not as
real market data.

FILES
-----
products.csv              (38 rows) one row per product
    product_id, brand, product_name, category, mrp_inr, current_price_inr,
    discount_pct, lowest_price_120d_inr, highest_price_120d_inr,
    avg_rating, review_count

price_history_daily.csv   (4,598 rows) one price per product per day
    product_id, product, date, price_inr, discount_pct (off MRP),
    sale_event (blank if no sale that day)

price_changes.csv         (1,244 rows) only the moments a price changed
    product_id, product, timestamp_utc, new_price_inr

reviews.csv               (179 rows) customer reviews
    product_id, product, reviewer, rating (1-5), title, review

sale_events.csv           (9 rows) Indian online sale calendar (approx. dates)
    event, start_date, end_date

category_dynamics.csv     (9 rows) simulation settings per category
    category, max_sale_discount_pct, daily_price_change_prob

Join everything on product_id.

CATEGORIES
----------
Audio, Wearables, Smartphones, Laptops & Tablets, Home & Kitchen,
Beauty & Skincare, Grooming, Fashion & Footwear, Travel

Files are UTF-8 CSV (open directly in Excel, Google Sheets, pandas, etc.).
Prices are in Indian Rupees (INR).
