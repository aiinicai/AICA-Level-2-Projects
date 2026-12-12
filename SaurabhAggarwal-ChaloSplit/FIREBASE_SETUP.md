# Setting up shared trips (Firebase) – about 10 minutes, one time

Firebase is Google's free app database. On the free "Spark" plan you don't need a credit card,
and a group of friends will stay far below its limits.

## Steps

1. **Create the project**
   - Go to https://console.firebase.google.com and sign in with your Google account.
   - Click **Create a project** (or *Add project*) and name it e.g. `chalosplit` (this project is `tripsplit-41250`, created before the rename).
   - Turn **off** Google Analytics (not needed), then click **Create project**.

2. **Turn on anonymous sign-in** (so friends don't need passwords)
   - Left menu: **Build → Authentication → Get started**.
   - **Sign-in method** tab → **Anonymous** → switch **Enable** on → **Save**.

3. **Create the database**
   - Left menu: **Build → Firestore Database → Create database**.
   - If it asks for an edition, choose **Standard**.
   - Location: **asia-south1 (Mumbai)**. This can't be changed later.
   - Choose **Start in production mode** → **Create**.

4. **Paste the security rules**
   - In Firestore Database, open the **Rules** tab.
   - Delete what is there and paste the whole contents of the file `firestore.rules` (in this folder).
   - Click **Publish**.

5. **Register the web app and copy its settings**
   - Click the **gear icon ⚙ → Project settings**.
   - Under **Your apps**, click the **Web** icon `</>`.
   - Nickname: `ChaloSplit`. Leave "Firebase Hosting" unticked → **Register app**.
   - It shows a code block containing `const firebaseConfig = { apiKey: ..., authDomain: ..., projectId: ..., ... }`.
     **Copy that block and paste it to Claude** (or into `app/firebase-config.js` yourself).
     These values aren't secret. They only identify your project, and the rules from step 4 protect the data.

6. **Allow your website address** (after you've uploaded to Netlify)
   - **Authentication → Settings → Authorized domains → Add domain** and add your Netlify address,
     e.g. `our-tripsplit.netlify.app`.

That's it. Re-upload the `app` folder to Netlify, and new trips can be shared with friends.

## How friends join

- In a trip, tap **Invite** → **Send on WhatsApp**.
- **Android:** the friend taps the link in Chrome → ⋮ → **Install app**, then picks their name.
- **iPhone:** the friend opens the link in Safari → Share → **Add to Home Screen**. Then, inside the installed app:
  **Join a friend's trip** → paste the link. (iPhone keeps the home-screen app separate from Safari,
  so the link has to be pasted once inside the app.)

## Good to know

- Anyone who has a trip's invite link can see and edit that trip. Share it only in your group.
- Each expense records who added it and who last edited it.
- Only the person who created a trip can delete it for everyone. Others can only remove it from their own phone.
- Without internet the app still works: changes are saved on the phone and sync when it's back online.
  The very first time a phone opens a shared trip it needs internet.
- Trips you made before this update stay on your phone. Open one and tap **Share with friends** to move it online.
