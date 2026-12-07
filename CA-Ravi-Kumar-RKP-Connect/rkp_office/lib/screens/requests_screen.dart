import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../app/theme.dart';
import '../app/whatsapp.dart';
import '../data/models.dart';
import '../data/repo.dart';
import '../widgets/common.dart';
import '../widgets/kpi_cards.dart';
import '../widgets/whatsapp_logo.dart';
import 'request_detail_screen.dart';
import 'shell.dart';
import '../widgets/toast.dart';

class RequestsScreen extends StatefulWidget {
  const RequestsScreen({super.key, required this.me, this.approvalsOnly = false, this.initialFilter = 'open'});
  final OfficeUser me;

  /// Admin tab: requests with a reply waiting for approval.
  final bool approvalsOnly;

  /// KPI card selected when the page opens (e.g. from a Home card).
  final String initialFilter;

  @override
  State<RequestsScreen> createState() => _RequestsScreenState();
}

class _RequestsScreenState extends State<RequestsScreen> {
  late String _filter = widget.initialFilter;
  String _q = '';
  late Stream<List<OfficeRequest>> _stream = Repo.instance.requests(widget.me);

  @override
  void didUpdateWidget(covariant RequestsScreen old) {
    super.didUpdateWidget(old);
    // Admin sees all requests, staff only theirs: follow a role change.
    if (old.me.isAdmin != widget.me.isAdmin || old.me.email != widget.me.email) {
      _stream = Repo.instance.requests(widget.me);
    }
  }

  late final Stream<List<OfficeUser>> _team = Repo.instance.staff();

  bool _match(OfficeRequest r) {
    if (widget.approvalsOnly) return r.awaitingApproval;
    if (!Kpi.byKey(_filter).test(r)) return false;
    if (_q.isEmpty) return true;
    return [r.displayId, r.clientName, r.clientPhone, r.subject, r.serviceTitle, r.assignedToName].join(' ').toLowerCase().contains(_q);
  }

  @override
  Widget build(BuildContext context) {
    return StreamBuilder<List<OfficeRequest>>(
      stream: _stream,
      builder: (context, snap) {
        final all = snap.data ?? const <OfficeRequest>[];
        final list = all.where(_match).toList();
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: widget.approvalsOnly ? 'Approvals' : (widget.me.isAdmin ? 'All requests' : 'My requests'),
              trailing: Text(
                '${list.length}',
                style: const TextStyle(color: AppColors.textSecondary, fontWeight: FontWeight.w600),
              ),
            ),
            if (!widget.approvalsOnly) ...[
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
                child: TextField(
                  decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search name, mobile, request ID, subject'),
                  onChanged: (v) => setState(() => _q = v.trim().toLowerCase()),
                ),
              ),
              KpiStrip(requests: all, selected: _filter, onSelect: (k) => setState(() => _filter = k)),
            ],
            Expanded(
              child: snap.hasError
                  ? const EmptyState(
                      icon: Icons.error_outline,
                      title: 'Could not load requests',
                      message: 'Check the internet and try again.',
                    )
                  : !snap.hasData
                  ? const Center(child: CircularProgressIndicator())
                  : list.isEmpty
                  ? EmptyState(
                      icon: Icons.inbox_outlined,
                      title: widget.approvalsOnly ? 'Nothing to approve' : 'No requests here',
                      message: widget.approvalsOnly ? 'Replies written by team members appear here for approval.' : null,
                    )
                  : StreamBuilder<List<OfficeUser>>(
                      stream: _team,
                      builder: (context, ts) {
                        final team = (ts.data ?? const <OfficeUser>[]).where((u) => u.active).toList();
                        return ListView.separated(
                          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
                          itemCount: list.length,
                          separatorBuilder: (_, _) => const SizedBox(height: 10),
                          itemBuilder: (context, i) => RequestCard(r: list[i], me: widget.me, team: team, showAssignee: widget.me.isAdmin),
                        );
                      },
                    ),
            ),
          ],
        );
      },
    );
  }
}

class RequestCard extends StatelessWidget {
  const RequestCard({super.key, required this.r, required this.me, this.team = const [], this.showAssignee = true});
  final OfficeRequest r;
  final OfficeUser me;
  final List<OfficeUser> team;
  final bool showAssignee;

