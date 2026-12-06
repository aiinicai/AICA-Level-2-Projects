import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../app/lang.dart';
import '../app/theme.dart';
import '../backend/push.dart';
import '../backend/session.dart';
import '../data/account_models.dart';
import '../widgets/common.dart';
import 'account/my_work_screen.dart';
import 'account/home_verified_screen.dart';
import 'account/profile_screen.dart';
import 'account/request_detail_screen.dart';
import 'account/request_form_screen.dart';
import 'account/requests_screens.dart';
import 'account/otp_screen.dart';
import 'home_public_screen.dart';
import 'resources_screen.dart';
import 'services_screen.dart';
import 'sign_in_tab.dart';
import 'tools/doc_scanner_screen.dart';

/// Bottom tab slots (spec 6.2). The labels depend on the user state:
/// public:   Home, Services,    Tools, Sign In
/// verified: Home, My Requests, Tools, Profile
enum PublicTab { home, services, resources, signIn }

/// Lets any page inside the shell switch tabs.
class ShellScope extends InheritedWidget {
  const ShellScope({super.key, required this.goTo, required super.child});
  final void Function(PublicTab tab) goTo;

  static ShellScope? maybeOf(BuildContext context) => context.dependOnInheritedWidgetOfExactType<ShellScope>();

  @override
  bool updateShouldNotify(ShellScope oldWidget) => false;
}

/// One dashboard shell for every user state (spec 4 / 6.3).
class AppShell extends StatefulWidget {
  const AppShell({super.key, this.initialTab = PublicTab.home});
  final PublicTab initialTab;

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  late int _index = widget.initialTab.index;
  bool _wasSignedIn = Session.instance.signedIn;

  @override
  void initState() {
    super.initState();
    Session.instance.addListener(_onSession);
    _watchLinks();
    Push.openNotifications = () {
      final ctx = _scaffoldKey.currentContext;
      if (ctx == null) return;
      if (Session.instance.signedIn) {
        NotificationsScreen.open(ctx);
      } else {
        ensureSignedIn(ctx, reason: 'Verify your mobile number to see your notifications.');
      }
    };
    Push.openRequest = (id) {
      final ctx = _scaffoldKey.currentContext;
      if (ctx == null) return;
      if (Session.instance.signedIn) {
        Navigator.of(ctx).push(MaterialPageRoute(builder: (_) => RequestDetailScreen(requestId: id)));
      } else {
        ensureSignedIn(ctx, reason: 'Verify your mobile number to see your notifications.');
      }
    };
  }

  @override
  void dispose() {
    _links?.cancel();
    Session.instance.removeListener(_onSession);
    super.dispose();
  }

  final _scaffoldKey = GlobalKey<ScaffoldState>();

  void _onSession() {
    final now = Session.instance.signedIn;
    if (now != _wasSignedIn) _watchLinks();
    if (now != _wasSignedIn) {
      // Signed in from the Sign In tab: land on Home. Signed out: Home too.
      setState(() {
        _wasSignedIn = now;
        _index = 0;
      });
    }
  }

  /// Linked client (Ravi, 30 Nov): the bar shows My Work in place of My
  /// Requests and My Documents in place of Profile. Links to those two
  /// (Home quick actions, avatar) then open them as pages.
  bool _linked = false;
  StreamSubscription<ClientLinks>? _links;

  void _watchLinks() {
    _links?.cancel();
    _links = null;
    final b = Session.instance.backend;
    if (!Session.instance.signedIn || b == null) {
      if (_linked) setState(() => _linked = false);
      return;
    }
    _links = b.myLinks().listen((l) {
      if (mounted && l.isLinked != _linked) setState(() => _linked = l.isLinked);
    }, onError: (_) {});
  }

