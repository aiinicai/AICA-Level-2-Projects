import 'package:material_ui/material_ui.dart';
import 'package:rkp_connect/screens/tools/tools.dart' as shared;

import '../app/theme.dart';
import '../data/models.dart';
import '../data/scanner.dart';
import '../widgets/common.dart';
import 'scanner_screen.dart';
import 'shell.dart';

/// Tools for office staff: the scanner and all RKP Connect tools.
class ToolsScreen extends StatelessWidget {
  const ToolsScreen({super.key, required this.me});
  final OfficeUser me;

  void _push(BuildContext c, Widget w) => Navigator.of(c).push(MaterialPageRoute(builder: (_) => w));

  Widget _tile(BuildContext c, IconData icon, Color color, String title, String sub, VoidCallback onTap) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: AppCard(
      padding: const EdgeInsets.all(14),
      onTap: onTap,
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(color: color.withValues(alpha: 0.10), borderRadius: BorderRadius.circular(12)),
            child: Icon(icon, color: color),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                const SizedBox(height: 2),
                Text(sub, style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary)),
              ],
            ),
          ),
          const Icon(Icons.chevron_right, color: AppColors.textCaption),
        ],
      ),
    ),
  );

  /// Same colours as the client app's Tools grid.
  static Color _colour(shared.ToolKind t) => switch (t.accent.name) {
    'green' => AppColors.brandGreen,
    'orange' => AppColors.brandOrange,
    _ => AppColors.brandBlue,
  };

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.only(bottom: 32),
    children: [
      const PageHeader(title: 'Tools'),
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _tile(
                  context,
                  Icons.document_scanner_outlined,
                  AppColors.brandBlue,
                  'Document Scanner',
                  DocScanner.canUseCamera ? 'Scan papers to PDF or image; save or send' : 'Join photos into one small PDF',
                  () => _push(context, const ScannerScreen()),
                ),
                for (final t in shared.hubTools)
                  if (t != shared.ToolKind.docScanner)
                    _tile(context, t.icon, _colour(t), t.title, t.subtitle, () => shared.openTool(context, t)),
              ],
            ),
          ),
        ),
      ),
    ],
  );
}
