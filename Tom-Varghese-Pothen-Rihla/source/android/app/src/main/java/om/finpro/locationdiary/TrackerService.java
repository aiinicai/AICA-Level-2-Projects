package om.finpro.locationdiary;

import android.Manifest;
import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.location.Location;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationCallback;
import com.google.android.gms.location.LocationRequest;
import com.google.android.gms.location.LocationResult;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;

import org.json.JSONArray;

import java.time.Instant;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Runs in the background (foreground service with a small permanent notification).
 * Switches GPS on and off according to the schedule, stores every point locally
 * and uploads it to the database whenever internet is available.
 */
public class TrackerService extends Service {
    private static final String CHANNEL = "tracking";
    private static final int NOTIFICATION_ID = 1;
    private static final long CONFIG_EVERY_MS = 10 * 60 * 1000L;
    private static final long WAKE_EVERY_MS = 10 * 60 * 1000L;   // also one fresh reading each time
    private static final long FIX_EVERY_MS = 5 * 60 * 1000L;
    private static final float STILL_RADIUS_M = 75f;
    private static final float MOVE_AGAIN_M = 200f;
    private static final long STILL_BEFORE_SAVING_MS = 10 * 60 * 1000L;

    static volatile TrackerService running;
    static volatile boolean updating;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private FusedLocationProviderClient fused;
    private LocationCallback callback;
    private boolean highAccuracy = true;
    private double stillLat, stillLon;
    private long stillSince = -1;
    private String lastText = "";
    private long lastFix = 0;

    // ------------------------------------------------------------------ start helpers
    static boolean hasLocationPermission(Context c) {
        return c.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
                || c.checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
    }

    /** Starts the service, or asks the running one to re-check the schedule and settings. */
    static void start(Context c) {
        TrackerService s = running;
        if (s != null) {
            s.main.post(s::evaluate);
            return;
        }
        if (!Prefs.registered(c) || !hasLocationPermission(c)) return;
        try {
            c.startForegroundService(new Intent(c, TrackerService.class));
        } catch (Exception e) {
            // Android refused to start from the background; the next alarm or app opening retries.
        }
    }

