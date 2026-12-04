SHEETS = {
    "Settings": ["Key", "Value", "Note"],
    "Menu": ["Item Code", "Category", "Item Name", "Rate", "Tax Type", "Active", "Updated At"],
    "Guests": [
        "Guest ID", "Guest Name", "Room No", "Mobile",
        "Check-in", "Check-out", "Status", "Remarks", "Updated At",
    ],
    "References": ["Reference Name", "Commission %", "Mobile", "Active", "Updated At"],
    "Invoices": [
        "Invoice No", "Date", "Time", "Guest ID", "Guest Name", "Room No", "Table No", "Total Qty",
        "Sub Total (GST Items)", "Sub Total (MRP Items)", "Discount %", "Discount Amt",
        "Taxable Value", "CGST", "SGST", "Round Off", "Grand Total",
        "Reference", "Commission %", "Commission Amt",
        # Match Code.gs / existing Sheet header ("Paid / Adjusted")
        "Status", "Paid / Adjusted", "Balance", "Payment Status", "Created By", "PDF Link", "Updated At",
    ],
    "InvoiceItems": [
        "Invoice No", "Date", "Guest Name", "Item Code", "Item Name", "Category",
        "Qty", "Rate", "Amount", "Tax Type", "Status", "Updated At",
    ],
    "Receipts": [
        "Receipt No", "Date", "Time", "Guest ID", "Guest Name", "Room No", "Table No", "Type",
        "Cash", "Bank", "Bank Mode", "Total", "Remarks", "Received By",
        "Adjusted", "Unadjusted", "Updated At",
    ],
    "Adjustments": [
        "Adj ID", "Date", "Receipt No", "Invoice No", "Guest Name", "Amount", "Method", "By", "Updated At",
    ],
    "KOTs": [
        "KOT No", "Date", "Time", "Guest ID", "Guest Name", "Room No", "Table No", "Mobile",
        "Status", "Station", "Created By", "Delivered By", "Delivered At",
        "Invoice No", "Remarks", "Updated At",
    ],
    "KOTItems": [
        "KOT No", "Date", "Guest Name", "Item Code", "Item Name", "Category",
        "Qty", "Rate", "Amount", "Tax Type", "Status", "Updated At",
    ],
    # Password = plain text for recovery in Google Sheet; app also keeps Password Hash locally.
    "Users": ["Username", "Password", "Role", "Active", "Password Hash", "Updated At"],
    "AuditLog": ["Time", "User", "Action", "Record", "Old", "New"],
}

# Column letters for Invoices formulas (1-indexed A=1)
# … G Table No … Q Grand Total … U Status V Paid W Balance X Payment Status
INV_FORMULAS = {
    "Paid / Adjusted": "=SUMIF(Adjustments!$D:$D,$A{r},Adjustments!$F:$F)",
    "Balance": '=IF($U{r}="Cancelled",0,ROUND($Q{r}-$V{r},2))',
    "Payment Status": (
        '=IF($U{r}="Cancelled","Cancelled",'
        'IF($W{r}<=0,"Paid",IF($V{r}>0,"Partly Paid","Pending")))'
    ),
}

RC_FORMULAS = {
    "Adjusted": "=SUMIF(Adjustments!$C:$C,$A{r},Adjustments!$F:$F)",
    "Unadjusted": '=IF($H{r}="Refund",0,ROUND($L{r}-$O{r},2))',
}

