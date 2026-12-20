# MailMate AI – Samsung Galaxy Z Fold 5 Tasker Setup Guide (Phase 7)

## 1. Laptop Private Network & Firewall (One-Time Setup)
1. Your laptop Wi-Fi IPv4 address: **`192.168.0.153`** (check `Settings → Reminder FastAPI Service` if DHCP changes it later).
2. Open **PowerShell as Administrator** inside `MailMate_AI` and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup_private_firewall.ps1
   ```
   This sets your Wi-Fi network to **Private** and creates a narrowly scoped Windows Firewall rule allowing TCP port **8000** **only** on the **Private** profile from **LocalSubnet** (never exposed to the internet).
3. Restart the Reminder Service (`launch_mailmate.bat` or **Settings → ▶ Start Service**) so it listens on `0.0.0.0:8000`, then click **Test LAN API** in **Settings** to confirm `http://192.168.0.153:8000/health` returns Online.

---

## 2. Samsung Galaxy Z Fold 5 Android Settings
Before configuring Tasker:
1. **Tasker Permissions:** Open **Android Settings → Apps → Tasker → Permissions** and allow **Notifications** (and Alarms/Reminders if listed).
2. **Battery Optimization (Critical on Samsung One UI):**
   - Go to **Android Settings → Apps → Tasker → Battery** → select **Unrestricted**.
   - Also go to **Settings → Device care → Battery → Background usage limits → Never auto sleeping apps** and add **Tasker**.
3. **Wi-Fi Connectivity:** Ensure your Z Fold 5 is connected to the same Wi-Fi network (`#satyam9 2`).
4. **Notification Sound:** In **Android Settings → Apps → Tasker → Notifications → Notification categories**, ensure Tasker notifications have **Sound** and **Pop-up** enabled.

---

## 3. Tasker Task: `Poll MailMate Reminders`

Create a new Task named **`Poll MailMate Reminders`** with the following actions:

1. **Action 1 – Net → HTTP Request**
   - **Method:** `GET`
   - **URL:** `http://192.168.0.153:8000/api/reminders/due`
   - **Headers:** `Authorization: Bearer <YOUR_TOKEN_FROM_SETTINGS>`
   - **Timeout (Seconds):** `10`
   - **Continue Task After Error:** ✅ **Checked** *(prevents Tasker from crashing when laptop is off or Wi-Fi drops)*

2. **Action 2 – Task → Stop** *(Error/Empty Guard)*
   - **If:** `%http_response_code neq 200` OR `%http_data !~ *reminders*`

3. **Action 3 – Variables → Variable Set** *(Parse JSON count via JavaScriptlet)*
   Actually, use **Code → JavaScriptlet** (cleanest & built into Tasker — handles JSON parsing + persistent duplicate prevention in one step!):
   - **Code:**
     ```javascript
     var resp = JSON.parse(http_data);
     var seenRaw = global("MM_SEEN_IDS") || "";
     var seen = seenRaw ? seenRaw.split(",") : [];
     var fresh = [];
     if (resp && resp.reminders && resp.reminders.length > 0) {
         for (var i = 0; i < resp.reminders.length; i++) {
             var r = resp.reminders[i];
             var rid = String(r.id);
             if (seen.indexOf(rid) === -1) {
                 fresh.push(r);
                 seen.push(rid);
             }
         }
         if (seen.length > 200) {
             seen = seen.slice(seen.length - 200);
         }
         setGlobal("MM_SEEN_IDS", seen.join(","));
     }
     var mm_count = fresh.length;
     var mm_title = mm_count > 0 ? fresh[0].title : "";
     var mm_msg = mm_count > 0 ? (fresh[0].message || fresh[0].remind_at) : "";
     var mm_id = mm_count > 0 ? String(fresh[0].id) : "";
     if (mm_count > 1) {
         mm_title = mm_count + " MailMate Reminders Due";
         mm_msg = fresh.map(function(x) { return "• " + x.title; }).join("\n");
     }
     ```

4. **Action 4 – Task → Stop**
   - **If:** `%mm_count < 1`

5. **Action 5 – Alert → Notify**
   - **Title:** `📬 %mm_title`
   - **Text:** `%mm_msg`
   - **Priority:** `4` (High)
   - **Number:** `%mm_id` *(persistent unique reminder ID prevents Android notification overwrite/duplication)*
   - **LED / Sound:** Choose your preferred notification sound or use Action 6 below.

6. **Action 6 – Media → Play Ringtone** *(Optional explicit sound guarantee)*
   - **Type:** `Notification`
   - **Sound:** Select your preferred chime/alert sound
   - **Stream:** `Notification`

---

## 4. Tasker Profile: `MailMate Auto-Poll`
Create a Profile with **two contexts** (long-press the first context → **Add**):
1. **State → Net → Wi-Fi Connected** (SSID: `#satyam9 2` — so it only polls when on your trusted Wi-Fi and resumes automatically when Wi-Fi reconnects!)
2. **Time** → From `00:00` to `23:59`, **Repeat:** `Every 2 Minutes`
3. Link this Profile to the task **`Poll MailMate Reminders`**.

---

## 5. Known Limitations
- **Laptop Shutdown / Sleep:** When the laptop is turned off or asleep, the FastAPI service stops and Tasker receives a timeout/connection error (`Continue Task After Error` handles this silently and resumes automatically when the laptop wakes).
- **Wi-Fi Disconnection:** Outside your local Wi-Fi, the private IP `192.168.0.153` is unreachable by design (no public exposure); polling resumes automatically as soon as your phone reconnects to `#satyam9 2`.
- **Android Doze / One UI Sleep:** Even with **Unrestricted** battery, Android may occasionally batch background alarms during deep Doze when the screen is off for long periods. Keeping Tasker in **Never auto sleeping apps** minimizes delays.
