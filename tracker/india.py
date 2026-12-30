"""India demo catalogue, festive sale calendar and demo review pools.

IMPORTANT: catalogue prices are APPROXIMATE typical Indian selling prices / MRPs
written by hand for the demo, not live data. Price history is simulated and
reviews are samples. Everything seeded from here is stored with
origin='catalogue' (never re-scraped) and synthetic=1 price points / 'demo'
reviews, and the dashboard labels it as such. For real ₹ prices, feed an
official API export through tracker.importer.
"""
from datetime import date
from typing import Dict, List, Tuple

# (name, brand, category, mrp, typical price)
CATALOGUE: List[Tuple[str, str, str, int, int]] = [
    # Audio
    ("Airdopes 141 TWS Earbuds", "boAt", "Audio", 4490, 1299),
    ("Rockerz 450 Bluetooth Headphones", "boAt", "Audio", 3990, 1499),
    ("Buds VS104 TWS Earbuds", "Noise", "Audio", 3499, 1099),
    ("Nord Buds 3 TWS", "OnePlus", "Audio", 2999, 2299),
    ("WH-1000XM5 Noise Cancelling Headphones", "Sony", "Audio", 34990, 26990),
    ("Tune 770NC Wireless Headphones", "JBL", "Audio", 9999, 6999),
    # Wearables
    ("ColorFit Pro 6 Smartwatch", "Noise", "Wearables", 7999, 4999),
    ("Wave Sigma 3 Smartwatch", "boAt", "Wearables", 7499, 1199),
    ("Phoenix Ultra Smartwatch", "Fire-Boltt", "Wearables", 8999, 1799),
    ("Smart 3 AMOLED Smartwatch", "Titan", "Wearables", 11995, 7995),
    # Smartphones
    ("Redmi Note 14 5G (8GB/128GB)", "Xiaomi", "Smartphones", 21999, 17999),
    ("Galaxy M35 5G (6GB/128GB)", "Samsung", "Smartphones", 24999, 16999),
    ("Z9 5G (8GB/128GB)", "iQOO", "Smartphones", 24999, 19999),
    ("Agni 3 5G (8GB/128GB)", "Lava", "Smartphones", 24999, 20999),
    ("Phone (3a) (8GB/128GB)", "Nothing", "Smartphones", 27999, 24999),
    # Laptops & Tablets
    ("IdeaPad Slim 3 Ryzen 5 Laptop", "Lenovo", "Laptops & Tablets", 75890, 52990),
    ("15s Core i5 13th Gen Laptop", "HP", "Laptops & Tablets", 62000, 44990),
    ("iPad 10th Gen Wi-Fi 64GB", "Apple", "Laptops & Tablets", 34900, 29900),
    # Home & Kitchen
    ("Iris 750W Mixer Grinder", "Prestige", "Home & Kitchen", 5195, 2799),
    ("HL7756 750W Mixer Grinder", "Philips", "Home & Kitchen", 6995, 3599),
    ("Amaze 1.5L Electric Kettle", "Pigeon", "Home & Kitchen", 1295, 599),
    ("Smart 3-Burner Glass Gas Stove", "Butterfly", "Home & Kitchen", 8950, 3999),
    ("Orthopedic Memory Foam Mattress (Queen)", "Wakefit", "Home & Kitchen", 24999, 14499),
    ("Thermosteel Flip Lid Flask 1L", "Milton", "Home & Kitchen", 1500, 899),
    # Beauty & Skincare
    ("10% Niacinamide Face Serum 30ml", "Minimalist", "Beauty & Skincare", 599, 569),
    ("Onion Hair Oil 250ml", "Mamaearth", "Beauty & Skincare", 599, 389),
    ("Green Tea Pore Cleansing Face Wash", "Plum", "Beauty & Skincare", 395, 355),
    ("Matte Attack Transferproof Lipstick", "SUGAR", "Beauty & Skincare", 899, 699),
    ("9to5 Primer + Matte Foundation", "Lakmé", "Beauty & Skincare", 650, 520),
    # Grooming
    ("BT3221 Beard Trimmer", "Philips", "Grooming", 1995, 1299),
    ("Beard Growth Oil 50ml", "Beardo", "Grooming", 499, 399),
    ("Charcoal Face Wash 100ml", "The Man Company", "Grooming", 349, 299),
    # Fashion & Footwear
    ("North Plus Running Shoes", "Campus", "Fashion & Footwear", 2199, 1499),
    ("511 Slim Fit Jeans", "Levi's", "Fashion & Footwear", 3599, 1799),
    ("Cotton Straight Kurta", "Fabindia", "Fashion & Footwear", 1990, 1990),
    ("Oversized Graphic T-Shirt", "Bewakoof", "Fashion & Footwear", 999, 449),
    # Travel
    ("The Transit Cabin Luggage", "Mokobara", "Travel", 7999, 5999),
    ("Pentagon 55cm Cabin Trolley", "Safari", "Travel", 6200, 2599),
]

