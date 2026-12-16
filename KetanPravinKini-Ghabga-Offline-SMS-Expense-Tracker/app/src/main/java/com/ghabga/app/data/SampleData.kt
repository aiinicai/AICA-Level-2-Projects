package com.ghabga.app.data

import com.ghabga.app.util.Time
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.random.Random

/**
 * Demo mode: synthesises ~6 months of realistic Indian bank/biller SMS and feeds them through the
 * real parser, so the app can be explored on an emulator or before granting SMS access.
 */
object SampleData {

    private val dmy = DateTimeFormatter.ofPattern("dd-MM-yy", Locale.ENGLISH)
    private val dMy = DateTimeFormatter.ofPattern("dd-MMM-yy", Locale.ENGLISH)
    private val dMyyyy = DateTimeFormatter.ofPattern("dd-MMM-yyyy", Locale.ENGLISH)

    data class Sms(val sender: String, val body: String, val ts: Long)

    fun generate(today: LocalDate = LocalDate.now()): List<Sms> {
        val rnd = Random(42)
        val out = ArrayList<Sms>()
        var hdfcBal = 84_250_00L
        fun at(d: LocalDate, hour: Int, min: Int = rnd.nextInt(60)) = Time.startOf(d) + (hour * 60 + min) * 60_000L
        fun amt(p: Long) = String.format(Locale.US, "%,.2f", p / 100.0)
        fun ref() = (100000000000L + rnd.nextLong(899999999999L)).toString()

        val foodPlaces = listOf("SWIGGY", "ZOMATO", "STARBUCKS", "DOMINOS PIZZA", "THIRD WAVE COFFEE", "MTR FOODS")
        val shops = listOf("AMAZON", "FLIPKART", "MYNTRA", "DECATHLON", "IKEA")
        val groceries = listOf("BLINKIT", "ZEPTO", "BIGBASKET", "DMART")

        for (m in 5 downTo 0) {
            val monthStart = today.withDayOfMonth(1).minusMonths(m.toLong())
            val last = if (m == 0) today.dayOfMonth else monthStart.lengthOfMonth()
            // Days past today (current month) are skipped by the `> last` checks below.
            fun day(d: Int) = monthStart.withDayOfMonth(d.coerceIn(1, monthStart.lengthOfMonth()))

            // Salary on the 1st
            hdfcBal += 1_45_000_00
            out += Sms("JD-HDFCBK", "Update! INR ${amt(1_45_000_00)} deposited in HDFC Bank A/c XX4821 on ${day(1).format(dMy)} for NEFT Cr-CITI0000001-ACME TECHNOLOGIES PVT LTD-SALARY. Avl bal INR ${amt(hdfcBal)}.", at(day(1), 10))
            // Rent by UPI
            if (last >= 3) {
                hdfcBal -= 32_000_00
                out += Sms("VM-HDFCBK", "Sent Rs.${amt(32_000_00)} From HDFC Bank A/C *4821 To RAMESH KUMAR RENT On ${day(3).format(dmy)} Ref ${ref()} Not You? Call 18002586161", at(day(3), 9))
            }
            // SIP
            if (last >= 5) out += Sms("VK-HDFCBK", "Rs.10,000.00 debited from A/c XX4821 on ${day(5).format(dmy)} towards SIP - ZERODHA COIN MUTUAL FUND. Avl bal Rs.${amt(hdfcBal - 10_000_00)}", at(day(5), 7))
            // Self transfer to SBI
            if (last >= 6) {
                out += Sms("VM-HDFCBK", "Sent Rs.15,000.00 From HDFC Bank A/C *4821 To ARJUN SBI SELF On ${day(6).format(dmy)} Ref ${ref()}", at(day(6), 11, 2))
                out += Sms("JD-SBIINB", "Dear Customer, your A/c X5678 has been credited with INR 15,000.00 on ${day(6).format(dMy)} by IMPS. Avl Bal INR ${amt(42_300_00L + m * 1000_00)} -SBI", at(day(6), 11, 4))
            }
            // Meal card top-up and spends
            if (last >= 2) out += Sms("VM-PLUXEE", "Your Pluxee Meal Card has been credited with Rs. 2,200.00 on ${day(2).format(dmy)}. Balance: Rs. 2,450.00", at(day(2), 12))
            for (k in 0 until 6) {
                val d = day(4 + k * 4)
                if (d.dayOfMonth > last) break
                out += Sms("VM-PLUXEE", "Rs. ${amt((120 + rnd.nextInt(260)) * 100L)} spent at ${listOf("OFFICE CANTEEN", "CAFE COFFEE DAY", "SUBWAY")[k % 3]} using your Pluxee Meal Card on ${d.format(dmy)}. Balance: Rs. ${amt((2000 - k * 300) * 100L)}", at(d, 13))
            }
            // Food delivery & cafés via UPI
            for (k in 0 until 9) {
                val d = day(2 + k * 3 + rnd.nextInt(2))
                if (d.dayOfMonth > last) break
                val p = (180 + rnd.nextInt(900)) * 100L
                out += Sms("VM-HDFCBK", "Sent Rs.${amt(p)} From HDFC Bank A/C *4821 To ${foodPlaces[rnd.nextInt(foodPlaces.size)]} On ${d.format(dmy)} Ref ${ref()}", at(d, 20))
            }
            // Groceries
            for (k in 0 until 4) {
                val d = day(5 + k * 7)
                if (d.dayOfMonth > last) break
                out += Sms("AX-ICICIT", "INR ${amt((600 + rnd.nextInt(2400)) * 100L)} spent using ICICI Bank Card XX9004 on ${d.format(dMy)} on ${groceries[k % groceries.size]}. Avl Limit: INR ${amt(1_50_000_00L - k * 5000_00)}. If not you, call 1800 2662", at(d, 18))
            }
            // Shopping
            for (k in 0 until 2 + rnd.nextInt(3)) {
                val d = day(8 + k * 6)
                if (d.dayOfMonth > last) break
                out += Sms("AX-ICICIT", "INR ${amt((900 + rnd.nextInt(5200)) * 100L)} spent using ICICI Bank Card XX9004 on ${d.format(dMy)} on ${shops[rnd.nextInt(shops.size)]}. Avl Limit: INR ${amt(1_30_000_00L)}.", at(d, 21))
            }
            // Cabs
            for (k in 0 until 6) {
                val d = day(3 + k * 5)
                if (d.dayOfMonth > last) break
                out += Sms("VM-HDFCBK", "Sent Rs.${amt((140 + rnd.nextInt(420)) * 100L)} From HDFC Bank A/C *4821 To ${if (k % 2 == 0) "UBER INDIA" else "RAPIDO"} On ${d.format(dmy)} Ref ${ref()}", at(d, 9))
            }
            // Subscriptions
            if (last >= 12) out += Sms("AX-ICICIT", "INR 649.00 spent using ICICI Bank Card XX9004 on ${day(12).format(dMy)} on NETFLIX. Avl Limit: INR 1,28,000.00.", at(day(12), 6))
            if (last >= 15) out += Sms("AX-ICICIT", "INR 119.00 spent using ICICI Bank Card XX9004 on ${day(15).format(dMy)} on SPOTIFY. Avl Limit: INR 1,27,500.00.", at(day(15), 6))
            // Utilities: bill SMS then payment
            if (last >= 8) out += Sms("VM-BESCOM", "Dear Consumer, your BESCOM electricity bill of Rs ${amt((1100 + rnd.nextInt(900)) * 100L)} for A/c 9988776655 is generated. Due date ${day(8).plusDays(12).format(dMy)}. Pay via BESCOM Mithra.", at(day(8), 8))
            if (m > 0) out += Sms("VM-HDFCBK", "Sent Rs.${amt((1100 + rnd.nextInt(900)) * 100L)} From HDFC Bank A/C *4821 To BESCOM ELECTRICITY On ${day(18).format(dmy)} Ref ${ref()}", at(day(18), 19))
            if (m > 0) out += Sms("VM-HDFCBK", "Sent Rs.1,179.00 From HDFC Bank A/C *4821 To ACT FIBERNET On ${day(16).format(dmy)} Ref ${ref()}", at(day(16), 20))
            if (last >= 10) out += Sms("VM-ACTFBR", "Your ACT Fibernet bill of Rs 1,179.00 for Dec is generated. Please pay by ${day(10).plusDays(10).format(dMyyyy)} to avoid disconnection.", at(day(10), 10))
            // ATM
            if (last >= 14) out += Sms("VM-HDFCBK", "Rs.3000 withdrawn at ATM from HDFC Bank A/c XX4821 on ${day(14).format(dmy)}. Avl bal Rs.${amt(hdfcBal - 60_000_00)}", at(day(14), 17))
            hdfcBal -= 68_000_00 // everyday UPI spends, SIP, transfers
            // Card statement + payment
            if (last >= 20) out += Sms("AX-ICICIT", "ICICI Bank Credit Card XX9004 statement is generated. Total Amount Due: INR ${amt((18_000 + rnd.nextInt(12_000)) * 100L)}, Min Amount Due: INR 1,400.00. Payment Due Date: ${day(20).plusDays(18).format(dMyyyy)}.", at(day(20), 9))
            if (m > 0) out += Sms("AX-ICICIT", "Payment of INR ${amt(24_500_00)} has been received towards your ICICI Bank Credit Card XX9004 on ${monthStart.plusMonths(1).withDayOfMonth(2).format(dMy)}. Thank you.", at(monthStart.plusMonths(1).withDayOfMonth(2), 9))
            // Refund
            if (m % 2 == 0 && last >= 22) out += Sms("AX-ICICIT", "Refund of INR 799.00 from MYNTRA has been credited to your ICICI Bank Credit Card XX9004 on ${day(22).format(dMy)}.", at(day(22), 15))
            // Noise that must be ignored
            out += Sms("AD-HDFCBK", "OTP for txn of Rs 2,349.00 at AMAZON on card XX9004 is ${100000 + rnd.nextInt(899999)}. Valid for 5 mins. Do not share OTP with anyone.", at(day(9), 21))
            out += Sms("VM-HDFCBK", "Congratulations! You are eligible for a pre-approved personal loan of up to Rs 5,00,000. Apply now.", at(day(11), 12))
        }
        // Upcoming travel
        val trip = today.plusDays(9)
        out += Sms("VM-IRCTCI", "PNR:4521367890,TRN:12608,DOJ:${trip.format(dmy)},SL,SBC-MAS,Dep:06:20,ARJUN KUMAR,S4 32,Fare:455,SC:17.7+PG CHGS.", Time.startOf(today.minusDays(3)) + 3_600_000)
        out += Sms("VM-BMSHOW", "Booking confirmed! Booking ID WKZP7Q2 for Dune Part Three on ${today.plusDays(2).format(dMyyyy)} 07:30 PM at PVR Forum Mall, Audi 3, Seats J11,J12.", Time.startOf(today.minusDays(1)) + 3_600_000)
        out += Sms("VM-INDIGO", "Your IndiGo booking is confirmed. PNR QX7T2M, flight 6E 2134 BLR-DEL departing ${today.plusDays(21).format(dMyyyy)} 08:45. Web check-in opens 48 hrs before.", Time.startOf(today.minusDays(2)) + 3_600_000)
        out += Sms("JM-JIOINF", "Your Jio plan expires on ${today.plusDays(4).format(dMyyyy)}. Recharge with Rs 299 to continue enjoying unlimited calls and data.", Time.startOf(today.minusDays(1)) + 7_200_000)
        out += Sms("VM-TATAPL", "Dear Tata Play subscriber, your DTH balance will expire on ${today.plusDays(6).format(dMyyyy)}. Recharge with Rs 350 now.", Time.startOf(today) + 3_600_000)
        out += Sms("VM-MGLGAS", "Your Mahanagar Gas piped gas bill of Rs 642.00 is generated. Due date ${today.plusDays(11).format(dMyyyy)}.", Time.startOf(today.minusDays(2)) + 3_600_000)
        return out.sortedBy { it.ts }
    }

