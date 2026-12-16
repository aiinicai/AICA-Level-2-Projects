package com.ghabga.app

import com.ghabga.app.model.EventType
import com.ghabga.app.sms.OrderParser
import com.ghabga.app.sms.TripDetails
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TripOrderParserTest {

    private fun map(type: EventType, body: String) = TripDetails.extract(type, body).toMap()

    // ------------------------------------------------ trip details

    @Test fun irctcTicket() {
        val d = map(EventType.TRAIN, "PNR:4521367890,TRN:12608,DOJ:24-12-26,SL,SBC-MAS,Dep:06:20,ARJUN KUMAR,S4 32 LB,Fare:445,SC Fee:17.7")
        assertEquals("4521367890", d["PNR"])
        assertEquals("12608", d["Train"])
        assertEquals("SL", d["Class"])
        assertEquals("SBC → MAS", d["Route"])
        assertTrue(d["Coach / berth"]!!.startsWith("S4 · 32"))
        assertEquals("₹445", d["Fare"])
    }

    @Test fun indigoFlight() {
        val d = map(EventType.FLIGHT, "Your IndiGo booking is confirmed. PNR: X7KQ2M, Flight 6E 2341 BLR-DEL on 28 Dec 2026 06:15, Seat 14C, Terminal 1. Web check-in now open.")
        assertEquals("X7KQ2M", d["PNR"])
        assertEquals("6E 2341", d["Flight"])
        assertEquals("BLR → DEL", d["Route"])
        assertEquals("14C", d["Seat"])
        assertEquals("1", d["Terminal"])
    }

    @Test fun busTicket() {
        val d = map(EventType.BUS, "redBus: Ticket No TN8X29KQ for VRL Travels Bengaluru to Hubli on 20-Dec. Seat No: L4, L5. Boarding point: Anand Rao Circle, Reporting time 21:15. Bus KA01AB1234. Call 9876543210")
        assertEquals("TN8X29KQ", d["Ticket no."])
        assertEquals("L4, L5", d["Seat"])
        assertEquals("Anand Rao Circle", d["Boarding point"])
        assertEquals("21:15", d["Reporting"])
        assertEquals("KA01AB1234", d["Vehicle"])
        assertEquals("9876543210", d["Contact"])
    }

    @Test fun movieTicket() {
        val d = map(EventType.MOVIE, "BookMyShow: Booking ID TJ8K2LQ9 for Pushpa 3 at PVR Orion Mall, Audi 4, Seats: H12, H13 on Sat 20 Dec 7:30 PM")
        assertEquals("TJ8K2LQ9", d["Booking ID"])
        assertEquals("H12, H13", d["Seats"])
        assertEquals("Audi 4", d["Screen"])
    }

    @Test fun detailsRoundTrip() {
        val list = listOf("PNR" to "4521367890", "Seat" to "14C")
        assertEquals(list, TripDetails.decode(TripDetails.encode(list)))
        assertEquals("PNR" to "4521367890", TripDetails.primary(list, null))
        assertNull(TripDetails.encode(emptyList()))
    }

    // ------------------------------------------------ order notifications

    @Test fun swiggyFoodOrder() {
        val p = OrderParser.parse("in.swiggy.android", "Your order is on the way!", "Your order from Meghana Foods is on the way. Chicken Biryani x1, Raita x1 · ₹452")
        assertNotNull(p)
        assertEquals("FOOD", p!!.kind)
        assertEquals("Meghana Foods", p.store)
        assertEquals("Arriving", p.status)
        assertEquals(452_00L, p.amountPaise)
    }

    @Test fun instamartIsGrocery() {
        val p = OrderParser.parse("in.swiggy.android", "Instamart order delivered", "Your Instamart order of Amul Milk 1L, Bread and 3 more items has been delivered")
        assertEquals("GROCERY", p!!.kind)
        assertEquals("Delivered", p.status)
        assertTrue(p.items!!.contains("Amul Milk"))
    }

    @Test fun amazonShipped() {
        val p = OrderParser.parse("in.amazon.mShop.android.shopping", "Shipped", "Your order for boAt Rockerz 450 Bluetooth Headphones has shipped")
        assertEquals("SHOPPING", p!!.kind)
        assertEquals("Shipped", p.status)
        assertEquals("boAt Rockerz 450 Bluetooth Headphones", p.items)
    }

    @Test fun meeshoDelivered() {
        val p = OrderParser.parse("com.meesho.supply", "Order delivered", "Delivered: Women Rayon Kurta Set. Rate your experience")
        assertEquals("Delivered", p!!.status)
        assertEquals("Women Rayon Kurta Set", p.items)
    }

    @Test fun offersOtpsAndOtherAppsIgnored() {
        assertNull(OrderParser.parse("in.swiggy.android", "Craving pizza?", "Flat 60% OFF on your next order. Use code TRYNEW. Order now!"))
        assertNull(OrderParser.parse("com.application.zomato", "Login", "Your OTP for Zomato is 482910"))
        assertNull(OrderParser.parse("com.whatsapp", "Mom", "Your order from Meghana Foods is on the way"))
        assertNull(OrderParser.parse("com.flipkart.android", "Big Billion Days", "Deals up to 80% off on phones. Hurry!"))
    }

    @Test fun dishesSplit() {
        assertEquals(listOf("Paneer Tikka", "Butter Naan"), OrderParser.dishes("Paneer Tikka x1, Butter Naan x2 and 1 more item"))
    }
}
