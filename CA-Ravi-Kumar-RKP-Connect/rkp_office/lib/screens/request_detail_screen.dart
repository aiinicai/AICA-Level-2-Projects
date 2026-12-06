import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../app/theme.dart';
import '../app/whatsapp.dart';
import '../data/models.dart';
import '../data/repo.dart';
import '../widgets/common.dart';
import '../widgets/whatsapp_logo.dart';
import '../widgets/toast.dart';

class RequestDetailScreen extends StatelessWidget {
  const RequestDetailScreen({super.key, required this.requestId});
  final String requestId;

  @override
  Widget build(BuildContext context) => StreamBuilder<OfficeUser?>(
    stream: Repo.instance.watchMe(),
    builder: (context, meSnap) => StreamBuilder<OfficeRequest?>(
      stream: Repo.instance.watchRequest(requestId),
      builder: (context, snap) {
        final me = meSnap.data;
        final r = snap.data;
        if (me == null || r == null) {
          return InnerScaffold(
            title: 'Request',
            body: (snap.connectionState == ConnectionState.waiting || meSnap.connectionState == ConnectionState.waiting)
                ? const Center(child: CircularProgressIndicator())
                : const EmptyState(
                    icon: Icons.search_off,
                    title: 'Request not found',
                    message: 'It may have been deleted or is not assigned to you.',
                  ),
          );
        }
        return InnerScaffold(
          title: r.displayId,
          actions: [
            if (me.isAdmin)
              IconButton(tooltip: 'Delete request', icon: const Icon(Icons.delete_outline), onPressed: () => _delete(context, r)),
          ],
          body: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 820),
              child: _Body(me: me, r: r),
            ),
          ),
        );
      },
    ),
  );

  Future<void> _delete(BuildContext context, OfficeRequest r) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('Delete ${r.displayId}?'),
        content: const Text(
          'This deletes the request for good: the client\'s message, replies, notifications, the attachment and its Drive copy. It cannot be undone.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
          TextButton(
            onPressed: () => Navigator.pop(c, true),
            style: TextButton.styleFrom(foregroundColor: const Color(0xFFC62828)),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    await Repo.instance.deleteRequest(r);
    if (context.mounted) {
      Navigator.of(context).pop();
      showToast(context, '${r.displayId} deleted');
    }
  }
}

class _Body extends StatefulWidget {
  const _Body({required this.me, required this.r});
  final OfficeUser me;
  final OfficeRequest r;
  @override
  State<_Body> createState() => _BodyState();
}

class _BodyState extends State<_Body> {
  final _reply = TextEditingController();
  final _note = TextEditingController();
  String _newStatus = 'under_review';
  bool _busy = false;

  OfficeUser get me => widget.me;
  OfficeRequest get r => widget.r;

  @override
  void dispose() {
    _reply.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() job, String done) async {
    setState(() => _busy = true);
    try {
      await job();
      if (mounted) showToast(context, done);
    } catch (e) {
      if (mounted) showToast(context, 'Could not save: $e');
    }
    if (mounted) setState(() => _busy = false);
  }

  String get _digits => r.waDigits;

