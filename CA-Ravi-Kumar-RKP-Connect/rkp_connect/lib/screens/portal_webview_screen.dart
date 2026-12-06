import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../app/config.dart';
import '../app/theme.dart';
import '../widgets/common.dart';
import '../app/lang.dart';

/// Spec 7 #17 + 13: Client Portal in an in-app WebView.
/// - Only [AppConfig.portalAllowedHosts] load inside the app.
/// - Other links, and file downloads, open in the system browser.
/// - Back follows web history first.
/// - No JavaScript bridge is exposed.
class PortalWebViewScreen extends StatefulWidget {
  const PortalWebViewScreen({super.key, this.title = 'Client Portal', this.url = AppConfig.clientPortalUrl});
  final String title;
  final String url;

  @override
  State<PortalWebViewScreen> createState() => _PortalWebViewScreenState();
}

class _PortalWebViewScreenState extends State<PortalWebViewScreen> {
  late final WebViewController _controller;
  int _progress = 0;
  bool _error = false;

  static const _downloadExt = ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.csv', '.zip', '.jpg', '.jpeg', '.png'];

  @override
  void initState() {
    super.initState();
    _controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(AppColors.surfaceBg)
      ..setNavigationDelegate(
        NavigationDelegate(
          onNavigationRequest: _onNavigation,
          onProgress: (p) => setState(() => _progress = p),
          onPageStarted: (_) => setState(() => _error = false),
          onWebResourceError: (e) {
            if (e.isForMainFrame ?? true) setState(() => _error = true);
          },
        ),
      )
      ..loadRequest(Uri.parse(widget.url));
  }

  Future<NavigationDecision> _onNavigation(NavigationRequest req) async {
    final uri = Uri.tryParse(req.url);
    if (uri == null) return NavigationDecision.prevent;
    final allowedHost = (uri.scheme == 'https') && AppConfig.portalAllowedHosts.contains(uri.host);
    final path = uri.path.toLowerCase();
    final isDownload = _downloadExt.any(path.endsWith);
    if (allowedHost && !isDownload) return NavigationDecision.navigate;
    // External link, mailto/tel, or a file download: hand to the system.
    await launchUrl(uri, mode: LaunchMode.externalApplication);
    return NavigationDecision.prevent;
  }

  Future<void> _back() async {
    if (await _controller.canGoBack()) {
      await _controller.goBack();
    } else if (mounted) {
      Navigator.of(context).pop();
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _back();
      },
      child: Scaffold(
        appBar: AppBar(
          title: Text(tr(widget.title)),
          leading: IconButton(icon: const Icon(Icons.arrow_back_ios_new, size: 20), tooltip: tr('Back'), onPressed: _back),
          actions: [IconButton(tooltip: tr('Reload'), icon: const Icon(Icons.refresh), onPressed: () => _controller.reload())],
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(2),
            child: _progress < 100
                ? LinearProgressIndicator(value: _progress / 100, minHeight: 2, backgroundColor: AppColors.cardStroke)
                : const Divider(),
          ),
        ),
        body: SafeArea(
          top: false,
          child: _error
              ? Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const EmptyState(
                        icon: Icons.wifi_off,
                        title: 'Could not open the Client Portal',
                        message: 'Check your internet connection and try again.',
                      ),
                      SizedBox(
                        width: 180,
                        child: FilledButton(
                          onPressed: () {
                            setState(() => _error = false);
                            _controller.loadRequest(Uri.parse(widget.url));
                          },
                          child: Text(tr('Try again')),
                        ),
                      ),
                    ],
                  ),
                )
              : WebViewWidget(controller: _controller),
        ),
      ),
    );
  }
}
