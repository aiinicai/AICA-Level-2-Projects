package om.finpro.locationdiary;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

/** Small settings store kept privately inside the app on the phone. */
final class Prefs {
    private Prefs() {}

    private static SharedPreferences sp(Context c) {
        return c.getApplicationContext().getSharedPreferences("locationdiary", Context.MODE_PRIVATE);
    }

    static String deviceId(Context c) { return sp(c).getString("deviceId", ""); }
    static String secret(Context c) { return sp(c).getString("secret", ""); }
    static String url(Context c) { return sp(c).getString("url", ""); }
    static String key(Context c) { return sp(c).getString("key", ""); }
    static boolean registered(Context c) { return !deviceId(c).isEmpty() && !secret(c).isEmpty() && !rejected(c); }
    static boolean rejected(Context c) { return sp(c).getBoolean("rejected", false); }
    static long lastUpload(Context c) { return sp(c).getLong("lastUpload", 0); }
    static long lastConfigFetch(Context c) { return sp(c).getLong("lastConfigFetch", 0); }
    static boolean askedBattery(Context c) { return sp(c).getBoolean("askedBattery", false); }

    static void saveDevice(Context c, String id, String secret, String url, String key) {
        sp(c).edit().putString("deviceId", id).putString("secret", secret).putString("url", url)
                .putString("key", key).putBoolean("rejected", false).apply();
    }

    static void setRejected(Context c) { sp(c).edit().putBoolean("rejected", true).apply(); }
    static void setLastUpload(Context c, long t) { sp(c).edit().putLong("lastUpload", t).apply(); }
    static void setLastConfigFetch(Context c, long t) { sp(c).edit().putLong("lastConfigFetch", t).apply(); }
    static void setAskedBattery(Context c) { sp(c).edit().putBoolean("askedBattery", true).apply(); }

    /** Stores the configuration if it is at least as new as the one already stored. */
    static boolean saveConfig(Context c, String json, boolean force) {
        try {
            JSONObject in = new JSONObject(json);
            String newer = in.optString("updated_at", "");
            String old = new JSONObject(sp(c).getString("config", "{}")).optString("updated_at", "");
            if (!force && !old.isEmpty() && newer.compareTo(old) < 0) return false;
            String before = sp(c).getString("config", "");
            sp(c).edit().putString("config", in.toString()).apply();
            return !in.toString().equals(before);
        } catch (Exception e) {
            return false;
        }
    }

    static Schedule schedule(Context c) {
        try {
            JSONObject o = new JSONObject(sp(c).getString("config", "{}"));
            JSONArray a = o.optJSONArray("custom_days");
            int[] days;
            if (a == null) {
                days = new int[]{0, 1, 2, 3, 4};
            } else {
                days = new int[a.length()];
                for (int i = 0; i < a.length(); i++) days[i] = a.optInt(i, -1);
            }
            return new Schedule(o.optString("mode", "business"), days,
                    Schedule.parseTime(o.optString("custom_start", "08:00"), 480),
                    Schedule.parseTime(o.optString("custom_end", "17:00"), 1020),
                    o.optBoolean("custom_all_day", false));
        } catch (Exception e) {
            return new Schedule("business", null, 480, 1020, false);
        }
    }
}
