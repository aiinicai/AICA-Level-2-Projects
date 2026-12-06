import 'package:material_ui/material_ui.dart';

import '../../app/config.dart';
import '../../app/lang.dart';
import '../../app/links.dart';
import '../../app/theme.dart';
import '../../backend/session.dart';
import '../../data/account_models.dart';
import '../../widgets/brand.dart';
import '../../widgets/common.dart';
import '../about_screen.dart';
import '../home_public_screen.dart' show ServiceCard;
import '../../data/models.dart';
import '../../data/repository.dart';
import '../request_gate.dart';
import '../shell.dart';
import '../tools/how_to_screen.dart';
import '../tools/tools.dart';
import 'my_work_screen.dart';
import 'profile_screen.dart';
import 'requests_screens.dart';
import '../legal/legal_screen.dart';

/// Spec 6.5: Verified User dashboard.
class HomeVerifiedScreen extends StatelessWidget {
  const HomeVerifiedScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final shell = ShellScope.maybeOf(context);
    final b = Session.instance.backend!;
    return ListenableBuilder(
      listenable: Session.instance,
      builder: (context, _) {
        final u = Session.instance.user;
        return CustomScrollView(
          slivers: [
            // Top bar: menu, wordmark, bell, avatar.
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(4, 6, 6, 6),
                child: Row(
                  children: [
                    IconButton(
                      tooltip: tr('Menu'),
                      icon: const Icon(Icons.menu, color: AppColors.brandBlue),
                      onPressed: () => Scaffold.of(context).openDrawer(),
                    ),
                    const Expanded(
                      child: Align(
                        alignment: Alignment.centerLeft,
                        child: FittedBox(fit: BoxFit.scaleDown, child: Wordmark(size: 24)),
                      ),
                    ),
                    const NotificationBell(),
                    InkWell(
                      customBorder: const CircleBorder(),
                      onTap: () => shell?.goTo(PublicTab.signIn),
                      child: Padding(
                        padding: const EdgeInsets.all(6),
                        child: UserAvatar(user: u, size: 34),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            SliverPadding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              sliver: SliverToBoxAdapter(
                child: HeroCard(
                  eyebrow: 'Welcome back,',
                  title: (u?.name.trim().isNotEmpty ?? false) ? u!.name.trim().split(' ').first : tr('Client'),
                  translateTitle: false,
                  body: 'Manage your requests, track updates and access our services.',
                  chip: UserStateChip(state: u?.state ?? UserState.verified, onDark: true),
                  ctaLabel: 'View Profile',
                  onCta: () => shell?.goTo(PublicTab.signIn),
                ),
              ),
            ),
            const SliverToBoxAdapter(child: SectionHeader(title: 'Quick Actions')),
            SliverPadding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              sliver: SliverToBoxAdapter(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: QuickActionCard(
                        icon: Icons.edit_note,
                        label: 'Request Assistance',
                        accent: Accent.orange,
                        onTap: () => startRequestAssistance(context),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: QuickActionCard(
                        icon: Icons.description_outlined,
                        label: 'My Requests',
                        accent: Accent.blue,
                        onTap: () => shell?.goTo(PublicTab.services),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: QuickActionCard(
                        icon: Icons.handyman_outlined,
                        label: 'Tools',
                        accent: Accent.green,
                        onTap: () => shell?.goTo(PublicTab.resources),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: QuickActionCard(
                        icon: Icons.person_outline,
                        label: 'Profile',
                        accent: Accent.blue,
                        onTap: () => shell?.goTo(PublicTab.signIn),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SliverToBoxAdapter(child: MyWorkBanner()),
            const SliverPadding(
              padding: EdgeInsets.fromLTRB(16, 12, 16, 0),
              sliver: SliverToBoxAdapter(child: HowToBanner()),
            ),
            SliverToBoxAdapter(
              child: SectionHeader(title: 'My Requests', actionLabel: 'View All', onAction: () => shell?.goTo(PublicTab.services)),
            ),
            SliverToBoxAdapter(
              child: StreamBuilder<List<ClientRequest>>(
                stream: b.myRequests(),
                builder: (context, snap) {
                  final list = (snap.data ?? const <ClientRequest>[]).take(3).toList();
                  if (list.isEmpty) {
                    return Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 16),
                      child: AppCard(
                        onTap: () => startRequestAssistance(context),
                        child: Row(
                          children: [
                            const IconTile(icon: Icons.inbox_outlined, size: 40),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Text(
                                tr('No requests yet. Tap here to ask our team for help.'),
                                style: const TextStyle(fontSize: 13.5, height: 1.4, color: AppColors.textSecondary),
                              ),
                            ),
                          ],
                        ),
                      ),
                    );
                  }
                  return Column(
                    children: [
                      for (final r in list)
                        Padding(
                          padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
                          child: RequestListItem(request: r),
                        ),
                    ],
                  );
                },
              ),
            ),
            // Shown only when there is at least one notification.
            SliverToBoxAdapter(
              child: StreamBuilder<List<AppNotification>>(
                stream: b.notifications(),
                builder: (context, snap) {
                  final list = (snap.data ?? const <AppNotification>[]).take(2).toList();
                  if (list.isEmpty) return const SizedBox.shrink();
                  return Column(
                    children: [
                      SectionHeader(
                        title: 'Recent Notifications',
                        actionLabel: 'View All',
                        onAction: () => NotificationsScreen.open(context),
                      ),
                      for (final n in list)
                        Padding(
                          padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
                          child: NotificationItem(notification: n),
                        ),
                    ],
                  );
                },
              ),
            ),
            const SliverToBoxAdapter(child: SectionHeader(title: 'Services & Support')),
            SliverToBoxAdapter(
              child: FutureBuilder<List<ServiceItem>>(
                future: Repo.instance.services(),
                builder: (context, snap) {
                  final items = snap.data ?? const <ServiceItem>[];
                  return SizedBox(
                    height: 184,
                    child: ListView.separated(
                      scrollDirection: Axis.horizontal,
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 2),
                      itemCount: items.length,
                      separatorBuilder: (_, _) => const SizedBox(width: 10),
                      itemBuilder: (context, i) => ServiceCard(service: items[i]),
                    ),
                  );
                },
              ),
            ),
            SliverToBoxAdapter(
              child: SectionHeader(title: 'Tools', actionLabel: 'View All', onAction: () => shell?.goTo(PublicTab.resources)),
            ),
            SliverPadding(
              padding: const EdgeInsets.symmetric(horizontal: 10),
              sliver: SliverToBoxAdapter(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    for (final t in homeTools)
                      Expanded(
                        child: ToolChip(icon: t.icon, label: t.shortLabel, accent: t.accent, onTap: () => openTool(context, t)),
                      ),
                  ],
                ),
              ),
            ),
            const SliverToBoxAdapter(child: SizedBox(height: 8)),
            const SliverToBoxAdapter(child: FooterLinks()),
            const SliverToBoxAdapter(child: SizedBox(height: 8)),
          ],
        );
      },
    );
  }
}

/// Spec 6.7: drawer for signed-in users (secondary menu).
class AppDrawer extends StatelessWidget {
  const AppDrawer({super.key});

