package com.ghabga.app.ui.icons

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.ui.graphics.vector.ImageVector
import com.ghabga.app.model.AccountType
import com.ghabga.app.model.BillType
import com.ghabga.app.model.EventType

/**
 * Icon stock for categories. Keys are persisted in the database, so never rename an existing key —
 * only add new ones. Grouped for the picker shown when creating / editing a category.
 */
object IconLibrary {

    val groups: List<Pair<String, List<Pair<String, ImageVector>>>> = listOf(
        "Food & drink" to listOf(
            "restaurant" to Icons.Rounded.Restaurant, "fastfood" to Icons.Rounded.Fastfood, "cafe" to Icons.Rounded.LocalCafe,
            "pizza" to Icons.Rounded.LocalPizza, "bar" to Icons.Rounded.LocalBar, "bakery" to Icons.Rounded.BakeryDining,
            "lunch" to Icons.Rounded.LunchDining, "dinner" to Icons.Rounded.DinnerDining, "ramen" to Icons.Rounded.RamenDining,
            "icecream" to Icons.Rounded.Icecream, "cake" to Icons.Rounded.Cake, "tea" to Icons.Rounded.EmojiFoodBeverage,
            "liquor" to Icons.Rounded.Liquor, "kitchen" to Icons.Rounded.Kitchen, "grocery" to Icons.Rounded.LocalGroceryStore,
            "egg" to Icons.Rounded.Egg, "set_meal" to Icons.Rounded.SetMeal,
        ),
        "Shopping" to listOf(
            "shopping_bag" to Icons.Rounded.ShoppingBag, "cart" to Icons.Rounded.ShoppingCart, "store" to Icons.Rounded.Storefront,
            "mall" to Icons.Rounded.LocalMall, "clothes" to Icons.Rounded.Checkroom, "diamond" to Icons.Rounded.Diamond,
            "sell" to Icons.Rounded.Sell, "offer" to Icons.Rounded.LocalOffer, "devices" to Icons.Rounded.Devices,
            "computer" to Icons.Rounded.Computer, "phone" to Icons.Rounded.PhoneAndroid, "headphones" to Icons.Rounded.Headphones,
            "camera" to Icons.Rounded.PhotoCamera, "watch" to Icons.Rounded.Watch, "toys" to Icons.Rounded.Toys,
            "shipping" to Icons.Rounded.LocalShipping, "inventory" to Icons.Rounded.Inventory2,
        ),
        "Home & bills" to listOf(
            "home" to Icons.Rounded.Home, "apartment" to Icons.Rounded.Apartment, "house" to Icons.Rounded.House,
            "receipt" to Icons.Rounded.Receipt, "receipt_long" to Icons.Rounded.ReceiptLong, "bolt" to Icons.Rounded.Bolt,
            "water" to Icons.Rounded.WaterDrop, "propane" to Icons.Rounded.PropaneTank, "wifi" to Icons.Rounded.Wifi,
            "router" to Icons.Rounded.Router, "tv" to Icons.Rounded.Tv, "satellite" to Icons.Rounded.SatelliteAlt,
            "sim" to Icons.Rounded.SimCard, "smartphone" to Icons.Rounded.Smartphone, "chair" to Icons.Rounded.Chair,
            "weekend" to Icons.Rounded.Weekend, "handyman" to Icons.Rounded.Handyman, "plumbing" to Icons.Rounded.Plumbing,
            "cleaning" to Icons.Rounded.CleaningServices, "laundry" to Icons.Rounded.LocalLaundryService, "build" to Icons.Rounded.Build,
            "lightbulb" to Icons.Rounded.Lightbulb, "yard" to Icons.Rounded.Yard, "key" to Icons.Rounded.Key,
        ),
        "Transport & travel" to listOf(
            "taxi" to Icons.Rounded.LocalTaxi, "car" to Icons.Rounded.DirectionsCar, "bike" to Icons.Rounded.TwoWheeler,
            "bus" to Icons.Rounded.DirectionsBus, "train" to Icons.Rounded.Train, "subway" to Icons.Rounded.Subway,
            "flight" to Icons.Rounded.Flight, "gas_station" to Icons.Rounded.LocalGasStation, "ev" to Icons.Rounded.EvStation,
            "parking" to Icons.Rounded.LocalParking, "toll" to Icons.Rounded.Toll, "commute" to Icons.Rounded.Commute,
            "boat" to Icons.Rounded.DirectionsBoat, "hotel" to Icons.Rounded.Hotel, "luggage" to Icons.Rounded.Luggage,
            "beach" to Icons.Rounded.BeachAccess, "hiking" to Icons.Rounded.Hiking, "map" to Icons.Rounded.Map,
            "explore" to Icons.Rounded.Explore, "cycle" to Icons.Rounded.PedalBike,
        ),
        "Fun & lifestyle" to listOf(
            "movie" to Icons.Rounded.Movie, "theater" to Icons.Rounded.TheaterComedy, "music" to Icons.Rounded.MusicNote,
            "games" to Icons.Rounded.SportsEsports, "subscriptions" to Icons.Rounded.Subscriptions, "celebration" to Icons.Rounded.Celebration,
            "party" to Icons.Rounded.Nightlife, "book" to Icons.Rounded.MenuBook, "palette" to Icons.Rounded.Palette,
            "brush" to Icons.Rounded.Brush, "soccer" to Icons.Rounded.SportsSoccer, "cricket" to Icons.Rounded.SportsCricket,
            "tennis" to Icons.Rounded.SportsTennis, "pool" to Icons.Rounded.Pool, "fitness" to Icons.Rounded.FitnessCenter,
            "yoga" to Icons.Rounded.SelfImprovement, "spa" to Icons.Rounded.Spa, "salon" to Icons.Rounded.ContentCut,
            "park" to Icons.Rounded.Park, "flower" to Icons.Rounded.LocalFlorist, "stadium" to Icons.Rounded.Stadium,
            "casino" to Icons.Rounded.Casino, "photo" to Icons.Rounded.PhotoLibrary,
        ),
        "Health & family" to listOf(
            "medical" to Icons.Rounded.MedicalServices, "hospital" to Icons.Rounded.LocalHospital, "pharmacy" to Icons.Rounded.LocalPharmacy,
            "medication" to Icons.Rounded.Medication, "vaccine" to Icons.Rounded.Vaccines, "health" to Icons.Rounded.HealthAndSafety,
            "heart" to Icons.Rounded.Favorite, "psychology" to Icons.Rounded.Psychology, "dentist" to Icons.Rounded.Masks,
            "family" to Icons.Rounded.FamilyRestroom, "child" to Icons.Rounded.ChildCare, "stroller" to Icons.Rounded.ChildFriendly,
            "elderly" to Icons.Rounded.Elderly, "pets" to Icons.Rounded.Pets, "people" to Icons.Rounded.People,
            "person" to Icons.Rounded.Person, "groups" to Icons.Rounded.Groups,
        ),
        "Work & learning" to listOf(
            "school" to Icons.Rounded.School, "library" to Icons.Rounded.LocalLibrary, "science" to Icons.Rounded.Science,
            "work" to Icons.Rounded.Work, "business" to Icons.Rounded.BusinessCenter, "laptop" to Icons.Rounded.LaptopMac,
            "print" to Icons.Rounded.Print, "draw" to Icons.Rounded.Draw, "construction" to Icons.Rounded.Construction,
            "agriculture" to Icons.Rounded.Agriculture, "factory" to Icons.Rounded.Factory, "badge" to Icons.Rounded.Badge,
        ),
        "Money" to listOf(
            "payments" to Icons.Rounded.Payments, "wallet" to Icons.Rounded.AccountBalanceWallet, "bank" to Icons.Rounded.AccountBalance,
            "card" to Icons.Rounded.CreditCard, "rupee" to Icons.Rounded.CurrencyRupee, "savings" to Icons.Rounded.Savings,
            "trending_up" to Icons.Rounded.TrendingUp, "chart" to Icons.Rounded.ShowChart, "pie" to Icons.Rounded.PieChart,
            "swap" to Icons.Rounded.SwapHoriz, "exchange" to Icons.Rounded.CurrencyExchange, "atm" to Icons.Rounded.LocalAtm,
            "pos" to Icons.Rounded.PointOfSale, "request_quote" to Icons.Rounded.RequestQuote, "redeem" to Icons.Rounded.Redeem,
            "loyalty" to Icons.Rounded.Loyalty, "gift" to Icons.Rounded.CardGiftcard, "donate" to Icons.Rounded.VolunteerActivism,
            "gavel" to Icons.Rounded.Gavel, "shield" to Icons.Rounded.Shield, "security" to Icons.Rounded.Security,
            "policy" to Icons.Rounded.Policy, "money_off" to Icons.Rounded.MoneyOff, "calculate" to Icons.Rounded.Calculate,
            "qr" to Icons.Rounded.QrCode2,
        ),
        "Faith & other" to listOf(
            "temple" to Icons.Rounded.TempleHindu, "church" to Icons.Rounded.Church, "mosque" to Icons.Rounded.Mosque,
            "category" to Icons.Rounded.Category, "star" to Icons.Rounded.Star, "tag" to Icons.Rounded.Sell,
            "eco" to Icons.Rounded.Eco, "recycle" to Icons.Rounded.Recycling, "more" to Icons.Rounded.MoreHoriz,
            "flag" to Icons.Rounded.Flag, "event" to Icons.Rounded.Event, "public" to Icons.Rounded.Public,
        ),
    )