  Future<void> _open(String url) => launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);

  /// After a reply is sent: if the client prefers WhatsApp, open WhatsApp
  /// (office phone or WhatsApp Web) with the reply typed in. One tap to send.
  Future<void> _whatsAppReply(String text) async {
    if (!r.prefersWhatsApp || _digits.isEmpty) return;
    final msg = 'Dear ${r.clientName},\n\nReply to your request ${r.displayId} (${r.subject}):\n\n$text\n\nR K Poddar & Associates';
    if (!mounted) return;
    await openWhatsApp(context, _digits, text: msg);
  }

  Future<void> _sendDirect() async {
    final text = _reply.text.trim();
    if (text.length < 2) return;
    if (!await _confirm('Send this reply to ${r.clientName}?', 'The client gets it in the app, as a notification and by email.')) return;
    await _run(() => Repo.instance.sendReply(r, text), 'Reply sent to ${r.clientName}');
    _reply.clear();
    await _whatsAppReply(text);
  }

  Future<void> _submitDraft() async {
    final text = _reply.text.trim();
    if (text.length < 2) return;
    await _run(() => Repo.instance.submitDraft(r, me, text), 'Sent to admin for approval');
    _reply.clear();
  }

  Future<bool> _confirm(String title, String body) async =>
      await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text(title),
          content: Text(body),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
            TextButton(onPressed: () => Navigator.pop(c, true), child: const Text('Send')),
          ],
        ),
      ) ==
      true;

  @override
  Widget build(BuildContext context) {
    final canAct = me.isAdmin || r.assignedTo == me.email;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 40),
      children: [
        _header(),
        const SectionHeader(title: 'Client'),
        _client(),
        if (me.isAdmin && r.appUserId.isNotEmpty) _tier(),
        const SectionHeader(title: 'Message'),
        AppCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(r.message, style: const TextStyle(fontSize: 14.5, height: 1.5, color: AppColors.textPrimary)),
              if (r.hasAttachment) ...[
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final f in r.files)
                      OutlinedButton.icon(
                        style: OutlinedButton.styleFrom(minimumSize: const Size(0, 44)),
                        onPressed: () async {
                          try {
                            await _open(await Repo.instance.fileUrl(f.$2));
                          } catch (_) {
                            if (r.driveFileUrl.isNotEmpty) await _open(r.driveFileUrl);
                          }
                        },
                        icon: const Icon(Icons.attach_file),
                        label: Text('${f.$1} (${sizeLabel(f.$3)})', overflow: TextOverflow.ellipsis),
                      ),
                    if (r.driveFileUrl.isNotEmpty)
                      TextButton.icon(
                        onPressed: () => _open(r.driveFileUrl),
                        icon: const Icon(Icons.folder_open_outlined),
                        label: const Text('Drive folder'),
                      ),
                  ],
                ),
                if (r.filesRemoved)
                  const Padding(
                    padding: EdgeInsets.only(top: 6),
                    child: Text(
                      'Files were removed after the retention period.',
                      style: TextStyle(fontSize: 12, color: AppColors.textCaption),
                    ),
                  ),
              ],
            ],
          ),
        ),
        if (me.isAdmin) ...[const SectionHeader(title: 'Assigned to'), _assign()],
        const SectionHeader(title: 'Conversation with the client'),
        _replies(),
        _drafts(),
        if (canAct) ...[
          SectionHeader(title: me.isAdmin ? 'Reply to the client' : 'Write a reply (admin approves before it is sent)'),
          _composer(),
          const SectionHeader(title: 'Change status'),
          _statusBox(),
        ],
        const SectionHeader(title: 'Timeline'),
        _timeline(),
      ],
    );
  }

  Widget _header() => AppCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                r.displayId,
                style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.brandBlue, letterSpacing: 0.3),
              ),
            ),
            if (r.awaitingApproval) ...[const StatusBadge(label: 'Approval pending', accent: Accent.orange), const SizedBox(width: 6)],
            StatusBadge(label: ReqStatus.label(r.status), accent: ReqStatus.accent(r.status)),
          ],
        ),
        const SizedBox(height: 10),
        Text(
          r.subject,
          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
        ),
        const SizedBox(height: 4),
        Text(
          '${r.serviceTitle} · ${dateTimeLabel(r.createdAt)} · Priority ${r.priority}',
          style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
        ),
      ],
    ),
  );

  Widget _client() => AppCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(r.clientName, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
        const SizedBox(height: 4),
        Text(
          '${r.clientPhone}${r.clientEmail.isNotEmpty ? ' · ${r.clientEmail}' : ''}',
          style: const TextStyle(color: AppColors.textSecondary),
        ),
        Text('Prefers: ${_cap(r.preferredContact)}', style: const TextStyle(fontSize: 12.5, color: AppColors.textCaption)),
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            _chip(Icons.call, 'Call', () => _open('tel:${r.clientPhone}')),
            GestureDetector(
              onLongPress: () => openWhatsApp(context, _digits, ask: true),
              onSecondaryTap: () => openWhatsApp(context, _digits, ask: true),
              child: ActionChip(
                avatar: const WhatsAppLogo(size: 18),
                label: const Text('WhatsApp'),
                onPressed: () => openWhatsApp(context, _digits),
              ),
            ),
            if (r.clientEmail.isNotEmpty)
              _chip(
                Icons.mail_outline,
                'Email',
                () => _open('mailto:${r.clientEmail}?subject=${Uri.encodeComponent('${r.displayId}: ${r.subject}')}'),
              ),
          ],
        ),
      ],
    ),
  );

  Widget _chip(IconData i, String label, VoidCallback onTap) => ActionChip(
    avatar: Icon(i, size: 18, color: AppColors.brandBlue),
    label: Text(label),
    onPressed: onTap,
  );

  Widget _assign() => StreamBuilder<List<OfficeUser>>(
    stream: Repo.instance.staff(),
    builder: (context, s) {
      final team = (s.data ?? const <OfficeUser>[]).where((u) => u.active).toList();
      final current = team.where((u) => u.email == r.assignedTo).firstOrNull;
      return AppCard(
        child: Row(
          children: [
            Expanded(
              child: DropdownButtonFormField<String>(
                initialValue: current?.email,
                isExpanded: true,
                hint: const Text('Not assigned yet'),
                items: [
                  for (final u in team)
                    DropdownMenuItem(
                      value: u.email,
                      child: Text('${u.name}${u.isAdmin ? ' (Admin)' : ''}', overflow: TextOverflow.ellipsis),
                    ),
                ],
                onChanged: _busy
                    ? null
                    : (v) {
                        final to = team.where((u) => u.email == v).firstOrNull;
                        if (to == null || to.email == r.assignedTo) return;
                        _run(() => Repo.instance.assign(r, to), 'Assigned to ${to.name}');
                      },
              ),
            ),
          ],
        ),
      );
    },
  );

  /// Existing client: higher limits, files in "Existing Clients" on Drive.
  Widget _tier() => StreamBuilder<bool>(
    stream: Repo.instance.isExistingClient(r.appUserId),
    builder: (context, s) {
      final on = s.data ?? false;
      return Padding(
        padding: const EdgeInsets.only(top: 10),
        child: AppCard(
          padding: const EdgeInsets.fromLTRB(14, 4, 8, 4),
          child: SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: on,
            title: const Text('Existing client', style: TextStyle(fontWeight: FontWeight.w600)),
            subtitle: Text(
              on ? 'Higher limits. New files go to Drive > Existing Clients.' : 'New user limits. Turn on for our existing clients.',
            ),
            onChanged: s.hasData
                ? (v) => _run(() => Repo.instance.setExistingClient(r.appUserId, v), v ? 'Marked as existing client' : 'Marked as new user')
                : null,
          ),
        ),
      );
    },
  );

  Widget _replies() => StreamBuilder<List<SentReply>>(
    stream: Repo.instance.replies(r.id),
    builder: (context, rs) => StreamBuilder<List<SentReply>>(
      stream: Repo.instance.clientMessages(r.id),
      builder: (context, ms) => _conversation([...?rs.data, ...?ms.data]..sort((a, b) => a.createdAt.compareTo(b.createdAt))),
    ),
  );

  Widget _conversation(List<SentReply> list) {
    if (list.isEmpty) {
      return const AppCard(
        color: AppColors.brandBlueSoft,
        child: Text('No reply sent yet.', style: TextStyle(color: AppColors.textSecondary)),
      );
    }
    return Column(
      children: [
        for (final x in list)
          Padding(
            padding: EdgeInsets.only(bottom: 10, left: x.fromClient ? 0 : 40, right: x.fromClient ? 40 : 0),
            child: AppCard(
              color: x.fromClient ? AppColors.brandOrangeSoft : AppColors.brandGreenSoft,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    x.fromClient ? 'Client: ${r.clientName}' : 'Our reply',
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textSecondary),
                  ),
                  const SizedBox(height: 4),
                  Text(x.body, style: const TextStyle(fontSize: 14, height: 1.5, color: AppColors.textPrimary)),
                  const SizedBox(height: 6),
                  Text(
                    '${dateTimeLabel(x.createdAt)}${x.approvedBy.isNotEmpty ? ' · sent by ${x.approvedBy}' : ''}',
                    style: const TextStyle(fontSize: 11.5, color: AppColors.textCaption),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }

  Widget _drafts() => StreamBuilder<List<ReplyDraft>>(
    stream: Repo.instance.drafts(r.id),
    builder: (context, s) {
      final list = (s.data ?? const <ReplyDraft>[]).where((d) => d.status != 'approved').toList();
      if (list.isEmpty) return const SizedBox.shrink();
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SectionHeader(title: 'Drafts'),
          for (final d in list) Padding(padding: const EdgeInsets.only(bottom: 10), child: _draftCard(d)),
        ],
      );
    },
  );

  Widget _draftCard(ReplyDraft d) {
    final pending = d.status == 'pending';
    return AppCard(
      color: pending ? AppColors.brandOrangeSoft : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  '${d.authorName} · ${dateTimeLabel(d.createdAt)}',
                  style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: AppColors.textSecondary),
                ),
              ),
              StatusBadge(label: pending ? 'Waiting for approval' : 'Needs changes', accent: Accent.orange),
            ],
          ),
          const SizedBox(height: 8),
          Text(d.body, style: const TextStyle(fontSize: 14, height: 1.5, color: AppColors.textPrimary)),
          if (d.rejectNote != null && d.rejectNote!.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text('Admin note: ${d.rejectNote}', style: const TextStyle(fontSize: 13, color: Color(0xFFB4520C))),
          ],
          if (pending && me.isAdmin) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                FilledButton.icon(
                  style: FilledButton.styleFrom(minimumSize: const Size(0, 44)),
                  onPressed: _busy ? null : () => _approve(d),
                  icon: const Icon(Icons.check),
                  label: const Text('Approve & send'),
                ),
                OutlinedButton(
                  style: OutlinedButton.styleFrom(minimumSize: const Size(0, 44)),
                  onPressed: _busy ? null : () => _reject(d),
                  child: const Text('Send back'),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  Future<void> _approve(ReplyDraft d) async {
    final c = TextEditingController(text: d.body);
    final text = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Approve and send'),
        content: SizedBox(
          width: 520,
          child: TextField(
            controller: c,
            maxLines: 10,
            minLines: 5,
            decoration: const InputDecoration(helperText: 'You can edit the reply before sending.'),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(ctx, c.text.trim()), child: const Text('Send to client')),
        ],
      ),
    );
    if (text == null || text.length < 2) return;
    await _run(() => Repo.instance.sendReply(r, text, draft: d), 'Reply sent to ${r.clientName}');
    await _whatsAppReply(text);
  }

  Future<void> _reject(ReplyDraft d) async {
    final c = TextEditingController();
    final note = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Send back for changes'),
        content: SizedBox(
          width: 480,
          child: TextField(
            controller: c,
            maxLines: 4,
            decoration: const InputDecoration(hintText: 'What should be changed?'),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(ctx, c.text), child: const Text('Send back')),
        ],
      ),
    );
    if (note == null) return;
    await _run(() => Repo.instance.rejectDraft(r, d, note), 'Sent back to ${d.authorName}');
  }

  Widget _composer() => AppCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          controller: _reply,
          minLines: 4,
          maxLines: 12,
          decoration: InputDecoration(
            hintText: me.isAdmin
                ? 'Type the reply for ${r.clientName}'
                : 'Type the reply. The admin checks it before it goes to the client.',
          ),
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: Text(
                r.prefersWhatsApp
                    ? 'Client prefers WhatsApp: WhatsApp opens after sending, with the reply typed in.'
                    : 'Client gets it in the app, as a notification and by email.',
                style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
              ),
            ),
            const SizedBox(width: 10),
            FilledButton.icon(
              style: FilledButton.styleFrom(minimumSize: const Size(0, 46)),
              onPressed: _busy ? null : (me.isAdmin ? _sendDirect : _submitDraft),
              icon: const Icon(Icons.send),
              label: Text(me.isAdmin ? 'Send reply' : 'Submit for approval'),
            ),
          ],
        ),
      ],
    ),
  );

  Widget _statusBox() => AppCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        DropdownButtonFormField<String>(
          initialValue: _newStatus,
          items: const [
            DropdownMenuItem(value: 'under_review', child: Text('Under Review (timeline only)')),
            DropdownMenuItem(value: 'awaiting_document', child: Text('Awaiting Document (client is notified)')),
            DropdownMenuItem(value: 'closed', child: Text('Closed (client is notified)')),
          ],
          onChanged: (v) => setState(() => _newStatus = v ?? _newStatus),
        ),
        const SizedBox(height: 10),
        TextField(
          controller: _note,
          maxLines: 3,
          minLines: 1,
          decoration: const InputDecoration(hintText: 'Note for the client (optional), e.g. which documents to send'),
        ),
        const SizedBox(height: 10),
        Align(
          alignment: Alignment.centerRight,
          child: FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(0, 46)),
            onPressed: _busy
                ? null
                : () async {
                    await _run(() => Repo.instance.setStatus(r, _newStatus, _note.text), 'Status: ${ReqStatus.label(_newStatus)}');
                    _note.clear();
                  },
            child: const Text('Update status'),
          ),
        ),
      ],
    ),
  );

  Widget _timeline() => AppCard(
    child: r.history.isEmpty
        ? Text('Received ${dateTimeLabel(r.createdAt)}', style: const TextStyle(color: AppColors.textSecondary))
        : Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final e in r.history.reversed)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 5),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.circle, size: 10, color: ReqStatus.accent(e.status).color),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(ReqStatus.label(e.status), style: const TextStyle(fontWeight: FontWeight.w600)),
                            Text(
                              '${dateTimeLabel(e.at)}${(e.by ?? '').isNotEmpty ? ' · ${e.by}' : ''}',
                              style: const TextStyle(fontSize: 12, color: AppColors.textCaption),
                            ),
                            if ((e.note ?? '').isNotEmpty) Text('Note to client: ${e.note}', style: const TextStyle(fontSize: 13)),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
  );

  static String _cap(String s) => s.isEmpty ? '-' : (s.toLowerCase() == 'whatsapp' ? 'WhatsApp' : s[0].toUpperCase() + s.substring(1));
}