    // ------------------------------------------------------------------ service life cycle
    @Override
    public void onCreate() {
        super.onCreate();
        running = this;
        fused = LocationServices.getFusedLocationProviderClient(this);
        callback = new LocationCallback() {
            @Override
            public void onLocationResult(LocationResult result) {
                onLocations(result.getLocations());
            }
        };
        NotificationManager nm = getSystemService(NotificationManager.class);
        NotificationChannel ch = new NotificationChannel(CHANNEL, "Location tracking", NotificationManager.IMPORTANCE_LOW);
        ch.setDescription("Shows when Rihla is recording");
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (!goForeground("Rihla is starting…")) {
            stopSelf();
            return START_NOT_STICKY;
        }
        evaluate();
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        stopUpdates();
        running = null;
        io.shutdown();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private Notification buildNotification(String text) {
        Intent open = new Intent(this, MainActivity.class);
        open.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(this, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle("Rihla")
                .setContentText(text)
                .setContentIntent(pi)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build();
    }

    private boolean goForeground(String text) {
        try {
            Notification n = buildNotification(text);
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIFICATION_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
            } else {
                startForeground(NOTIFICATION_ID, n);
            }
            lastText = text;
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private void showText(String text) {
        if (text.equals(lastText)) return;
        lastText = text;
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.notify(NOTIFICATION_ID, buildNotification(text));
    }

    // ------------------------------------------------------------------ schedule
    /** Decide whether GPS should be on right now. Always runs on the main thread. */
    void evaluate() {
        if (running != this) return;   // service already stopped
        if (!Prefs.registered(this)) {
            stopUpdates();
            showText(Prefs.rejected(this)
                    ? "This phone is no longer the tracking device. Open the app."
                    : "Not set up yet. Open the app and sign in.");
            stopForeground(STOP_FOREGROUND_DETACH);
            stopSelf();
            return;
        }
        ZonedDateTime now = ZonedDateTime.now();
        Schedule s = Prefs.schedule(this);
        boolean active = s.isActive(now);
        ZonedDateTime next = s.nextChange(now);
        if (active && hasLocationPermission(this)) {
            startUpdates();
            freshFix();
        } else {
            stopUpdates();
        }
        String when = next == null ? "" : next.format(DateTimeFormatter.ofPattern("EEE h:mm a", Locale.ENGLISH));
        if (!hasLocationPermission(this)) {
            showText("Location permission is off. Open the app to fix.");
        } else if (active) {
            showText(next == null ? "Recording your movements" : "Recording until " + when);
        } else {
            showText(next == null ? "Paused" : "Paused until " + when);
        }
        long wake = System.currentTimeMillis() + WAKE_EVERY_MS;
        if (next != null) wake = Math.min(wake, next.toInstant().toEpochMilli() + 1000);
        scheduleWake(wake);
        if (System.currentTimeMillis() - Prefs.lastConfigFetch(this) > CONFIG_EVERY_MS) io.execute(this::fetchConfig);
        io.execute(this::flush);
    }

    private void scheduleWake(long at) {
        AlarmManager am = getSystemService(AlarmManager.class);
        Intent i = new Intent(this, WakeReceiver.class);
        PendingIntent pi = PendingIntent.getBroadcast(this, 0, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        try {
            if (Build.VERSION.SDK_INT >= 31 && !am.canScheduleExactAlarms()) {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            } else {
                am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            }
        } catch (Exception e) {
            am.set(AlarmManager.RTC_WAKEUP, at, pi);
        }
    }

    // ------------------------------------------------------------------ GPS
    private void startUpdates() {
        if (updating) return;
        requestUpdates(true);
    }

    private void requestUpdates(boolean high) {
        try {
            if (updating) fused.removeLocationUpdates(callback);
            LocationRequest req = new LocationRequest.Builder(
                    high ? Priority.PRIORITY_HIGH_ACCURACY : Priority.PRIORITY_BALANCED_POWER_ACCURACY,
                    high ? 60_000L : 120_000L)
                    .setMinUpdateIntervalMillis(30_000L)
                    .setMaxUpdateDelayMillis(high ? 180_000L : 300_000L)   // batch delivery saves battery
                    .build();
            fused.requestLocationUpdates(req, callback, Looper.getMainLooper());
            updating = true;
            highAccuracy = high;
        } catch (SecurityException e) {
            updating = false;
        }
    }

    /**
     * One fresh reading, even if Android has put the still phone into deep sleep.
     * Runs at every wake-up (at least every 10 minutes) while tracking is on.
     */
    private void freshFix() {
        long now = System.currentTimeMillis();
        if (now - lastFix < FIX_EVERY_MS) return;
        lastFix = now;
        final PowerManager.WakeLock lock;
        PowerManager pm = getSystemService(PowerManager.class);
        lock = pm == null ? null : pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "rihla:fix");
        if (lock != null) lock.acquire(30_000L);
        try {
            fused.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, null)
                    .addOnSuccessListener(loc -> {
                        if (loc != null) onLocations(Collections.singletonList(loc));
                    })
                    .addOnCompleteListener(task -> {
                        if (lock != null && lock.isHeld()) lock.release();
                    });
        } catch (Exception e) {
            if (lock != null && lock.isHeld()) lock.release();
        }
    }

    private void stopUpdates() {
        if (!updating) return;
        try {
            fused.removeLocationUpdates(callback);
        } catch (Exception ignored) {
            // nothing to stop
        }
        updating = false;
        stillSince = -1;
    }

    private void onLocations(List<Location> list) {
        if (list == null || list.isEmpty()) return;
        final Schedule s = Prefs.schedule(this);
        final ZoneId zone = ZoneId.systemDefault();
        final Location[] copy = list.toArray(new Location[0]);
        io.execute(() -> {
            Store store = Store.get(this);
            for (Location l : copy) {
                ZonedDateTime t = Instant.ofEpochMilli(l.getTime()).atZone(zone);
                if (!s.isActive(t)) continue;
                long[] w = s.window(t);
                store.add(l.getTime(), l.getLatitude(), l.getLongitude(),
                        l.hasAccuracy() ? l.getAccuracy() : -1f,
                        l.hasSpeed() ? l.getSpeed() : -1f,
                        w[0] + "-" + w[1]);
            }
            flush();
        });
        adapt(copy[copy.length - 1]);
    }

    /** Adaptive sampling: lower power while standing still, full accuracy as soon as moving. */
    private void adapt(Location l) {
        float[] d = new float[1];
        if (stillSince < 0) {
            stillLat = l.getLatitude();
            stillLon = l.getLongitude();
            stillSince = l.getTime();
            return;
        }
        Location.distanceBetween(stillLat, stillLon, l.getLatitude(), l.getLongitude(), d);
        if (d[0] > (highAccuracy ? STILL_RADIUS_M : MOVE_AGAIN_M)) {
            stillLat = l.getLatitude();
            stillLon = l.getLongitude();
            stillSince = l.getTime();
            if (!highAccuracy) requestUpdates(true);
        } else if (highAccuracy && l.getTime() - stillSince > STILL_BEFORE_SAVING_MS) {
            requestUpdates(false);
        }
    }

    // ------------------------------------------------------------------ upload (background thread)
    private void flush() {
        Store store = Store.get(this);
        for (int round = 0; round < 50; round++) {
            Object[] batch = store.take(500);
            JSONArray arr = (JSONArray) batch[0];
            long maxT = (Long) batch[1];
            if (arr.length() == 0) return;
            try {
                String cfg = Api.submit(this, arr);
                store.deleteUpTo(maxT);
                Prefs.setLastUpload(this, System.currentTimeMillis());
                if (cfg != null) {
                    Prefs.setLastConfigFetch(this, System.currentTimeMillis());
                    if (Prefs.saveConfig(this, cfg, false)) main.post(this::evaluate);
                }
            } catch (Api.Rejected r) {
                Prefs.setRejected(this);
                main.post(this::evaluate);
                return;
            } catch (Exception e) {
                return;   // no internet: points stay safely on the phone and are sent later
            }
        }
    }

    private void fetchConfig() {
        try {
            String cfg = Api.config(this);
            Prefs.setLastConfigFetch(this, System.currentTimeMillis());
            if (Prefs.saveConfig(this, cfg, false)) main.post(this::evaluate);
        } catch (Api.Rejected r) {
            Prefs.setRejected(this);
            main.post(this::evaluate);
        } catch (Exception ignored) {
            // try again at the next wake-up
        }
    }
}