    private val byKey: Map<String, ImageVector> = groups.flatMap { it.second }.toMap()

    fun get(key: String?): ImageVector = key?.let { byKey[it] } ?: Icons.Rounded.Category

    val allKeys: List<String> get() = byKey.keys.toList()

    fun account(type: AccountType): ImageVector = when (type) {
        AccountType.BANK -> Icons.Rounded.AccountBalance
        AccountType.DEBIT_CARD -> Icons.Rounded.Payment
        AccountType.CREDIT_CARD -> Icons.Rounded.CreditCard
        AccountType.WALLET -> Icons.Rounded.AccountBalanceWallet
        AccountType.MEAL_CARD -> Icons.Rounded.LunchDining
        AccountType.CASH -> Icons.Rounded.Payments
        AccountType.INVESTMENT -> Icons.Rounded.TrendingUp
    }

    fun bill(type: BillType): ImageVector = when (type) {
        BillType.CREDIT_CARD -> Icons.Rounded.CreditCard
        BillType.ELECTRICITY -> Icons.Rounded.Bolt
        BillType.DTH -> Icons.Rounded.SatelliteAlt
        BillType.GAS -> Icons.Rounded.PropaneTank
        BillType.MOBILE -> Icons.Rounded.PhoneAndroid
        BillType.BROADBAND -> Icons.Rounded.Wifi
        BillType.WATER -> Icons.Rounded.WaterDrop
        BillType.INSURANCE -> Icons.Rounded.HealthAndSafety
        BillType.LOAN_EMI -> Icons.Rounded.AccountBalance
        BillType.OTHER -> Icons.Rounded.Receipt
    }

    fun event(type: EventType): ImageVector = when (type) {
        EventType.TRAIN -> Icons.Rounded.Train
        EventType.FLIGHT -> Icons.Rounded.Flight
        EventType.BUS -> Icons.Rounded.DirectionsBus
        EventType.CAB -> Icons.Rounded.LocalTaxi
        EventType.MOVIE -> Icons.Rounded.Movie
        EventType.EVENT -> Icons.Rounded.Celebration
        EventType.HOTEL -> Icons.Rounded.Hotel
    }
}
