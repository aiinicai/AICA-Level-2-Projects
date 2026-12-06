import 'package:material_ui/material_ui.dart';

import '../app/lang.dart';
import '../app/theme.dart';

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
