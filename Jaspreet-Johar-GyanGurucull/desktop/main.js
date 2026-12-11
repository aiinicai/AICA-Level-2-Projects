const { app, BrowserWindow, shell, Menu } = require('electron');
const path = require('path');

// The app is a desktop window around the live Gyan Gurucull website.
// All logic (MCQs, bookings, UPI payment, emails) runs on the same
// Lovable backend and n8n workflows as the website and mobile apps.
const SITE_URL = process.env.GG_SITE_URL || 'https://testmcqs.gyangurucull.in';

function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 420,
    minHeight: 600,
    title: 'Gyan Gurucull',
    autoHideMenuBar: true,
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true }
  });
  Menu.setApplicationMenu(null);
  win.loadURL(SITE_URL);

  // Keep the app on our own site; open anything else in the default browser.
  const siteHost = new URL(SITE_URL).host;
  win.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', (event, url) => {
    if (new URL(url).host !== siteHost) {
      event.preventDefault();
      shell.openExternal(url);
    }
  });
  win.webContents.on('did-fail-load', (_e, code, _d, _u, isMainFrame) => {
    if (isMainFrame && code !== -3) {
      win.loadFile(path.join(__dirname, 'offline.html'));
    }
  });
}

app.whenReady().then(createWindow);
app.on('window-all-closed', () => app.quit());