DEFAULT_SETTINGS = [
    ("Business Name", "Samlaun Hospitality Pvt Ltd", ""),
    ("Bill Title", "Samlaun Food & Beverages", ""),
    ("Phone", "9999699468", ""),
    ("Email", "samlaunhospitality@gmail.com", ""),
    ("GSTIN", "05ABSCS8274L1ZF", ""),
    ("PAN", "ABSCS8274L", ""),
    ("SAC Code", "996331", ""),
    ("CGST %", "2.5", ""),
    ("SGST %", "2.5", ""),
    ("Invoice Prefix", "SH", ""),
    ("Receipt Prefix", "RC", ""),
    ("Refund Prefix", "RF", ""),
    ("Invoice Start No", "1", ""),
    ("Quick Discount %", "5,10,15,20", ""),
    ("Footer", "Thank You, Please Visit Again", ""),
    ("Drive Folder ID", "", "Set automatically or paste a folder ID"),
    ("Address", "", "Optional business address for invoices"),
    ("Public Base URL", "", "Guest bill links for WhatsApp, e.g. https://billing.example.com"),
    ("Report Frequency", "Daily", "Off | Daily | Weekly | Monthly — email Excel summary"),
    ("Report Email", "", "Leave blank to use Email above"),
    ("Dining Tables", "12", "How many tables to show on the KOT floor board"),
]

# (code, category, name, rate_or_None for MRP, tax_type)
_MENU_RAW: list[tuple[str, str, str, int | None, str]] = []


def _add(prefix: str, category: str, items: list[tuple[str, int | None]]) -> None:
    for i, (name, rate) in enumerate(items, start=1):
        tax = "MRP" if rate is None else "GST"
        _MENU_RAW.append((f"{prefix}{i:02d}", category, name, rate, tax))


