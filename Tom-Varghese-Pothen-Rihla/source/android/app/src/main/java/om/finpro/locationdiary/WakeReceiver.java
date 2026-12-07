package om.finpro.locationdiary;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Wakes the tracker at schedule changes, every 15 minutes, after a restart and after an app update. */
public class WakeReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        TrackerService.start(context);
    }
}
