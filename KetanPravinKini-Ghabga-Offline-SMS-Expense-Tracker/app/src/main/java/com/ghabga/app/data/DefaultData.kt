package com.ghabga.app.data

object DefaultData {

    private fun c(key: String, name: String, icon: String, color: Long, group: CategoryGroup = CategoryGroup.EXPENSE) =
        Triple(key, name, Triple(icon, color.toInt(), group))

    /** key, name, (iconKey, colour, group). Keys are referenced by the SMS categoriser. */
    private val defaults = listOf(
        c("food", "Food & Dining", "restaurant", 0xFFE8833A),
        c("groceries", "Groceries", "grocery", 0xFF5DA85A),
        c("shopping", "Shopping", "shopping_bag", 0xFFD9578B),
        c("rent", "Rent & Housing", "home", 0xFF7A6FD1),
        c("bills", "Bills & Utilities", "receipt", 0xFF3E8FD0),
        c("electricity", "Electricity", "bolt", 0xFFE5A50A),
        c("mobile_internet", "Mobile & Internet", "wifi", 0xFF2F80ED),
        c("dth", "TV & DTH", "satellite", 0xFF8E5BD0),
        c("gas_water", "Gas & Water", "propane", 0xFF2FA3A3),
        c("electronics", "Electronics & Appliances", "devices", 0xFF4A6FA5),
        c("transport", "Transport", "taxi", 0xFFE0B23A),
        c("fuel", "Fuel", "gas_station", 0xFFB5652B),
        c("travel", "Travel", "flight", 0xFF2FA3A3),
        c("entertainment", "Entertainment", "movie", 0xFFB35FD0),
        c("subscriptions", "Subscriptions", "subscriptions", 0xFFD04F4F),
        c("health", "Health & Medical", "medical", 0xFFE05F6F),
        c("fitness", "Fitness", "fitness", 0xFF4FB08A),
        c("education", "Education", "school", 0xFF5876C9),
        c("personal_care", "Personal Care", "spa", 0xFFC97BB0),
        c("family", "Kids & Family", "family", 0xFFE39B5F),
        c("pets", "Pets", "pets", 0xFF9C7A54),
        c("gifts", "Gifts & Donations", "gift", 0xFFDB6B9C),
        c("insurance", "Insurance", "shield", 0xFF4B7F9E),
        c("emi", "Loans & EMI", "bank", 0xFF8B6D5C),
        c("fees", "Fees & Charges", "request_quote", 0xFF8E8E8E),
        c("taxes", "Taxes", "gavel", 0xFF6B6B8E),
        c("home_maint", "Home & Maintenance", "handyman", 0xFF8FA34A),
        c("misc", "Miscellaneous", "category", 0xFF9AA39D),
        // Income
        c("salary", "Salary", "work", 0xFF1F7A4D, CategoryGroup.INCOME),
        c("interest", "Interest & Dividends", "trending_up", 0xFF2E9461, CategoryGroup.INCOME),
        c("refund", "Refunds & Cashback", "redeem", 0xFF46A86E, CategoryGroup.INCOME),
        c("other_income", "Other Income", "payments", 0xFF5BB07F, CategoryGroup.INCOME),
        // Neither spending nor income
        c("transfer", "Transfers (Contra)", "swap", 0xFF6F8F84, CategoryGroup.OTHER),
        c("investment", "Investments", "savings", 0xFF2D6A9F, CategoryGroup.OTHER),
        c("cash", "Cash Withdrawal", "atm", 0xFF7D8B84, CategoryGroup.OTHER),
    )

    fun categories(): List<Category> = defaults.mapIndexed { i, (key, name, rest) ->
        Category(key = key, name = name, iconKey = rest.first, colorArgb = rest.second, group = rest.third, isSystem = true, sortOrder = i)
    }

    /** Palette offered when a user creates a category. */
    val palette: List<Int> = listOf(
        0xFF1F5A43, 0xFF2E9461, 0xFF5DA85A, 0xFF8FA34A, 0xFFE0B23A, 0xFFE8833A, 0xFFB5652B, 0xFFD04F4F,
        0xFFE05F6F, 0xFFD9578B, 0xFFB35FD0, 0xFF7A6FD1, 0xFF5876C9, 0xFF3E8FD0, 0xFF2FA3A3, 0xFF4B7F9E,
        0xFF8B6D5C, 0xFF6B6B8E, 0xFF8E8E8E, 0xFF16211C,
    ).map { it.toInt() }
}
