package com.ghabga.app.model

/** Money is always stored as Long paise (1 ₹ = 100 paise) to avoid floating point drift. */

enum class Direction { DEBIT, CREDIT }

/**
 * How a transaction is treated in analysis.
 * TRANSFER = contra entry (own account → own account, card bill payment, ATM cash, wallet top-up).
 * Transfers and investments are excluded from "spending" so the numbers stay honest.
 */
enum class TxnKind(val en: String) {
    EXPENSE("Expense"),
    INCOME("Income"),
    TRANSFER("Transfer / Contra"),
    INVESTMENT("Investment"),
    REFUND("Refund");

    /** Shown in the app language; [en] is what's stored and matched. */
    val label: String get() = com.ghabga.app.i18n.tr(en)
}

enum class Channel(val en: String) {
    UPI("UPI"),
    CARD("Card"),
    NETBANKING("Bank transfer"),
    ATM("ATM"),
    WALLET("Wallet"),
    MEAL_CARD("Meal card"),
    CASH("Cash"),
    CHEQUE("Cheque"),
    OTHER("Other");

    /** Shown in the app language; [en] is what's stored and matched. */
    val label: String get() = com.ghabga.app.i18n.tr(en)
}

enum class AccountType(val en: String) {
    BANK("Bank account"),
    /** A debit card is linked to a bank account; its spends move that account's balance. */
    DEBIT_CARD("Debit card"),
    CREDIT_CARD("Credit card"),
    WALLET("Wallet"),
    MEAL_CARD("Meal card"),
    CASH("Cash"),
    INVESTMENT("Investment");

    /** Shown in the app language; [en] is what's stored and matched. */
    val label: String get() = com.ghabga.app.i18n.tr(en)
}

enum class BillType(val en: String) {
    CREDIT_CARD("Credit card"),
    ELECTRICITY("Electricity"),
    DTH("DTH"),
    GAS("Piped gas"),
    MOBILE("Mobile"),
    BROADBAND("Wi-Fi / Broadband"),
    WATER("Water"),
    INSURANCE("Insurance"),
    LOAN_EMI("Loan EMI"),
    OTHER("Other");

    /** Shown in the app language; [en] is what's stored and matched. */
    val label: String get() = com.ghabga.app.i18n.tr(en)
}

enum class EventType(val en: String) {
    TRAIN("Train"),
    FLIGHT("Flight"),
    BUS("Bus"),
    CAB("Cab"),
    MOVIE("Movie"),
    EVENT("Event"),
    HOTEL("Stay");

    /** Shown in the app language; [en] is what's stored and matched. */
    val label: String get() = com.ghabga.app.i18n.tr(en)
}

/** NOTIFICATION = from a banking / wallet app's notification the user allowed; becomes SMS when the matching SMS arrives. */
enum class TxnSource { SMS, MANUAL, LEARNED, NOTIFICATION }

/** Appliances & gadgets tracked in the Warranty locker. [variants] describe the physical type. */
enum class ApplianceType(val en: String, val variants: List<String>) {
    WASHING_MACHINE("Washing machine", listOf("Front load", "Top load", "Semi-automatic")),
    TV("Television", listOf("32 inch", "43 inch", "50 inch", "55 inch", "65 inch", "75 inch")),
    REFRIGERATOR("Refrigerator", listOf("Single door", "Double door", "Side-by-side", "French door")),
    AC("Air conditioner", listOf("Split", "Window", "Portable")),
    MICROWAVE("Microwave / OTG", listOf("Solo", "Grill", "Convection", "OTG")),
    LAPTOP("Laptop", listOf("13 inch", "14 inch", "15.6 inch", "16 inch")),
    PHONE("Mobile phone", listOf("Android", "iPhone")),
    WATER_PURIFIER("Water purifier", listOf("RO", "UV", "RO + UV")),
    GEYSER("Geyser / water heater", listOf("Storage", "Instant")),
    FAN("Fan", listOf("Ceiling", "Table", "Pedestal", "Tower")),
    MIXER("Mixer / grinder", listOf("Mixer grinder", "Juicer", "Food processor")),
    DISHWASHER("Dishwasher", listOf("Freestanding", "Built-in", "Countertop")),
    CHIMNEY("Kitchen chimney", listOf("Wall mounted", "Island")),
    VACUUM("Vacuum cleaner", listOf("Robot", "Canister", "Handheld")),
    OTHER("Other", emptyList());

    val label: String get() = com.ghabga.app.i18n.tr(en)
}
