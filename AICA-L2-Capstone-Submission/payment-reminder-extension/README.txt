PAYMENT REMINDER FOR WHATSAPP - Chrome extension
=================================================

INSTALL (one time, about 1 minute)
1. Unzip this folder somewhere permanent, e.g. Documents\payment-reminder-extension
   (Chrome needs the folder to stay there, so don't delete it later.)
2. In Chrome, open:  chrome://extensions
3. Turn ON "Developer mode" (top-right switch).
4. Click "Load unpacked" and select the unzipped folder (the one that has manifest.json in it).
5. Click the puzzle icon in Chrome's toolbar and pin "Payment Reminder for WhatsApp".

FIRST TIME SETUP
- Click the green rupee icon. The reminder page opens in a new tab.
- Under "Message & settings", enter your firm name and adjust the message if you like.
- "Open chats in":
    WhatsApp Desktop app: fastest. The first time, Chrome asks "Open WhatsApp?".
                          Tick "Always allow" and click Open.
    WhatsApp Web:         reuses one Chrome tab for all reminders.

EVERY TWO WEEKS
1. Click "Clear all 'sent' marks" in settings to start a fresh round.
2. Drop the outstanding PDF onto the page.
3. Fix anything shown in red (missing mobile numbers, shared numbers).
4. Click "Send next reminder". The chat opens with the message typed in.
   Press Send in WhatsApp yourself.
5. Wait for the 20-second gap, then repeat until you see "All reminders done".

THINGS IT REMEMBERS (stored only in this Chrome profile)
- Mobile numbers you type for clients that had none in the PDF.
- "Call as" names, e.g. "Sample ji" instead of the full legal name.
- Settings, message template, and which clients were already sent a reminder.

NOTES
- Clients sharing one mobile number are combined into one message, with the amount for each.
  If they're from different groups you get a red warning: double-check the number,
  and untick anyone who shouldn't be included.
- Nothing is sent automatically. The extension never clicks Send for you, which keeps
  your WhatsApp number safe.
- PDF reading uses Mozilla's pdf.js (lib/PDFJS-LICENSE.txt). Nothing is uploaded anywhere.