    suspend fun load(repo: Repository): Int {
        repo.ensureSeeded()
        // Give the sample cards a known limit so balances render as amounts owed.
        val list = generate()
        var n = 0
        for (s in list) if (repo.ingestSms(s.sender, s.body, s.ts, live = false) == IngestOutcome.TRANSACTION) n++
        repo.accounts.all().filter { it.type == com.ghabga.app.model.AccountType.CREDIT_CARD && it.creditLimitPaise == null }.forEach {
            repo.accounts.update(it.copy(creditLimitPaise = 1_50_000_00, balancePaise = it.availableLimitPaise?.let { a -> -(1_50_000_00 - a) } ?: it.balancePaise))
        }
        repo.prefs.update { it.copy(overallBudgetPaise = it.overallBudgetPaise ?: 60_000_00) }
        // Flag the latest few spends as "new", as if they had just arrived, to demo the review prompt.
        repo.txns.all().filter { it.direction == com.ghabga.app.model.Direction.DEBIT && it.kind == com.ghabga.app.model.TxnKind.EXPENSE }
            .take(3).forEach { repo.txns.update(it.copy(needsReview = true)) }
        repo.categories.byKey("food")?.let { if (it.monthlyBudgetPaise == null) repo.categories.update(it.copy(monthlyBudgetPaise = 8_000_00)) }
        repo.categories.byKey("shopping")?.let { if (it.monthlyBudgetPaise == null) repo.categories.update(it.copy(monthlyBudgetPaise = 10_000_00)) }
        return n
    }
}
