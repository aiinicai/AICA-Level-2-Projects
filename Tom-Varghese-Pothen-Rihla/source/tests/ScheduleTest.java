import om.finpro.locationdiary.Schedule;
import java.time.*;

public class ScheduleTest {
    static int fails = 0;
    static void ok(boolean c, String m) { System.out.println((c ? "  PASS " : "  FAIL ") + m); if (!c) fails++; }
    static ZonedDateTime at(String s) { return LocalDateTime.parse(s).atZone(ZoneId.of("Asia/Muscat")); }

    public static void main(String[] a) {
        Schedule b = new Schedule("business", null, 0, 0, false);
        ok(b.isActive(at("2026-11-29T08:00")), "Business: Sunday 08:00 active");          // 29 Nov 2026 = Sunday
        ok(!b.isActive(at("2026-11-29T07:59")), "Business: Sunday 07:59 inactive");
        ok(!b.isActive(at("2026-11-29T17:00")), "Business: Sunday 17:00 inactive");
        ok(b.isActive(at("2026-12-03T16:59")), "Business: Thursday 16:59 active");
        ok(!b.isActive(at("2026-12-04T10:00")), "Business: Friday inactive");
        ok(!b.isActive(at("2026-12-05T10:00")), "Business: Saturday inactive");
        ok(b.nextChange(at("2026-12-03T17:30")).equals(at("2026-12-06T08:00")), "Business: after Thursday, next start Sunday 08:00");

        Schedule n = new Schedule("non_business", null, 0, 0, false);
        ok(n.isActive(at("2026-11-29T17:00")) && n.isActive(at("2026-11-30T07:59")), "Non-business: evening and early morning");
        ok(n.isActive(at("2026-12-04T12:00")) && n.isActive(at("2026-12-05T23:00")), "Non-business: Friday and Saturday all day");
        ok(!n.isActive(at("2026-11-30T12:00")), "Non-business: Monday noon inactive");

        ok(new Schedule("all_day", null, 0, 0, false).nextChange(at("2026-11-29T10:00")) == null, "All day: never switches off");

        Schedule c = new Schedule("custom", new int[]{1, 3}, 20 * 60, 6 * 60, false);  // Mon & Wed 20:00 -> 06:00
        ok(c.isActive(at("2026-11-30T21:00")), "Custom overnight: Monday 21:00 active");
        ok(c.isActive(at("2026-12-01T05:59")), "Custom overnight: continues Tuesday 05:59");
        ok(!c.isActive(at("2026-12-01T21:00")), "Custom overnight: Tuesday 21:00 inactive");
        ok(!c.isActive(at("2026-11-30T19:59")), "Custom overnight: Monday 19:59 inactive");
        Schedule d = new Schedule("custom", new int[]{5}, 0, 0, true);
        ok(d.isActive(at("2026-12-04T00:00")) && d.isActive(at("2026-12-04T23:59")) && !d.isActive(at("2026-12-05T00:00")), "Custom ALL DAY on Friday only");
        Schedule e = new Schedule("custom", new int[]{}, 480, 1020, false);
        ok(!e.isActive(at("2026-11-30T10:00")), "Custom with no day selected: off");
        Schedule f = new Schedule("custom", new int[]{0}, 9 * 60 + 30, 13 * 60, false);
        ok(f.isActive(at("2026-11-29T09:30")) && !f.isActive(at("2026-11-29T13:00")), "Custom same-day 09:30-13:00");

        long[] w = b.window(at("2026-11-29T10:17:42"));
        ok(w[0] == at("2026-11-29T08:00").toInstant().toEpochMilli() && w[1] == at("2026-11-29T17:00").toInstant().toEpochMilli(), "window 08:00-17:00");
        long[] w2 = n.window(at("2026-11-29T22:00"));
        ok(w2[0] == at("2026-11-29T17:00").toInstant().toEpochMilli() && w2[1] == at("2026-11-30T00:00").toInstant().toEpochMilli(), "overnight window cut at midnight");
        long[] w3 = n.window(at("2026-11-30T03:00"));
        ok(w3[0] == at("2026-11-30T00:00").toInstant().toEpochMilli() && w3[1] == at("2026-11-30T08:00").toInstant().toEpochMilli(), "next day window 00:00-08:00");
        ok(Schedule.parseTime("08:30", 0) == 510 && Schedule.parseTime("bad", 7) == 7, "time parsing");
        long t0 = System.nanoTime(); for (int i = 0; i < 50; i++) n.nextChange(at("2026-12-04T00:00"));
        System.out.println("  nextChange avg ms: " + (System.nanoTime() - t0) / 50 / 1e6);
        System.out.println("FAILURES: " + fails);
        System.exit(fails);
    }
}
