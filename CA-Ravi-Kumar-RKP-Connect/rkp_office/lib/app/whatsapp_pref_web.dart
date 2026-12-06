import 'package:web/web.dart' as web;

const _key = 'rkp_whatsapp_mode';

String? read() {
  try {
    return web.window.localStorage.getItem(_key);
  } catch (_) {
    return null;
  }
}

void write(String v) {
  try {
    web.window.localStorage.setItem(_key, v);
  } catch (_) {}
}

/// Hands the whatsapp:// link to the browser, which offers to open the
/// WhatsApp Desktop app. The Desk page stays where it is.
void openAppLink(String url) {
  final a = web.HTMLAnchorElement()..href = url;
  a.click();
}
