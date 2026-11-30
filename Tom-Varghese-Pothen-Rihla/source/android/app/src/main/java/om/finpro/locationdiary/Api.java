package om.finpro.locationdiary;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.time.ZoneId;

/** Talks to the Supabase database over HTTPS using this phone's device key. */
final class Api {
    private Api() {}

    /** Thrown when the database says this phone is no longer the registered device. */
    static final class Rejected extends Exception {
        Rejected() { super("DEVICE_NOT_AUTHORISED"); }
    }

    private static String call(Context c, String function, JSONObject body) throws IOException, Rejected {
        String base = Prefs.url(c);
        String key = Prefs.key(c);
        if (base.isEmpty() || key.isEmpty()) throw new IOException("not configured");
        HttpURLConnection con = (HttpURLConnection) new URL(base + "/rest/v1/rpc/" + function).openConnection();
        try {
            con.setConnectTimeout(20000);
            con.setReadTimeout(45000);
            con.setRequestMethod("POST");
            con.setDoOutput(true);
            con.setRequestProperty("Content-Type", "application/json");
            con.setRequestProperty("apikey", key);
            if (key.startsWith("eyJ")) con.setRequestProperty("Authorization", "Bearer " + key);
            byte[] out = body.toString().getBytes(StandardCharsets.UTF_8);
            OutputStream os = con.getOutputStream();
            os.write(out);
            os.close();
            int code = con.getResponseCode();
            InputStream in = code < 400 ? con.getInputStream() : con.getErrorStream();
            String text = read(in);
            if (code >= 400) {
                if (text.contains("DEVICE_NOT_AUTHORISED")) throw new Rejected();
                throw new IOException("HTTP " + code + " " + text);
            }
            return text;
        } finally {
            con.disconnect();
        }
    }

    private static String read(InputStream in) throws IOException {
        if (in == null) return "";
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
        in.close();
        return new String(b.toByteArray(), StandardCharsets.UTF_8);
    }

    /** Sends points; returns the current configuration JSON from the server. */
    static String submit(Context c, JSONArray points) throws Exception {
        JSONObject body = new JSONObject();
        body.put("p_device", Prefs.deviceId(c));
        body.put("p_secret", Prefs.secret(c));
        body.put("p_points", points);
        body.put("p_tz", ZoneId.systemDefault().getId());
        JSONObject res = new JSONObject(call(c, "device_submit_points", body));
        JSONObject cfg = res.optJSONObject("config");
        return cfg == null ? null : cfg.toString();
    }

    static String config(Context c) throws Exception {
        JSONObject body = new JSONObject();
        body.put("p_device", Prefs.deviceId(c));
        body.put("p_secret", Prefs.secret(c));
        return call(c, "device_get_config", body);
    }
}
