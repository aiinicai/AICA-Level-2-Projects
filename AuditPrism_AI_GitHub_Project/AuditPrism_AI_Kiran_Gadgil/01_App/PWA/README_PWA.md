# AuditPrism AI – installable app (PWA)

These five files make AuditPrism installable like a normal app. They must be served from a website (https), for example GitHub Pages. Opened as a file from your computer, `index.html` works exactly like `AuditPrism_AI.html`, but cannot be installed.

## Switch on GitHub Pages (once)
1. Upload this `App` folder (index.html, manifest.json, sw.js, icon-192.png, icon-512.png) into your project folder in your fork.
2. In your fork: **Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: main, folder: / (root) → Save.**
3. After 1–2 minutes the site is live at `https://YOUR-USERNAME.github.io/<repository-name>/<your-project-folder>/App/`.

## Install
Open that address in Chrome or Edge and click the **Install** icon at the right of the address bar (or menu ⋮ → *Install AuditPrism AI*). It gets its own icon and window and works with Wi-Fi off.

## Privacy
Only the app is downloaded from GitHub. Files you analyse are chosen from your own computer and never uploaded. The repository is public: put only fictitious demo data in it, never client data.
