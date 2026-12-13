// Clicking the toolbar icon opens the reminder page in a tab (or focuses it if already open).
chrome.action.onClicked.addListener(async () => {
  const url = chrome.runtime.getURL('app.html');
  try {
    const [existing] = await chrome.tabs.query({ url });
    if (existing) {
      await chrome.tabs.update(existing.id, { active: true });
      await chrome.windows.update(existing.windowId, { focused: true });
      return;
    }
  } catch (e) {
    // fall through and open a fresh tab
  }
  await chrome.tabs.create({ url });
});