  @override
  Widget build(BuildContext context) => AppCard(
    padding: const EdgeInsets.all(14),
    onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => RequestDetailScreen(requestId: r.id))),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                '${r.displayId} · ${r.clientName}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.brandBlue),
              ),
            ),
            if (r.clientFollowUp) ...[const StatusBadge(label: 'Client message', accent: Accent.orange), const SizedBox(width: 6)],
            if (r.isOverdue) ...[const StatusBadge(label: 'Overdue', accent: Accent.red), const SizedBox(width: 6)],
            if (r.awaitingApproval) ...[const StatusBadge(label: 'Approval pending', accent: Accent.orange), const SizedBox(width: 6)],
            StatusBadge(label: ReqStatus.label(r.status), accent: ReqStatus.accent(r.status)),
          ],
        ),
        const SizedBox(height: 6),
        Text(
          r.subject,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 4),
        Row(
          children: [
            Expanded(
              child: Text(
                '${r.serviceTitle} · ${dateTimeLabel(r.createdAt)}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
              ),
            ),
            if (r.hasAttachment) const Icon(Icons.attach_file, size: 16, color: AppColors.textCaption),
            if (showAssignee) ...[
              const SizedBox(width: 6),
              Text(
                r.assignedTo.isEmpty ? 'Unassigned' : r.assignedToName,
                style: TextStyle(fontSize: 12, color: r.assignedTo.isEmpty ? AppColors.brandOrange : AppColors.textSecondary),
              ),
              // Team holds active people only: an assignee missing from it is disabled.
              if (r.assignedTo.isNotEmpty && r.isPending && team.isNotEmpty && !team.any((t) => t.email == r.assignedTo)) ...[
                const SizedBox(width: 4),
                const StatusBadge(label: 'Assignee disabled', accent: Accent.red),
              ],
            ],
          ],
        ),
        const SizedBox(height: 6),
        const Divider(height: 1),
        QuickActions(r: r, me: me, team: team),
      ],
    ),
  );
}

/// One-tap actions on a request row: call, WhatsApp, email, assign, status.
class QuickActions extends StatelessWidget {
  const QuickActions({super.key, required this.r, required this.me, required this.team});
  final OfficeRequest r;
  final OfficeUser me;
  final List<OfficeUser> team;

  static const _statuses = [
    ('under_review', 'Under Review', Icons.manage_search),
    ('awaiting_document', 'Awaiting Document', Icons.description_outlined),
    ('closed', 'Closed', Icons.task_alt),
  ];

  Future<void> _open(String url) => launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);

  void _snack(BuildContext c, String t) => showToast(c, t);

  Future<void> _assign(BuildContext c, OfficeUser to) async {
    if (to.email == r.assignedTo) return;
    try {
      await Repo.instance.assign(r, to);
      if (c.mounted) _snack(c, '${r.displayId} assigned to ${to.name}');
    } catch (e) {
      if (c.mounted) _snack(c, 'Could not assign: $e');
    }
  }

  Future<void> _status(BuildContext c, String status, String label) async {
    final note = TextEditingController();
    final ok = await showDialog<bool>(
      context: c,
      builder: (d) => AlertDialog(
        title: Text('${r.displayId}: $label'),
        content: TextField(
          controller: note,
          maxLines: 3,
          minLines: 1,
          decoration: InputDecoration(
            hintText: status == 'awaiting_document'
                ? 'Which documents should the client send? (optional)'
                : 'Note for the client (optional)',
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(d, true), child: const Text('Update')),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await Repo.instance.setStatus(r, status, note.text);
      if (c.mounted) _snack(c, 'Status: $label');
    } catch (e) {
      if (c.mounted) _snack(c, 'Could not save: $e');
    }
  }

  Widget _btn(IconData icon, String tip, Color color, VoidCallback? onTap) => IconButton(
    tooltip: tip,
    visualDensity: VisualDensity.compact,
    icon: Icon(icon, size: 21, color: color),
    onPressed: onTap,
  );

  @override
  Widget build(BuildContext context) {
    final canAct = me.isAdmin || r.assignedTo == me.email;
    final wa = r.waDigits;
    return Row(
      children: [
        if (r.clientPhone.isNotEmpty) _btn(Icons.call, 'Call', AppColors.brandBlue, () => _open('tel:${r.clientPhone}')),
        if (wa.isNotEmpty)
          GestureDetector(
            onLongPress: () => openWhatsApp(context, wa, ask: true),
            onSecondaryTap: () => openWhatsApp(context, wa, ask: true),
            child: IconButton(
              tooltip: 'WhatsApp',
              visualDensity: VisualDensity.compact,
              icon: const WhatsAppLogo(size: 21),
              onPressed: () => openWhatsApp(context, wa),
            ),
          ),
        if (r.clientEmail.isNotEmpty)
          _btn(
            Icons.mail_outline,
            'Email',
            AppColors.brandOrange,
            () => _open('mailto:${r.clientEmail}?subject=${Uri.encodeComponent('${r.displayId}: ${r.subject}')}'),
          ),
        const Spacer(),
        if (me.isAdmin && team.isNotEmpty)
          PopupMenuButton<OfficeUser>(
            tooltip: 'Assign to team member',
            icon: const Icon(Icons.person_add_alt_1, size: 21, color: AppColors.brandBlue),
            onSelected: (u) => _assign(context, u),
            itemBuilder: (_) => [
              for (final u in team)
                CheckedPopupMenuItem(value: u, checked: u.email == r.assignedTo, child: Text('${u.name}${u.isAdmin ? ' (Admin)' : ''}')),
            ],
          ),
        if (canAct)
          PopupMenuButton<String>(
            tooltip: 'Change status',
            icon: const Icon(Icons.swap_horiz, size: 22, color: AppColors.brandGreen),
            onSelected: (v) => _status(context, v, ReqStatus.label(v)),
            itemBuilder: (_) => [
              for (final s in _statuses)
                PopupMenuItem(
                  value: s.$1,
                  enabled: s.$1 != r.status,
                  child: Row(children: [Icon(s.$3, size: 18), const SizedBox(width: 10), Text(s.$2)]),
                ),
            ],
          ),
      ],
    );
  }
}