  @override
  Widget build(BuildContext context) {
    final u = Session.instance.user;
    Widget item(IconData icon, String label, VoidCallback onTap) => ListTile(
      leading: Icon(icon, color: AppColors.brandBlue),
      title: Text(tr(label), style: const TextStyle(fontWeight: FontWeight.w500)),
      onTap: () {
        Navigator.pop(context);
        onTap();
      },
    );
    return Drawer(
      backgroundColor: Colors.white,
      child: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 20, 20, 12),
              child: Row(
                children: [
                  UserAvatar(user: u, size: 52),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          u?.displayName ?? '',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                        ),
                        Text(u?.phoneLabel ?? '', style: const TextStyle(color: AppColors.textSecondary, fontSize: 13)),
                        const SizedBox(height: 6),
                        UserStateChip(state: u?.state ?? UserState.verified),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            const Divider(),
            Expanded(
              child: ListView(
                children: [
                  item(Icons.notifications_none, 'Notifications', () => NotificationsScreen.open(context)),
                  item(Icons.info_outline, 'About RKP Connect', () => AboutScreen.open(context)),
                  item(Icons.support_agent, 'Help & Support', () => showContactOffice(context)),
                  item(Icons.language, 'Visit Website', () => openWebsite(context)),
                  item(Icons.privacy_tip_outlined, 'Privacy Policy', () => LegalScreen.open(context, LegalDoc.privacy)),
                  item(Icons.description_outlined, 'Terms & Conditions', () => LegalScreen.open(context, LegalDoc.terms)),
                  item(Icons.logout, 'Logout', () => confirmSignOut(context)),
                ],
              ),
            ),
            const Divider(height: 1),
            const Padding(
              padding: EdgeInsets.fromLTRB(16, 14, 16, 0),
              child: FirmSignature(size: 15, logo: 40, align: Alignment.centerLeft),
            ),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Text(
                '${tr('App Version')} ${AppConfig.appVersion}',
                style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
