package om.finpro.locationdiary;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.time.Instant;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

/**
 * Shows the same three tabs as the web application (Configuration, Report, Co-ordinator)
 * and looks after the Android permissions. Location itself is recorded by TrackerService.
 */
public class MainActivity extends Activity {
    private static final int REQ_LOCATION = 1;
    private static final int REQ_NOTIFY = 2;
    private static final int REQ_BACKGROUND = 3;

    private WebView web;
    private String home;
    private boolean forceBattery;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        home = getString(R.string.web_url);
        web = new WebView(this);
        setContentView(web);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setGeolocationEnabled(false);          // the screens never read the GPS
        ws.setCacheMode(WebSettings.LOAD_DEFAULT);
        web.addJavascriptInterface(new Bridge(), "AndroidBridge");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if (u.toString().startsWith(home)) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));    // e.g. map links open in Google Maps
                } catch (Exception ignored) {
                    // no app can open it
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) showOffline();
            }
        });
        web.loadUrl(home);
        askPermissions(false);
    }

    @Override
    protected void onResume() {
        super.onResume();
        TrackerService.start(this);
        if (web != null) web.evaluateJavascript("window.onAppResume && window.onAppResume()", null);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    private void showOffline() {
        String html = "<html><body style='font-family:sans-serif;color:#0F2B53;padding:30px;text-align:center'>"
                + "<h3>No internet connection</h3><p>The screens need internet. Tracking continues in the background "
                + "and points are kept safely on this phone until the connection returns.</p>"
                + "<button style='background:#0F2B53;color:#fff;border:0;padding:12px 24px;font-size:16px' "
                + "onclick='AndroidBridge.reload()'>Try again</button></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "utf-8", null);
    }

    // ------------------------------------------------------------------ permissions, one step at a time
    private boolean granted(String p) {
        return checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED;
    }

    private void explain(String title, String message, Runnable next) {
        new AlertDialog.Builder(this)
                .setTitle(title)
                .setMessage(message)
                .setCancelable(false)
                .setPositiveButton("Continue", (d, w) -> next.run())
                .show();
    }

    private void askPermissions(boolean fromFix) {
        forceBattery = fromFix;
        if (!granted(Manifest.permission.ACCESS_FINE_LOCATION)) {
            explain("Location permission",
                    "Rihla records the places you visit, your arrival times and travel times during "
                            + "your chosen tracking hours. The data stays private in your own database.\n\n"
                            + "On the next screen choose \"While using the app\" and keep \"Precise\" switched on.",
                    () -> requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                            Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_LOCATION));
            return;
        }
        stepNotifications();
    }

    private void stepNotifications() {
        if (Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS)) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
            return;
        }
        stepBackground();
    }

    private void stepBackground() {
        if (Build.VERSION.SDK_INT >= 29 && !granted(Manifest.permission.ACCESS_BACKGROUND_LOCATION)) {
            explain("Allow all the time",
                    "To keep recording while the screen is off or another app is open, Android needs the "
                            + "location setting \"Allow all the time\".\n\nOn the next screen please choose "
                            + "\"Allow all the time\", then press the Back arrow to return here.",
                    () -> requestPermissions(new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, REQ_BACKGROUND));
            return;
        }
        stepBattery();
    }

    private void stepBattery() {
        PowerManager pm = getSystemService(PowerManager.class);
        boolean optimised = pm != null && !pm.isIgnoringBatteryOptimizations(getPackageName());
        if (optimised && (forceBattery || !Prefs.askedBattery(this))) {
            Prefs.setAskedBattery(this);
            explain("Battery setting",
                    "Some phones stop background apps to save battery. On the next screen please choose "
                            + "\"Allow\" so Rihla is not stopped.",
                    () -> {
                        try {
                            Intent i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS);
                            i.setData(Uri.parse("package:" + getPackageName()));
                            startActivity(i);
                        } catch (Exception e) {
                            openAppSettings();
                        }
                    });
        }
        TrackerService.start(this);
    }

    private void openAppSettings() {
        try {
            Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            i.setData(Uri.parse("package:" + getPackageName()));
            startActivity(i);
        } catch (Exception ignored) {
            // settings screen not available
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == REQ_LOCATION) {
            if (granted(Manifest.permission.ACCESS_FINE_LOCATION) || granted(Manifest.permission.ACCESS_COARSE_LOCATION)) {
                stepNotifications();
            } else {
                explain("Location is needed",
                        "Without location permission nothing can be recorded. Open Settings > Permissions > "
                                + "Location and choose \"Allow all the time\".", this::openAppSettings);
            }
        } else if (requestCode == REQ_NOTIFY) {
            stepBackground();
        } else if (requestCode == REQ_BACKGROUND) {
            stepBattery();
        }
    }

    // ------------------------------------------------------------------ bridge used by app.js
    public final class Bridge {
        @JavascriptInterface
        public String getDeviceInfo() {
            try {
                JSONObject o = new JSONObject();
                o.put("registered", Prefs.registered(MainActivity.this));
                o.put("rejected", Prefs.rejected(MainActivity.this));
                o.put("deviceId", Prefs.deviceId(MainActivity.this));
                o.put("model", (Build.MANUFACTURER + " " + Build.MODEL).trim());
                o.put("trackingNow", TrackerService.updating);
                ZonedDateTime next = Prefs.schedule(MainActivity.this).nextChange(ZonedDateTime.now());
                o.put("nextChange", next == null ? "" : next.format(DateTimeFormatter.ofPattern("EEE h:mm a", Locale.ENGLISH)));
                o.put("queued", Store.get(MainActivity.this).count());
                long up = Prefs.lastUpload(MainActivity.this);
                o.put("lastUpload", up == 0 ? JSONObject.NULL : Instant.ofEpochMilli(up).toString());
                o.put("permLocation", TrackerService.hasLocationPermission(MainActivity.this));
                o.put("permBackground", Build.VERSION.SDK_INT < 29 || granted(Manifest.permission.ACCESS_BACKGROUND_LOCATION));
                o.put("permNotifications", Build.VERSION.SDK_INT < 33 || granted(Manifest.permission.POST_NOTIFICATIONS));
                PowerManager pm = getSystemService(PowerManager.class);
                o.put("batteryOptimised", pm != null && !pm.isIgnoringBatteryOptimizations(getPackageName()));
                return o.toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public void saveDevice(String deviceId, String secret, String url, String key) {
            Prefs.saveDevice(MainActivity.this, deviceId, secret, url, key);
            runOnUiThread(() -> TrackerService.start(MainActivity.this));
        }

        @JavascriptInterface
        public void configChanged(String json) {
            Prefs.saveConfig(MainActivity.this, json, true);
            runOnUiThread(() -> TrackerService.start(MainActivity.this));
        }

        @JavascriptInterface
        public void fixPermissions() {
            runOnUiThread(() -> {
                if (granted(Manifest.permission.ACCESS_FINE_LOCATION)
                        && (Build.VERSION.SDK_INT < 29 || granted(Manifest.permission.ACCESS_BACKGROUND_LOCATION))
                        && (Build.VERSION.SDK_INT < 33 || granted(Manifest.permission.POST_NOTIFICATIONS))) {
                    askPermissions(true);
                } else if (!granted(Manifest.permission.ACCESS_FINE_LOCATION)) {
                    askPermissions(true);
                } else {
                    openAppSettings();
                }
            });
        }

        @JavascriptInterface
        public void reload() {
            runOnUiThread(() -> web.loadUrl(home));
        }
    }
}