# Approximate dates of Indian online sale events (for annotations and simulation).
SALE_EVENTS: List[Tuple[str, date, date]] = [
    ("Republic Day Sale", date(2026, 1, 16), date(2026, 1, 21)),
    ("Holi Sale", date(2026, 2, 27), date(2026, 3, 3)),
    ("Prime Day / Summer Sale", date(2026, 7, 12), date(2026, 7, 14)),
    ("Independence Day Sale", date(2026, 8, 6), date(2026, 8, 11)),
    ("Big Festive Sale (Navratri)", date(2026, 9, 23), date(2026, 10, 3)),
    ("Diwali Sale", date(2026, 10, 30), date(2026, 11, 8)),
    ("Black Friday Sale", date(2026, 11, 27), date(2026, 11, 30)),
    ("Year End Sale", date(2026, 12, 20), date(2026, 12, 31)),
    ("Republic Day Sale", date(2027, 1, 15), date(2027, 1, 20)),
]

# How deep sales go per category (fraction off the regular price) and how often
# the regular price is nudged.
CATEGORY_DYNAMICS: Dict[str, Tuple[float, float]] = {
    "Audio": (0.22, 0.10), "Wearables": (0.25, 0.12), "Smartphones": (0.12, 0.05),
    "Laptops & Tablets": (0.14, 0.05), "Home & Kitchen": (0.18, 0.06),
    "Beauty & Skincare": (0.10, 0.03), "Grooming": (0.15, 0.05),
    "Fashion & Footwear": (0.30, 0.08), "Travel": (0.28, 0.06),
}

REVIEWERS = [
    "Priya, Bengaluru", "Rahul, Pune", "Ananya, Delhi", "Arjun, Chennai", "Sneha, Hyderabad",
    "Vikram, Jaipur", "Meera, Kochi", "Rohan, Mumbai", "Kavya, Ahmedabad", "Aditya, Lucknow",
    "Ishita, Kolkata", "Karan, Chandigarh", "Divya, Indore", "Sanjay, Coimbatore",
    "Neha, Bhopal", "Farhan, Nagpur", "Pooja, Surat", "Manish, Patna",
]