  void _goTo(PublicTab tab) {
    if (_linked && Session.instance.signedIn && (tab == PublicTab.services || tab == PublicTab.signIn)) {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => tab == PublicTab.services
              ? InnerScaffold(
                  title: 'My Requests',
                  body: MyRequestsTab(onNewRequest: _newRequest),
                )
              : const InnerScaffold(title: 'Profile', body: ProfileTab()),
        ),
      );
      return;
    }
    setState(() => _index = tab.index);
  }

  Future<void> _newRequest() async {
    if (await ensureSignedIn(context) && mounted) {
      await Navigator.of(context).push(MaterialPageRoute(builder: (_) => const RequestFormScreen()));
    }
  }

  @override
  Widget build(BuildContext context) {
    final signedIn = Session.instance.signedIn;
    final pages = signedIn
        ? _linked
              ? const [HomeVerifiedScreen(), MyWorkScreen(asTab: true), ResourcesScreen(), MyDocumentsScreen(asTab: true)]
              : [const HomeVerifiedScreen(), MyRequestsTab(onNewRequest: _newRequest), const ResourcesScreen(), const ProfileTab()]
        : const [HomePublicScreen(), ServicesScreen(), ResourcesScreen(), SignInTab()];
    return PopScope(
      canPop: _index == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _goTo(PublicTab.home);
      },
      child: ShellScope(
        goTo: _goTo,
        child: Scaffold(
          key: _scaffoldKey,
          drawer: signedIn ? const AppDrawer() : null,
          drawerEnableOpenDragGesture: false,
          body: SafeArea(
            bottom: false,
            child: IndexedStack(key: ValueKey('$signedIn$_linked'), index: _index, children: pages),
          ),
          bottomNavigationBar: DecoratedBox(
            decoration: const BoxDecoration(
              border: Border(top: BorderSide(color: AppColors.cardStroke)),
            ),
            child: NavigationBar(
              // The bar has a Scan button in the middle (index 2) that opens
              // the scanner instead of a tab, so tab 2+ sit one place right.
              selectedIndex: _index < 2 ? _index : _index + 1,
              onDestinationSelected: (i) {
                if (i == 2) {
                  Navigator.of(context).push(MaterialPageRoute(builder: (_) => const DocScannerScreen(autoStart: true)));
                  return;
                }
                setState(() => _index = i < 2 ? i : i - 1);
              },
              labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
              destinations: [
                NavigationDestination(
                  icon: const Icon(Icons.home_outlined),
                  selectedIcon: const Icon(Icons.home_rounded),
                  label: tr('Home'),
                ),
                signedIn && _linked
                    ? NavigationDestination(
                        icon: const Icon(Icons.work_outline),
                        selectedIcon: const Icon(Icons.work),
                        label: tr('My Work'),
                      )
                    : signedIn
                    ? NavigationDestination(
                        icon: const Icon(Icons.description_outlined),
                        selectedIcon: const Icon(Icons.description),
                        label: tr('My Requests'),
                      )
                    : NavigationDestination(
                        icon: const Icon(Icons.business_center_outlined),
                        selectedIcon: const Icon(Icons.business_center),
                        label: tr('Services'),
                      ),
                NavigationDestination(icon: const _ScanIcon(), label: tr('Scan'), tooltip: tr('Document Scanner')),
                NavigationDestination(
                  icon: const Icon(Icons.handyman_outlined),
                  selectedIcon: const Icon(Icons.handyman),
                  label: tr('Tools'),
                ),
                signedIn && _linked
                    ? NavigationDestination(
                        icon: const Icon(Icons.folder_outlined),
                        selectedIcon: const Icon(Icons.folder),
                        label: tr('Documents'),
                      )
                    : NavigationDestination(
                        icon: const Icon(Icons.person_outline),
                        selectedIcon: const Icon(Icons.person),
                        label: tr(signedIn ? 'Profile' : 'Sign In'),
                      ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Round blue Scan button in the middle of the bottom bar.
class _ScanIcon extends StatelessWidget {
  const _ScanIcon();

  @override
  Widget build(BuildContext context) => Container(
    width: 44,
    height: 28,
    decoration: BoxDecoration(
      gradient: const LinearGradient(colors: [AppColors.brandBlueBright, AppColors.brandBlue]),
      borderRadius: BorderRadius.circular(14),
      boxShadow: [BoxShadow(color: AppColors.brandBlue.withValues(alpha: 0.25), blurRadius: 8, offset: const Offset(0, 3))],
    ),
    child: const Icon(Icons.document_scanner_outlined, color: Colors.white, size: 19),
  );
}
