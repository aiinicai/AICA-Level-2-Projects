# Connecting SocialPoster to your accounts (Phase 2)

Do this with the **dummy** accounts first. Order: Facebook + Instagram (about 1 hour),
then X (about 30 minutes), then LinkedIn. Start LinkedIn's application on day one,
because LinkedIn has to approve it and that can take days or weeks.

Menu names on these developer sites change often. If a button isn't exactly where
described, look for the closest match.

---

## 1. Facebook + Instagram (free)

### A. Prepare the accounts
1. Create a Facebook **Page** for the demo, from your own Facebook profile.
2. Create an Instagram account for the demo. In the Instagram app go to
   **Settings → Account type and tools → Switch to professional account**
   and choose **Business**.
3. Link Instagram to the Page. On Facebook, open the Page → **Settings → Linked accounts → Instagram → Connect**.
   (Or in Instagram: **Settings → Accounts Center** and add the Facebook account.)

### B. Create the Meta developer app
1. Go to **developers.facebook.com** and log in with the same Facebook account. Register as a developer if asked.
2. **My Apps → Create app**. Name it, for example, "SocialPoster Capstone".
3. When asked for use cases, pick the ones for **managing a Page** and **managing Instagram content**.
   If asked for an app type, choose **Business**.
4. Open **App settings → Basic** and note the **App ID** and **App secret**.

The app stays in **development mode**. That's fine: in development mode it can post for
accounts where you are an admin, which is exactly the demo setup.

### C. Get a token and connect
1. Open **developers.facebook.com/tools/explorer** (Graph API Explorer).
2. On the right, choose your app under **Meta App**.
3. Under **Permissions**, add:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
   `instagram_basic`, `instagram_content_publish`, `business_management`
4. Click **Generate Access Token**. In the pop-up, allow access and make sure you tick
   the demo **Page** and the demo **Instagram** account.
5. Copy the token.
6. In SocialPoster open **Account settings → Facebook + Instagram**, paste the App ID, App secret
   and the token, then click **Connect Facebook + Instagram**.
7. Click **Test Facebook** and **Test Instagram**. Both should show green.

The tool swaps the short token for a Page token that doesn't expire, so you only do this once
per account.

---

## 2. X (pay per use)

1. Log in to X with the **dummy** X account, then go to **console.x.com** (the X Developer Console),
   accept the developer agreement and complete the short profile.
2. Add credits (**Billing** or **Credits**). X charges per use; posting with a photo costs a few cents.
3. Click **New App** and give it a name and short description. Save any keys it shows.
4. In the app's settings, set up **User authentication**:
   - App permissions: **Read and write**
   - Type of app: **Web App, Automated App or Bot**
   - Callback URL: `http://127.0.0.1:5000/x/callback` (exactly this)
   - Website URL: any web address, for example your Facebook demo Page link
5. Copy the **OAuth 2.0 Client ID** and **Client Secret** (under Keys and tokens).
6. In SocialPoster: **Account settings → X**, paste both and click **Connect X account**.
   X opens; log in as the dummy account and click **Authorize app**. You come back to Settings
   with a green "Connected to X" message.

New X apps can't use the older "API Key + Access Token" keys any more, so the tool uses this login
instead. The connection renews itself; if it ever stops, click Reconnect X account.

---

## 3. LinkedIn company page (free, needs approval)

1. From your own LinkedIn profile, create a **company page** for the demo
   (**For Business → Create a Company Page**).
2. Go to **developer.linkedin.com → My apps → Create app**. Link it to the demo company page
   and upload a logo.
3. In the app's **Settings** tab, click **Verify** and approve the request as the page admin.
4. In the **Products** tab, request **Community Management API** and fill in the form.
   LinkedIn reviews this. It may ask for company details, a website and a screen recording of the tool.
5. Once approved, open the **Auth** tab → **OAuth 2.0 tools → Create token**, and tick
   `w_organization_social` (and `r_organization_admin` if offered). Copy the token.
   It lasts 60 days, then you create a new one the same way.
6. Your **organization ID** is the number in your page's admin address:
   `linkedin.com/company/12345678/admin` → `12345678`.
7. Paste both into **Account settings → LinkedIn**, click **Save**, then **Test LinkedIn**.

If LinkedIn hasn't approved the app before your demo, post to LinkedIn by hand from the
prepared `linkedin` folder and explain that the API approval is pending. Examiners generally accept this.

---

## Switching to the company accounts later
1. Get a company admin to add you to the company Facebook Page, Instagram, X and LinkedIn page
   (or do the steps above while logged in as the company accounts).
2. Repeat **1C** (Facebook + Instagram) and pick the company Page.
3. For X, click **Reconnect X account** and log in as the company X account. The developer app
   itself should ideally be owned by the company X account too.
4. For LinkedIn, the app can stay the same. Add the company page and use its organization ID.
5. Test each one, then post once to check before the first real campaign.