# (rating, title, body) - general pools per category; the seed samples from these.
REVIEW_POOLS: Dict[str, List[Tuple[int, str, str]]] = {
    "Audio": [
        (5, "Paisa vasool", "Bass is punchy and battery easily lasts two days. Totally paisa vasool at this price."),
        (5, "Great for commute", "Use it daily on the Mumbai local, noise cancellation is excellent and the fit is comfortable."),
        (4, "Good sound", "Sound quality is really good for the price. Case feels a bit plasticky though."),
        (4, "Solid buy in the sale", "Got it in the festive sale, great value. Calls are clear indoors."),
        (3, "Average mic", "Music is nice but the mic is poor in traffic, people can't hear me properly."),
        (2, "Connection issues", "Left earbud keeps disconnecting. Very annoying during calls."),
        (1, "Stopped working", "Stopped charging after one month. Service centre was not helpful at all. Bakwas experience."),
        (5, "Mast product", "Mast sound, fast pairing with my phone and the app is easy to use."),
        (3, "Okay okay", "Decent but the latency in games is noticeable. Fine for music."),
        (2, "Uncomfortable", "Hurts my ears after an hour. Returned it."),
    ],
    "Wearables": [
        (5, "Excellent display", "AMOLED display is bright even in Chennai sun. Battery lasts a week. Love it."),
        (4, "Good for fitness", "Step count and sleep tracking are fairly accurate. Strap is comfortable."),
        (4, "Value for money", "Lots of features for the price, calling works well."),
        (3, "Heart rate so-so", "Heart rate readings are not accurate during workouts. Otherwise fine."),
        (2, "App is buggy", "The companion app keeps crashing and notifications are delayed. Disappointed."),
        (1, "Strap broke", "Strap broke in two weeks and the replacement took a month. Waste of money."),
        (5, "Perfect gift", "Bought it as a Raksha Bandhan gift, my brother loves it. Looks premium."),
        (3, "Average", "Looks good but the GPS is not reliable and the battery drains fast with always-on display."),
    ],
    "Smartphones": [
        (5, "Best in segment", "Smooth performance, great camera in daylight and the battery easily lasts a full day."),
        (4, "Solid all-rounder", "Display is crisp, 5G works well on Jio. Some bloatware but can be removed."),
        (4, "Good camera", "Portrait shots are impressive. Low light photos are average."),
        (3, "Heating issue", "Phone gets warm while gaming and charging. Otherwise decent."),
        (2, "Too many ads", "Too many ads and pre-installed apps in the UI. Very annoying."),
        (5, "Zabardast battery", "Zabardast battery backup and fast charging. Very happy with the purchase."),
        (1, "Defective unit", "Received a defective unit with a dead pixel. Replacement process was horrible."),
        (4, "Great deal in sale", "Got it with bank offer in the festive sale, excellent value for money."),
        (3, "Average speaker", "Speaker is not loud enough and the haptics feel cheap."),
    ],
    "Laptops & Tablets": [
        (5, "Perfect for college", "Lightweight, fast boot and the battery lasts most of my college day. Highly recommend."),
        (4, "Good performance", "Handles coding and multitasking smoothly. Keyboard is comfortable."),
        (3, "Average display", "Display is dull and the speakers are weak. Performance is fine."),
        (2, "Slow delivery", "Delivery was late by a week and the box was damaged. Laptop works ok."),
        (4, "Value buy", "Great value with the exchange offer. Build quality is solid."),
        (1, "Hinge issue", "Hinge broke within three months. Very poor quality and support is useless."),
        (5, "Excellent", "Excellent screen and battery, perfect for Netflix and notes."),
    ],
    "Home & Kitchen": [
        (5, "Powerful motor", "Grinds idli and dosa batter smoothly. Powerful motor, very happy."),
        (4, "Good product", "Works well for daily cooking. A bit noisy but that is expected."),
        (5, "Excellent quality", "Excellent quality, sturdy build and easy to clean. Worth every rupee."),
        (3, "Okay", "Does the job but the lid does not fit tightly."),
        (2, "Leaks", "Started leaking after two months. Disappointed with the quality."),
        (1, "Damaged on arrival", "Product arrived damaged and the refund took weeks. Terrible experience."),
        (4, "Good for the price", "Good value for money, bought it during the Diwali sale."),
        (5, "Life changing sleep", "Back pain is much better since switching. Comfortable and firm."),
        (3, "Average", "Average product, expected better finish at this price."),
    ],
    "Beauty & Skincare": [
        (5, "Works great", "Reduced my acne marks in a month. Lightweight and non sticky, perfect for humid weather."),
        (4, "Good for oily skin", "Controls oil well in the Mumbai humidity. Fragrance is mild."),
        (4, "Nice product", "Nice texture and long lasting. Shade suits Indian skin tone."),
        (3, "No big difference", "Used it for six weeks, no big difference but no breakouts either."),
        (2, "Broke me out", "Caused small breakouts on my sensitive skin. Not for me."),
        (1, "Fake product?", "Packaging looked different and it smelled weird. Suspect it is fake. Returned."),
        (5, "Holy grail", "My holy grail product. Repurchased three times, absolutely love it."),
        (4, "Affordable", "Affordable and effective, good alternative to expensive brands."),
    ],
    "Grooming": [
        (5, "Sharp and quick", "Very sharp blades and the battery lasts weeks. Easy to clean."),
        (4, "Good beard care", "Beard feels softer and the fragrance is nice. Slight improvement in patchy areas."),
        (3, "Average results", "Smells good but no real growth after a month."),
        (2, "Irritation", "Caused some irritation on my skin. Not great."),
        (5, "Value for money", "Great value for money, using it daily without problems."),
        (4, "Nice", "Nice product, decent packaging and quick delivery."),
        (1, "Stopped charging", "Trimmer stopped charging after a few weeks. Waste of money."),
    ],
    "Fashion & Footwear": [
        (5, "Super comfortable", "Super comfortable for daily running, light and good grip. Fits true to size."),
        (4, "Good fit", "Fits well and the fabric feels premium. Colour is exactly as shown."),
        (3, "Size runs small", "Quality is fine but the size runs small. Order one size up."),
        (2, "Colour faded", "Colour faded after two washes. Disappointed."),
        (5, "Love the fabric", "Beautiful cotton fabric, perfect for the summer heat. Got many compliments."),
        (4, "Good quality", "Good stitching and quality for the price."),
        (1, "Sole came off", "Sole came off within a month. Very poor quality, bakwas product."),
        (3, "Okay", "Okay product, nothing special. Delivery was quick."),
    ],
    "Travel": [
        (5, "Sturdy and smooth", "Wheels are super smooth, survived three flights without a scratch. Love it."),
        (4, "Good cabin size", "Fits in the IndiGo cabin limit perfectly. Good organisation inside."),
        (3, "Scratches easily", "Looks premium but scratches easily. Functional though."),
        (2, "Zip issue", "Zip got stuck on the second trip. Not happy with the quality."),
        (5, "Worth it", "Worth the price, solid build and the lock feels secure."),
        (1, "Wheel broke", "One wheel broke on the first trip. Support asked me to courier it at my cost. Terrible."),
        (4, "Nice design", "Nice design and lightweight. Bought in the festive sale at a great price."),
    ],
}
