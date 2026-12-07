import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:material_ui/material_ui.dart';

import '../../app/theme.dart';
import '../../data/repo.dart';
import '../../widgets/common.dart';

class DocumentDeletionReportScreen extends StatelessWidget {
  const DocumentDeletionReportScreen({super.key});

  @override
  Widget build(BuildContext context) => InnerScaffold(
    title: 'Deleted documents',
    body: StreamBuilder<QuerySnapshot<Map<String, dynamic>>>(
      stream: FirebaseFirestore.instance
          .collection('document_deletion_audit')
          .orderBy('deletedAt', descending: true)
          .limit(200)
          .snapshots(),
      builder: (context, snap) {
        if (snap.hasError) {
          return const EmptyState(
            icon: Icons.cloud_off_outlined,
            title: 'Could not load the audit log',
            message: 'Publish the updated Firestore rules, then reopen this report.',
          );
        }
        if (!snap.hasData) return const Center(child: CircularProgressIndicator());
        if (snap.data!.docs.isEmpty) {
          return const EmptyState(
            icon: Icons.delete_outline,
            title: 'No deleted documents',
            message: 'Document removals and their recovery details will appear here.',
          );
        }
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
          children: [
            const Text(
              'Admin-only log. A deleted file can be restored for up to 30 days while its Drive copy remains recoverable.',
              style: TextStyle(color: AppColors.textSecondary),
            ),
            const SizedBox(height: 12),
            for (final d in snap.data!.docs) _entry(context, d.id, d.data()),
          ],
        );
      },
    ),
  );

  Widget _entry(BuildContext context, String auditId, Map<String, dynamic> d) {
    final at = _date(d['deletedAt']);
    final age = at == null ? 999 : DateTime.now().difference(at).inDays;
    final canRestore = d['status'] == 'deleted' && age < 30 &&
        '${d['driveFileId'] ?? ''}'.isNotEmpty &&
        '${d['storagePath'] ?? ''}'.isNotEmpty;
    final status = '${d['status'] ?? 'unknown'}';
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: AppCard(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Icon(Icons.description_outlined, color: AppColors.brandBlue),
          const SizedBox(width: 10),
          Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${d['name'] ?? 'Document'}', style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 3),
            Text('${d['clientName'] ?? 'Unknown client'} · ${d['folderPath'] ?? 'Client root'}',
              style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
          ])),
          _status(status),
        ]),
        const Divider(height: 20),
        Text('Deleted by ${d['deletedByName'] ?? d['deletedBy'] ?? 'Unknown'} (${d['deletedByRole'] ?? 'role unknown'})',
          style: const TextStyle(fontSize: 12)),
        if (at != null) Text('Date: ${_format(at)}', style: const TextStyle(fontSize: 12, color: AppColors.textCaption)),
        if (d['driveTrashed'] == true || d['storageRemoved'] == true)
          Text('Drive copy: ${d['driveTrashed'] == true ? 'in Trash' : 'not moved'} · Firebase copy: ${d['storageRemoved'] == true ? 'removed' : 'not removed'}',
            style: const TextStyle(fontSize: 12, color: AppColors.textCaption)),
        if (d['error'] != null) ...[
          const SizedBox(height: 6),
          Text('Action error: ${d['error']}', style: const TextStyle(fontSize: 12, color: Colors.red)),
        ],
        if (canRestore) ...[
          const SizedBox(height: 8),
          Align(alignment: Alignment.centerRight, child: OutlinedButton.icon(
            icon: const Icon(Icons.restore_from_trash_outlined),
            label: const Text('Restore document'),
            onPressed: () => _restore(context, auditId),
          )),
        ] else if (status == 'deleted')
          const Padding(
            padding: EdgeInsets.only(top: 8),
            child: Text('This entry is outside the recovery window or its Drive copy is unavailable.',
              style: TextStyle(fontSize: 12, color: AppColors.textCaption)),
          ),
      ])),
    );
  }

  Widget _status(String status) {
    final (label, color, bg) = switch (status) {
      'deleted' => ('Deleted', AppColors.brandGreen, AppColors.brandGreenSoft),
      'restored' => ('Restored', AppColors.brandBlue, AppColors.brandBlueSoft),
      'partial_failure' => ('Partial failure', Colors.red, const Color(0xFFFFEBEE)),
      _ => (status, AppColors.textSecondary, const Color(0xFFF0F2F5)),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(20)),
      child: Text(label, style: TextStyle(fontSize: 11, color: color, fontWeight: FontWeight.w700)),
    );
  }

  Future<void> _restore(BuildContext context, String auditId) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Restore this document?'),
        content: const Text('The file will return to Desk and the client app, if it was client-visible before deletion.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Restore')),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    try {
      await Repo.instance.restoreClientDoc(auditId);
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Restore requested. The file will return after Drive sync.')),
      );
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Could not request restore: $e')));
    }
  }

  static DateTime? _date(Object? v) => switch (v) {
    Timestamp t => t.toDate(),
    DateTime d => d,
    String s => DateTime.tryParse(s),
    _ => null,
  };

  static String _format(DateTime d) {
    final x = d.toLocal();
    String p(int n) => n.toString().padLeft(2, '0');
    return '${p(x.day)} ${_month(x.month)} ${x.year}, ${p(x.hour)}:${p(x.minute)}';
  }

  static String _month(int m) => const ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m - 1];
}
