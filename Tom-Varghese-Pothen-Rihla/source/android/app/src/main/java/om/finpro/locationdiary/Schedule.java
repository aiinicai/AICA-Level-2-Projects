package om.finpro.locationdiary;

import java.time.ZonedDateTime;
import java.time.temporal.ChronoUnit;

/**
 * Decides when tracking is active. Pure Java (no Android code) so it can be unit-tested.
 * Days: 0 = Sunday ... 6 = Saturday. Times are minutes after midnight, phone's local time zone.
 */
public final class Schedule {
    public static final int BUSINESS_START = 8 * 60;   // 8:00 AM
    public static final int BUSINESS_END = 17 * 60;    // 5:00 PM

    public final String mode;
    public final boolean[] days = new boolean[7];
    public final int startMin;
    public final int endMin;
    public final boolean allDay;

    public Schedule(String mode, int[] customDays, int startMin, int endMin, boolean allDay) {
        this.mode = mode == null ? "business" : mode;
        if (customDays != null) {
            for (int d : customDays) if (d >= 0 && d <= 6) days[d] = true;
        }
        this.startMin = startMin;
        this.endMin = endMin;
        this.allDay = allDay;
    }

    /** "HH:MM" -> minutes after midnight (default if unreadable). */
    public static int parseTime(String hhmm, int dflt) {
        try {
            String[] p = hhmm.trim().split(":");
            int h = Integer.parseInt(p[0]), m = Integer.parseInt(p[1]);
            if (h < 0 || h > 23 || m < 0 || m > 59) return dflt;
            return h * 60 + m;
        } catch (Exception e) {
            return dflt;
        }
    }

    static int dayIndex(ZonedDateTime t) {
        return t.getDayOfWeek().getValue() % 7;      // Monday=1 ... Sunday=7 -> Sunday=0
    }

    static boolean business(int dow, int min) {
        return dow <= 4 && min >= BUSINESS_START && min < BUSINESS_END;   // Sunday..Thursday
    }

    public boolean isActive(ZonedDateTime t) {
        int dow = dayIndex(t);
        int min = t.getHour() * 60 + t.getMinute();
        switch (mode) {
            case "all_day":
                return true;
            case "non_business":
                return !business(dow, min);
            case "custom":
                if (allDay || startMin == endMin) return days[dow];
                if (startMin < endMin) return days[dow] && min >= startMin && min < endMin;
                int prev = (dow + 6) % 7;                         // window crosses midnight
                return (days[dow] && min >= startMin) || (days[prev] && min < endMin);
            case "business":
            default:
                return business(dow, min);
        }
    }

    /** First minute after t at which tracking switches on or off (null if none within 8 days). */
    public ZonedDateTime nextChange(ZonedDateTime t) {
        boolean now = isActive(t);
        ZonedDateTime m = t.truncatedTo(ChronoUnit.MINUTES).plusMinutes(1);
        for (int i = 0; i < 8 * 1440; i++) {
            if (isActive(m) != now) return m;
            m = m.plusMinutes(1);
        }
        return null;
    }

    /** The tracking window that contains t, cut at midnight: {startMillis, endMillis}. */
    public long[] window(ZonedDateTime t) {
        ZonedDateTime dayStart = t.toLocalDate().atStartOfDay(t.getZone());
        ZonedDateTime dayEnd = dayStart.plusDays(1);
        ZonedDateTime s = t.truncatedTo(ChronoUnit.MINUTES);
        while (s.isAfter(dayStart) && isActive(s.minusMinutes(1))) s = s.minusMinutes(1);
        ZonedDateTime e = t.truncatedTo(ChronoUnit.MINUTES).plusMinutes(1);
        while (e.isBefore(dayEnd) && isActive(e)) e = e.plusMinutes(1);
        return new long[]{s.toInstant().toEpochMilli(), e.toInstant().toEpochMilli()};
    }
}
