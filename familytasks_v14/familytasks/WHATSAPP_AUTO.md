# Automatic WhatsApp at 5:00 AM to Dad and Mom

WhatsApp does not allow a normal personal account to be controlled by a program. The official way is the
**WhatsApp Business Cloud API** from Meta. It is free to set up; Meta charges a small fee per message (check
Meta's current price list for India). This app already contains the sending part: you only fill in the details.

What is sent: one message to each parent (the people with role Father and Mother, each needs a phone number
saved in the Family tab) with today's tasks of the whole family, every day at the time you set (default 05:00).
If the PC was off at 05:00 it is still sent up to 3 hours late. A failed send is retried every 5 minutes (6 times).

## One-time setup (about 30-60 minutes, most of it waiting for Meta)
1. Go to developers.facebook.com > My Apps > Create App > type **Business** > add the **WhatsApp** product.
2. WhatsApp > API Setup: note the **Phone number ID** (digits). Use Meta's test number to try it, or add your own
   number (a number that is not already used in the normal WhatsApp app).
3. Create a permanent token: business.facebook.com > Settings > Users > **System users** > add one (Admin) >
   Add assets (your app) > Generate token with permission **whatsapp_business_messaging**. Copy it.
4. WhatsApp Manager > Message templates > Create template: category **Utility**, name `daily_tasks`, language English,
   body (exactly one variable):
   `Good morning! Today's family tasks: {{1}}`
   Wait until the status is **Approved**.
5. In this app: Family tab > **Automatic WhatsApp**: paste Phone number ID and token, template name `daily_tasks`,
   language `en`, time 05:00, switch **On**, Save.
6. Tap **Send today's plan now (test)**. Both parents should get the message. Errors from WhatsApp are shown in plain words.

## Good to know
- With Meta's test number you can only send to phone numbers you add and verify in the API Setup page.
- The token is stored on your computer and is never shown again in the app. Replace it by typing a new one, remove it with `-`.
- Template variables cannot contain line breaks, so the plan is sent as one line: `Mon 26 Nov - Dad: ... | Mom: ... | Rahul: ...`.
  Messages are cut at about 900 characters.
- While this is switched on, the old 5 AM "tap to send lists" prompt is not created. Switch it off and that prompt returns.
- I could not test the real connection to Meta from my side (no internet access to it). The message format follows Meta's
  documentation and is covered by tests with a fake WhatsApp. Please run the test button once and tell me what it says.
