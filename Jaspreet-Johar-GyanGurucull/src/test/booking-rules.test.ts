import { describe, expect, it } from "vitest";
import { allSlots, bookingSchema, isSlotBooked, SESSION_FEE, upcomingBookingDates } from "@/lib/booking";
import { upiLink } from "@/lib/site-config";
import { DEFAULT_BOOKING_STATE, INDIAN_STATES_AND_UTS } from "@/lib/indian-states";

describe("Doubt session rules", () => {
  it("charges exactly Rs 500 for 30 minutes", () => {
    expect(SESSION_FEE[30]).toBe(500);
  });

  it("charges exactly Rs 1,000 for one hour", () => {
    expect(SESSION_FEE[60]).toBe(1000);
  });

  it("offers 30-minute starts from 10:00 AM through 7:30 PM", () => {
    const slots = allSlots(30);
    expect(slots).toHaveLength(20);
    expect(slots[0]).toBe("10:00");
    expect(slots.at(-1)).toBe("19:30");
  });

  it("requires two consecutive slots for one hour, making 7:00 PM the last start", () => {
    const slots = allSlots(60);
    expect(slots).toHaveLength(19);
    expect(slots.at(-1)).toBe("19:00");
  });

  it("only offers Tuesday, Wednesday and Thursday over the next four weeks", () => {
    const dates = upcomingBookingDates(new Date(2026, 11, 3, 12));
    expect(dates).toHaveLength(12);
    expect(dates.every((date) => [2, 3, 4].includes(date.getDay()))).toBe(true);
    expect(dates[0]?.toISOString().slice(0, 10)).toBe("2026-12-08");
    expect(dates.at(-1)?.toISOString().slice(0, 10)).toBe("2026-12-31");
  });

  it("blocks overlapping pending or approved bookings, including the second half of an hour", () => {
    const booked = [{ booking_date: "2026-12-08", start_time: "10:30:00", duration_minutes: 60 }];
    expect(isSlotBooked("11:00", 30, "2026-12-08", booked)).toBe(true);
    expect(isSlotBooked("10:00", 30, "2026-12-08", booked)).toBe(false);
    expect(isSlotBooked("11:30", 30, "2026-12-08", booked)).toBe(false);
  });

  it("rejects anything other than a 10-digit phone number", () => {
    const base = { name: "Test Student", email: "student@example.com", state: "Delhi", date: "2026-12-08", startTime: "10:00", duration: 30 as const, paymentRef: "123456789012" };
    expect(bookingSchema.safeParse({ ...base, phone: "9876543210" }).success).toBe(true);
    expect(bookingSchema.safeParse({ ...base, phone: "98765" }).success).toBe(false);
  });

  it("disables the same slot for the next user as soon as it is booked", () => {
    const booked = [{ booking_date: "2026-12-10", start_time: "10:00:00", duration_minutes: 30 }];
    expect(isSlotBooked("10:00", 30, "2026-12-10", [])).toBe(false);
    expect(isSlotBooked("10:00", 30, "2026-12-10", booked)).toBe(true);
    expect(isSlotBooked("10:00", 30, "2026-12-15", booked)).toBe(false);
  });

  it("disables a one-hour session if either half is already booked", () => {
    expect(isSlotBooked("10:00", 60, "2026-12-10", [{ booking_date: "2026-12-10", start_time: "10:00:00", duration_minutes: 30 }])).toBe(true);
    expect(isSlotBooked("10:00", 60, "2026-12-10", [{ booking_date: "2026-12-10", start_time: "10:30:00", duration_minutes: 30 }])).toBe(true);
  });
});

describe("Booking State selection", () => {
  const booking = { name: "Test Student", email: "student@example.com", phone: "9876543210", date: "2026-12-10", startTime: "10:00", duration: 30 as const, paymentRef: "123456789012" };

  it("defaults the form selection to Delhi", () => {
    expect(DEFAULT_BOOKING_STATE).toBe("Delhi");
  });

  it("requires a valid State or Union Territory", () => {
    expect(bookingSchema.safeParse(booking).success).toBe(false);
    expect(bookingSchema.safeParse({ ...booking, state: "" }).success).toBe(false);
    expect(bookingSchema.safeParse({ ...booking, state: "Atlantis" }).success).toBe(false);
    expect(bookingSchema.parse({ ...booking, state: "Delhi" }).state).toBe("Delhi");
  });

  it("accepts all 28 states and 8 Union Territories", () => {
    expect(INDIAN_STATES_AND_UTS).toHaveLength(36);
    expect(new Set(INDIAN_STATES_AND_UTS).size).toBe(36);
    for (const state of INDIAN_STATES_AND_UTS) expect(bookingSchema.parse({ ...booking, state }).state).toBe(state);
    expect(INDIAN_STATES_AND_UTS).toContain("Ladakh");
    expect(INDIAN_STATES_AND_UTS).toContain("Dadra and Nagar Haveli and Daman and Diu");
  });
});

describe("Twelve-digit UPI Reference requirement", () => {
  const booking = { name: "Test Student", email: "student@example.com", phone: "9876543210", state: "Delhi", date: "2026-12-10", startTime: "10:00", duration: 30 as const };

  it("accepts exactly 12 digits and stores the normalized reference", () => {
    expect(bookingSchema.parse({ ...booking, paymentRef: "123456789012" }).paymentRef).toBe("123456789012");
    expect(bookingSchema.parse({ ...booking, paymentRef: " 123456789012 " }).paymentRef).toBe("123456789012");
  });

  it("rejects a missing, empty, shorter, longer or non-numeric reference", () => {
    for (const paymentRef of [undefined, "", "   ", "12345678901", "1234567890123", "12345678901A"]) {
      expect(bookingSchema.safeParse({ ...booking, paymentRef }).success).toBe(false);
    }
  });
});

describe("UPI payment rules", () => {
  it("uses the exact Rs 499 course-unlock amount and note", () => {
    const link = upiLink(499, "MCQ Course Unlock");
    expect(link).toContain("am=499");
    expect(link).toContain("tn=MCQ+Course+Unlock");
    expect(link).toContain("pa=jaspreetjohar-1%40okhdfcbank");
  });
});
