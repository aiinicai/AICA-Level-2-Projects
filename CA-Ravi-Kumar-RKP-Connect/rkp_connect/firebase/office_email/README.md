# Email to the office for every new request

Google Apps Script, owned by admin@example.com. Every 5 minutes it reads
new requests in Firestore (`client_queries`) and emails
office.rkpoddar@gmail.com one mail per request (name, mobile, service,
subject, message, attachment name, links to call / WhatsApp / Firebase).
No app update, password or key is needed.

## Setup (one time, about 5 minutes)

1. Open https://script.google.com signed in as **admin@example.com** > New project.
   Name it "RKP Connect - Office Email".
2. Project Settings (gear) > tick "Show appsscript.json manifest file in editor".
3. Editor: replace the contents of `appsscript.json` with the file in this folder,
   and of `Code.gs` with `Code.gs` from this folder. Save.
4. Choose the function `setup` at the top and press Run. Allow the permissions
   (Google shows "unverified app" because it is your own script: Advanced > Go to project).
5. Optional: run `sendTestEmail` to check that a mail reaches the office.

From then on, each new request sends an email within about 5 minutes.
To stop it: Triggers (clock icon) > delete the trigger.
