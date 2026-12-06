import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../data/models.dart';
import '../data/repository.dart';
import '../widgets/brand.dart';
import '../widgets/common.dart';
import 'portal_webview_screen.dart';
import 'request_gate.dart';
import 'service_detail_screen.dart';
import 'shell.dart';
import 'tools/how_to_screen.dart';
import 'tools/tools.dart';
import '../app/lang.dart';
import '../app/links.dart';
import '../widgets/lang_switch.dart';
import '../widgets/whatsapp_icon.dart';

/// Spec 6.4: Public dashboard. No bell, profile, My Requests,
/// notifications, account linking or Client Portal here.
class HomePublicScreen extends StatelessWidget {
  const HomePublicScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final shell = ShellScope.maybeOf(context);
    return CustomScrollView(
      slivers: [
        // Top bar: wordmark, language switch and share (no bell / profile).
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 10, 6, 8),
            child: Row(
              children: [
                const Expanded(
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: FittedBox(fit: BoxFit.scaleDown, child: Wordmark(size: 26)),
                  ),
                ),
                const LanguageToggle(),
                Builder(
                  builder: (ctx) => IconButton(
                    tooltip: tr('Share App'),
                    icon: const Icon(Icons.share_outlined, color: AppColors.brandBlue),
                    onPressed: () => shareApp(ctx),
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
              eyebrow: 'Welcome to',
              title: 'RKP Connect',
              titleWidget: Container(
                padding: const EdgeInsets.fromLTRB(12, 8, 12, 7),
                decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(10)),
                child: const Wordmark(size: 24),
              ),
              body: 'Your trusted partner for compliance, advisory, and business solutions.',
              ctaLabel: 'Explore Services',
              onCta: () => shell?.goTo(PublicTab.services),
            ),
          ),
        ),
        const SliverToBoxAdapter(child: SectionHeader(title: 'Quick Access')),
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
                    icon: Icons.business_center_outlined,
                    label: 'Services & Support',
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
                    icon: Icons.verified_user_outlined,
                    label: 'Existing Client Sign In',
                    accent: Accent.green,
                    onTap: () =>
                        Navigator.of(context)
                            .push(MaterialPageRoute(builder: (_) => const PortalWebViewScreen(title: 'Existing Client Sign In'))),
                  ),
                ),
              ],
            ),
          ),
        ),
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          sliver: SliverToBoxAdapter(child: WhatsAppCard(onTap: () => openWhatsApp(context))),
        ),
        const SliverPadding(
          padding: EdgeInsets.fromLTRB(16, 10, 16, 0),
          sliver: SliverToBoxAdapter(child: HowToBanner()),
        ),
        SliverToBoxAdapter(
          child: SectionHeader(title: 'Popular Services', actionLabel: 'View All', onAction: () => shell?.goTo(PublicTab.services)),
        ),
        const SliverToBoxAdapter(child: _PopularServices()),
        SliverToBoxAdapter(
          child: SectionHeader(title: 'Useful Tools', actionLabel: 'View All', onAction: () => shell?.goTo(PublicTab.resources)),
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
  }
}

class _PopularServices extends StatelessWidget {
  const _PopularServices();

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<ServiceItem>>(
      future: Repo.instance.services(),
      builder: (context, snap) {
        final items = (snap.data ?? const <ServiceItem>[]).take(4).toList();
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
    );
  }
}

/// Carousel card: icon, title, description, Request.
class ServiceCard extends StatelessWidget {
  const ServiceCard({super.key, required this.service});
  final ServiceItem service;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: 158,
      child: AppCard(
        padding: const EdgeInsets.fromLTRB(14, 14, 6, 4),
        onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => ServiceDetailScreen(service: service))),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            IconTile(icon: iconForKey(service.iconKey), accent: service.accent, size: 38),
            const SizedBox(height: 10),
            Text(
              service.title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
            const SizedBox(height: 4),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.only(right: 8),
                child: Text(
                  service.summary,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 12, height: 1.35, color: AppColors.textSecondary),
                ),
              ),
            ),
            TextButton(
              onPressed: () => startRequestAssistance(context, service: service),
              style: TextButton.styleFrom(padding: EdgeInsets.zero, minimumSize: const Size(0, 34)),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [Text(tr('Request')), SizedBox(width: 2), Icon(Icons.chevron_right, size: 18)],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
