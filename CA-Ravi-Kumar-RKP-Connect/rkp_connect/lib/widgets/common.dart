import 'package:material_ui/material_ui.dart';

import '../app/links.dart';
import '../app/theme.dart';
import 'brand.dart';
import '../screens/about_screen.dart';
import 'illustrations.dart';
import '../app/lang.dart';

/// Maps `iconKey` values used in the bundled JSON to Material icons.
IconData iconForKey(String? key) => switch (key) {
  'gst' => Icons.receipt_long_outlined,
  'income_tax' => Icons.calculate_outlined,
  'company' => Icons.apartment_outlined,
  'accounting' => Icons.menu_book_outlined,
  'tds' => Icons.percent,
  'audit' => Icons.fact_check_outlined,
  'roc' => Icons.business_center_outlined,
  'trademark' => Icons.workspace_premium_outlined,
  'advisory' => Icons.support_agent_outlined,
  'update' => Icons.trending_up,
  'alert' => Icons.campaign_outlined,
  _ => Icons.description_outlined,
};

/// Rounded square tile with a soft background and coloured icon.
class IconTile extends StatelessWidget {
  const IconTile({super.key, required this.icon, this.accent = Accent.blue, this.size = 44, this.iconSize});
  final IconData icon;
  final Accent accent;
  final double size;
  final double? iconSize;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(color: accent.soft, borderRadius: BorderRadius.circular(size * 0.28)),
    child: Icon(icon, color: accent.color, size: iconSize ?? size * 0.52),
  );
}

/// White rounded card with the standard stroke and a soft shadow.
class AppCard extends StatelessWidget {
  const AppCard({super.key, required this.child, this.padding = const EdgeInsets.all(16), this.onTap, this.color});
  final Widget child;
  final EdgeInsetsGeometry padding;
  final VoidCallback? onTap;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(16);
    return Container(
      decoration: BoxDecoration(
        color: color ?? AppColors.surfaceCard,
        borderRadius: radius,
        border: Border.all(color: AppColors.cardStroke),
        boxShadow: [BoxShadow(color: AppColors.textPrimary.withValues(alpha: 0.04), blurRadius: 12, offset: const Offset(0, 4))],
      ),
      child: Material(
        type: MaterialType.transparency,
        child: InkWell(
          borderRadius: radius,
          onTap: onTap,
          child: Padding(padding: padding, child: child),
        ),
      ),
    );
  }
}

class SectionHeader extends StatelessWidget {
  const SectionHeader({super.key, required this.title, this.actionLabel, this.onAction});
  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 22, 8, 10),
      child: Row(
        children: [
          Expanded(
            child: Text(
              tr(title),
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
          ),
          if (actionLabel != null)
            TextButton(
              onPressed: onAction,
              style: TextButton.styleFrom(minimumSize: const Size(48, 32), padding: const EdgeInsets.symmetric(horizontal: 8)),
              child: Text(tr(actionLabel!)),
            ),
        ],
      ),
    );
  }
}

/// Blue gradient hero (spec 11.1). Content varies by user state.
class HeroCard extends StatelessWidget {
  const HeroCard({
    super.key,
    required this.eyebrow,
    required this.title,
    required this.body,
    required this.ctaLabel,
    required this.onCta,
    this.illustration,
    this.chip,
    this.translateTitle = true,
    this.titleWidget,
  });
  final String eyebrow;
  final String title;
  final String body;
  final String ctaLabel;
  final VoidCallback onCta;
  final Widget? illustration;

  /// Optional status chip (e.g. Verified User) under the body text.
  final Widget? chip;

  /// False when [title] is data (e.g. the user's name), not a UI string.
  final bool translateTitle;

