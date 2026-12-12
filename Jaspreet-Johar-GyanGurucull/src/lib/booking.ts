import { addDays, format } from "date-fns";
import { z } from "zod";
import { INDIAN_STATES_AND_UTS } from "./indian-states";

export const SLOT_MINUTES = 30;
export const SESSION_FEE = { 30: 500, 60: 1000 } as const;

export const bookingSchema = z.object({
  name: z.string().trim().min(2, "Enter your full name").max(100),
  email: z.string().trim().email("Enter a valid email").max(200),
  phone: z.string().trim().regex(/^\d{10}$/, "Enter a 10-digit phone number"),
  state: z.enum(INDIAN_STATES_AND_UTS, { error: "Choose a valid State or Union Territory" }),
  date: z.string().min(1, "Choose a date"),
  startTime: z.string().min(1, "Choose a time"),
  duration: z.union([z.literal(30), z.literal(60)]),
  paymentRef: z.string().trim().regex(/^\d{12}$/, "Enter exactly 12 digits for the UPI Reference"),
});

export type BookingInput = z.infer<typeof bookingSchema>;
export type BookedSlot = { booking_date: string; start_time: string; duration_minutes: number };

export function upcomingBookingDates(from = new Date()) {
  const dates: Date[] = [];
  for (let offset = 1; dates.length < 12 && offset <= 29; offset += 1) {
    const date = addDays(from, offset);
    if ([2, 3, 4].includes(date.getDay())) dates.push(date);
  }
  return dates;
}

export function timeToMinutes(value: string) {
  const [hours = 0, minutes = 0] = value.split(":").map(Number);
  return hours * 60 + minutes;
}

export function minutesToTime(minutes: number) {
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

export function allSlots(duration: 30 | 60) {
  const last = duration === 60 ? 19 * 60 : 19 * 60 + 30;
  const slots: string[] = [];
  for (let time = 10 * 60; time <= last; time += SLOT_MINUTES) slots.push(minutesToTime(time));
  return slots;
}

export function isSlotBooked(startTime: string, duration: number, date: string, booked: BookedSlot[]) {
  const start = timeToMinutes(startTime);
  const end = start + duration;
  return booked.some((slot) => {
    if (slot.booking_date !== date) return false;
    const bookedStart = timeToMinutes(slot.start_time);
    return bookedStart < end && bookedStart + slot.duration_minutes > start;
  });
}

export function formatSlot(startTime: string, duration: number) {
  const formatTime = (value: string) => {
    const [hour = "0", minute = "00"] = value.split(":");
    const date = new Date(2000, 0, 1, Number(hour), Number(minute));
    return format(date, "h:mm a");
  };
  return `${formatTime(startTime)} – ${formatTime(minutesToTime(timeToMinutes(startTime) + duration))}`;
}