_add("BF", "Breakfast", [
    ("Tea", 50), ("Black Coffee", 40), ("Coffee", 60), ("Poha", 150),
    ("Veg Grilled Sandwich", 160), ("Aloo Payaz Parantha", 140), ("Paneer Parantha", 160),
    ("Onion Parantha", 140), ("Mix Veg Parantha", 140), ("Egg Parantha", 140),
    ("Gobhi Parantha", 140), ("Aloo Puri", 160), ("Boiled Egg", 30), ("Bread Omellet", 120),
    ("Bread Toast", 60), ("Egg Bhurji", 180), ("Milk", 60), ("Bread Pakora", 60),
])
_add("SV", "Starters – Veg", [
    ("French Fries", 160), ("Honey Chilli Potatoes", 240), ("Peri-Peri Fries", 180),
    ("Corn Chaat", 180), ("Masala Soya Chaap", 320), ("Peanut Chaat", 180),
    ("Masala Papad", 60), ("Veg Seekh Kabab", 240), ("Plain Maggie", 60),
    ("Veg Maggie", 100), ("Crispy Corn", 320), ("Dahi K Kabab", 280),
])
_add("SN", "Starters – Non-Veg", [
    ("Egg Maggie", 140), ("Chilli Fish", 380), ("Fried Fish", 380), ("Fish Pakora", 420),
    ("Fried Chicken", 460), ("Chicken Seekh Kabab", 320), ("Chicken Popcorn", 280),
    ("Chilli Chicken", 480),
])
_add("TS", "Tandoor Se", [
    ("Tandoori Paneer Tikka", 380), ("Masala Soya Chaap", 320),
    ("Afghani Malai Chaap", 360), ("Mushroom Tikka", 360), ("Afghani Veg Momo", 320),
    ("Afghani Chicken Momo", 360), ("Afghani Chicken Kabab", 380), ("Boti Tikka Chaap", 380),
    ("Tandoori Chicken", 580), ("Tandoori Chicken Tikka", 520), ("Chicken Lolypop", 480),
    ("Fish Tikka", 520),
])
_add("SP", "Soups", [
    ("Veg Manchow Soup", 120), ("Sweet Corn Soup", 140), ("Creamy Tomato Soup", 140),
    ("Vegetable Noodle Soup", 180), ("Hot N Sour Soup", 160), ("Veg Shorba", 200),
    ("Chicken Manchow Soup", 220), ("Chicken Shorba", 260), ("Chicken N Corn Soup", 160),
])
_add("MV", "Main Course – Veg", [
    ("Aloo Matar", 320), ("Aloo Gobhi", 320), ("Aloo Jeera", 280), ("Arbi Ki Sabzi", 280),
    ("Bhindi Masala", 260), ("Dal Fry", 320), ("Dal Tadka", 340), ("Dal Makhani", 380),
    ("Mix Veg", 260), ("Kadhi Pakora", 380), ("Kofta Curry", 360), ("Kadhai Paneer", 440),
    ("Matar Paneer", 420), ("Paneer Butter Masala", 460), ("Paneer Do Pyaaza", 480),
    ("Shahi Paneer", 460), ("Rajma Masala", 380), ("Pindi Chole", 380),
    ("Kadhai Chaap Masala", 420), ("Tawa Chaap", 460), ("Matar Mushroom", 460),
    ("Chainsoo", 320), ("Aloo K Gutke", 320), ("Aloo Ki Thechwani", 340),
])
_add("MN", "Main Course – Non-Veg", [
    ("Chicken Curry", 580), ("Butter Chicken", 560), ("Kadhai Chicken", 620),
    ("Chicken Lababdaar", 640), ("Mutton Roganjosh", 760), ("Mutton Masala", 740),
    ("Mutton Curry", 720), ("Fish Curry", 650),
])
_add("BR", "Breads & Rice", [
    ("Butter Naan", 65), ("Garlic Naan", 70), ("Mandwa (Millets) Roti", 30), ("Stuff Naan", 80),
    ("Tandoori Butter Roti", 40), ("Tandoori Plain Roti", 30), ("Tawa Roti", 30),
    ("Jeera Rice", 220), ("Steam Rice", 190), ("Veg Fried Rice", 320), ("Veg Pulao", 260),
    ("Dahi", 80), ("Mix Veg Raita", 160), ("Pahadi Raita", 160), ("Green Salad", 100),
])
_add("BP", "Burger, Pizza & Pasta", [
    ("Red Sauce Pasta", 260), ("White Sauce Pasta", 280), ("Veg Crispy Burger", 160),
    ("Chicken Burger", 180), ("Veggie Delight Pizza", 380), ("Cheese Corn Pizza", 360),
    ("Chicken Pizza", 420),
])
_add("RL", "Rolls", [
    ("Cheese Corn Roll", 280), ("Paneer Roll", 250), ("Veggie Spring Roll", 240),
    ("Chaap Roll", 160), ("Mushroom Roll", 160), ("Veg Shawrma", 220),
    ("Double Egg Roll", 180), ("Chicken Roll", 280), ("Chicken Shawrma", 320),
])
_add("MK", "Mocktails", [
    ("Pineapple Crush", 200), ("Pinacolada", 200), ("Virgin Black Current", 200),
    ("Green Apple", 200), ("Spiced Jamun", 200), ("Mojito Mint", 200),
    ("Passion Fruit", 200), ("Blue Lagoon", 200), ("Mint Lemonade", 200),
    ("Iced Lemon Tea", 180), ("Virgin Mojito", 200),
])
_add("SH", "Shakes & Beverages", [
    ("Hazelnut Shake", 220), ("Chocolate Shake", 240), ("Chocolate Oreo Shake", 240),
    ("Caramel Milk Shake", 240), ("Vanilla Shake", 220), ("Mix Fruit Juice", 160),
    ("Apple Juice", 160), ("Orange Juice", 160), ("Guava Juice", 160), ("Litchi Juice", 160),
    ("Sweet Lassi", 120), ("Salted Lassi", 120), ("Cold Coffee", 180),
    ("Cold Drink", None), ("Water Bottle", None),
])
_add("DS", "Desserts", [
    ("Gulab Jamun", 60), ("Moong Dal Halwa", 200), ("Suji Halwa", 180),
    ("Gajar Ka Halwa", 250),
])

MENU_SEED: list[list[str]] = [
    [
        code,
        cat,
        name,
        "" if rate is None else str(rate),
        tax,
        "Yes",
    ]
    for code, cat, name, rate, tax in _MENU_RAW
]

REPORT_TABS = [
    "Pending Invoices",
    "Final Invoices",
    "Unadjusted Receipts",
    "Payments Register",
    "Cash-Bank Summary",
    "Sales Summary",
    "Commission Report",
    "Item Sales",
    "Guest Ledger",
]