  /// Replaces the [title] text (e.g. the RKP CONNECT wordmark on a white pill).
  final Widget? titleWidget;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        gradient: AppColors.heroGradient,
        borderRadius: BorderRadius.circular(20),
        boxShadow: [BoxShadow(color: AppColors.brandBlue.withValues(alpha: 0.25), blurRadius: 18, offset: const Offset(0, 8))],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(20),
        child: Stack(
          children: [
            const Positioned.fill(child: HeroBackdrop()),
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 20, 12, 18),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          tr(eyebrow),
                          style: const TextStyle(color: Colors.white, fontSize: 14, fontWeight: FontWeight.w500),
                        ),
                        const SizedBox(height: 4),
                        if (titleWidget != null)
                          Padding(padding: const EdgeInsets.symmetric(vertical: 4), child: titleWidget!)
                        else
                          Text(
                            translateTitle ? tr(title) : title,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            // Hero heading in the brand font (spec: wordmark + selected hero headings).
                            style: const TextStyle(
                              fontFamily: kBrandFont,
                              fontFamilyFallback: kFontFallback,
                              color: Colors.white,
                              fontSize: 24,
                              height: 1.15,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        const SizedBox(height: 8),
                        Text(tr(body), style: TextStyle(color: Colors.white.withValues(alpha: 0.88), fontSize: 13, height: 1.4)),
                        if (chip != null) ...[const SizedBox(height: 10), chip!],
                        const SizedBox(height: 16),
                        FilledButton(
                          onPressed: onCta,
                          style: FilledButton.styleFrom(
                            backgroundColor: Colors.white,
                            foregroundColor: AppColors.brandBlue,
                            minimumSize: const Size(0, 40),
                            padding: const EdgeInsets.symmetric(horizontal: 18),
                            textStyle: const TextStyle(
                              fontFamily: 'Roboto',
                              fontFamilyFallback: kFontFallback,
                              fontSize: 13,
                              fontWeight: FontWeight.w700,
                            ),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                          ),
                          child: Text(tr(ctaLabel)),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 6),
                  illustration ?? LayoutBuilder(builder: (context, c) => const DocumentShieldIllustration(size: 104)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Quick action tile: icon tile + two-line label.
class QuickActionCard extends StatelessWidget {
  const QuickActionCard({super.key, required this.icon, required this.label, required this.accent, required this.onTap});
  final IconData icon;
  final String label;
  final Accent accent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      onTap: onTap,
      padding: const EdgeInsets.fromLTRB(4, 12, 4, 10),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          IconTile(icon: icon, accent: accent, size: 42),
          const SizedBox(height: 8),
          SizedBox(
            height: 32,
            child: Center(
              child: Text(
                tr(label),
                textAlign: TextAlign.center,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 11.5, height: 1.25, fontWeight: FontWeight.w500, color: AppColors.textPrimary),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Compact 1×1 tool tile for the Home quick-tools row.
class ToolChip extends StatelessWidget {
  const ToolChip({super.key, required this.icon, required this.label, required this.accent, required this.onTap});
  final IconData icon;
  final String label;
  final Accent accent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return AspectRatio(
      aspectRatio: 1,
      child: Material(
        color: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: const BorderSide(color: AppColors.cardStroke),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(4),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Container(
                  width: 32,
                  height: 32,
                  decoration: BoxDecoration(color: accent.soft, shape: BoxShape.circle),
                  child: Icon(icon, color: accent.color, size: 19),
                ),
                const SizedBox(height: 3),
                Flexible(
                  child: Text(
                    tr(label),
                    textAlign: TextAlign.center,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 9.5, height: 1.1, color: AppColors.textSecondary, fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Small rounded label (status / category).
class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.label, this.accent = Accent.blue, this.grey = false});
  final String label;
  final Accent accent;
  final bool grey;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(color: grey ? const Color(0xFFF0F2F5) : accent.soft, borderRadius: BorderRadius.circular(20)),
    child: Text(
      tr(label),
      style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: grey ? AppColors.textSecondary : accent.color),
    ),
  );
}

/// Inner screen scaffold: sticky header with back arrow and title.
class InnerScaffold extends StatelessWidget {
  const InnerScaffold({super.key, required this.title, required this.body, this.actions, this.bottom});
  final String title;
  final Widget body;
  final List<Widget>? actions;
  final Widget? bottom;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(tr(title), maxLines: 1, overflow: TextOverflow.ellipsis),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_ios_new, size: 20),
          tooltip: tr('Back'),
          onPressed: () => Navigator.of(context).maybePop(),
        ),
        actions: actions,
        bottom: const PreferredSize(preferredSize: Size.fromHeight(1), child: Divider()),
      ),
      body: body,
      bottomNavigationBar: bottom == null
          ? null
          : Container(
              decoration: const BoxDecoration(
                color: AppColors.surfaceCard,
                border: Border(top: BorderSide(color: AppColors.cardStroke)),
              ),
              child: SafeArea(
                top: false,
                child: Padding(padding: const EdgeInsets.fromLTRB(16, 12, 16, 12), child: bottom),
              ),
            ),
    );
  }
}

/// Top-level tab page title (title lives in the page, no app bar).
class TabTitle extends StatelessWidget {
  const TabTitle(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
    child: Text(
      tr(text),
      style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
    ),
  );
}

/// Visit Website · Leave Feedback · Contact Office.
class FooterLinks extends StatelessWidget {
  const FooterLinks({super.key});

  @override
  Widget build(BuildContext context) {
    // Four equal columns (solid colour icon above label) inside a soft card,
    // so the links stand out and stay on one line in English and Hindi.
    Widget link(IconData icon, String label, Color color, VoidCallback onTap) => Expanded(
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 2),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: color,
                  shape: BoxShape.circle,
                  boxShadow: [BoxShadow(color: color.withValues(alpha: 0.35), blurRadius: 8, offset: const Offset(0, 3))],
                ),
                child: Icon(icon, size: 22, color: Colors.white),
              ),
              const SizedBox(height: 7),
              Text(
                tr(label),
                textAlign: TextAlign.center,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 11.5, height: 1.25, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
              ),
            ],
          ),
        ),
      ),
    );
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 8),
        decoration: BoxDecoration(
          gradient: const LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [AppColors.brandBlueSoft, AppColors.brandGreenSoft],
          ),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: AppColors.brandBlue.withValues(alpha: 0.10)),
        ),
        child: Column(
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                link(Icons.info_outline, 'About Us', AppColors.brandBlue, () => AboutScreen.open(context)),
                link(Icons.star_rounded, 'Leave Feedback', AppColors.brandOrange, () => openFeedback(context)),
                link(Icons.call, 'Contact Office', AppColors.brandGreen, () => showContactOffice(context)),
                link(Icons.share, 'Share App', AppColors.brandBlueBright, () => shareApp(context)),
              ],
            ),
            const Padding(padding: EdgeInsets.fromLTRB(12, 10, 12, 6), child: FirmSignature(size: 16)),
          ],
        ),
      ),
    );
  }
}

/// Simple empty / error placeholder.
class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.icon, required this.title, this.message});
  final IconData icon;
  final String title;
  final String? message;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 40),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        IconTile(icon: icon, size: 56),
        const SizedBox(height: 14),
        Text(
          tr(title),
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
        ),
        if (message != null) ...[
          const SizedBox(height: 6),
          Text(
            tr(message!),
            textAlign: TextAlign.center,
            style: const TextStyle(color: AppColors.textSecondary),
          ),
        ],
      ],
    ),
  );
}
