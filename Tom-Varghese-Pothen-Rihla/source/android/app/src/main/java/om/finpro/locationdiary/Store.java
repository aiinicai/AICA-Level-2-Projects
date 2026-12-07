package om.finpro.locationdiary;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.DatabaseUtils;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import org.json.JSONArray;
import org.json.JSONObject;

/** Points waiting to be uploaded. Kept in the app's private storage, so nothing is lost offline. */
final class Store extends SQLiteOpenHelper {
    private static Store instance;

    static synchronized Store get(Context c) {
        if (instance == null) instance = new Store(c.getApplicationContext());
        return instance;
    }

    private Store(Context c) {
        super(c, "queue.db", null, 1);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE q (t INTEGER PRIMARY KEY, la REAL, lo REAL, ac REAL, sp REAL, s TEXT)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        // first version - nothing to upgrade
    }

    synchronized void add(long t, double lat, double lon, float acc, float speed, String sess) {
        ContentValues v = new ContentValues();
        v.put("t", t);
        v.put("la", lat);
        v.put("lo", lon);
        v.put("ac", acc);
        v.put("sp", speed);
        v.put("s", sess);
        getWritableDatabase().insertWithOnConflict("q", null, v, SQLiteDatabase.CONFLICT_IGNORE);
    }

    /** Oldest points first, as the JSON the database expects. Last element of result[1] = newest time. */
    synchronized Object[] take(int limit) {
        JSONArray arr = new JSONArray();
        long maxT = -1;
        Cursor c = getReadableDatabase().rawQuery(
                "SELECT t, la, lo, ac, sp, s FROM q ORDER BY t LIMIT " + limit, null);
        try {
            while (c.moveToNext()) {
                JSONObject o = new JSONObject();
                o.put("t", c.getLong(0));
                o.put("la", c.getDouble(1));
                o.put("lo", c.getDouble(2));
                if (c.getDouble(3) >= 0) o.put("ac", Math.round(c.getDouble(3) * 10) / 10.0);
                if (c.getDouble(4) >= 0) o.put("sp", Math.round(c.getDouble(4) * 10) / 10.0);
                o.put("s", c.getString(5));
                arr.put(o);
                maxT = c.getLong(0);
            }
        } catch (Exception e) {
            // a broken row is skipped
        } finally {
            c.close();
        }
        return new Object[]{arr, maxT};
    }

    synchronized void deleteUpTo(long maxT) {
        getWritableDatabase().delete("q", "t <= ?", new String[]{String.valueOf(maxT)});
    }

    synchronized long count() {
        return DatabaseUtils.queryNumEntries(getReadableDatabase(), "q");
    }
}
