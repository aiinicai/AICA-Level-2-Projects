import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/links.dart';
import '../../app/theme.dart';
import '../../backend/session.dart';
import '../../data/account_models.dart';
import '../../widgets/brand.dart';
import '../../widgets/common.dart';
import 'requests_screens.dart';

/// Spec 7 #11: summary, service, details, attachment, approved replies,
/// status timeline, follow-up.
class RequestDetailScreen extends StatelessWidget {
  const RequestDetailScreen({super.key, required this.requestId});
  final String requestId;

  @override
  Widget build(BuildContext context) {
    final b = Session.instance.backend!;
    return InnerScaffold(
      title: 'Request Details',
      body: StreamBuilder<ClientRequest?>(
        stream: b.watchRequest(requestId),
        builder: (context, snap) {
          final r = snap.data;
          if (r == null) {
            return snap.connectionState == ConnectionState.waiting
                ? const Center(child: CircularProgressIndicator())
                : const EmptyState(icon: Icons.search_off, title: 'Request not found');
          }
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
            children: [
              AppCard(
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
                        RequestStatusBadge(r.status),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Text(
                      r.subject,
                      style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '${r.serviceTitle} · ${dateLabel(r.createdAt)}',
                      style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
                    ),
                  ],
                ),
              ),
              const SectionHeader(title: 'Status'),
              if (r.officeNote != null) ...[
                AppCard(
                  color: const Color(0xFFFDF1E7),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Icon(Icons.info_outline, size: 20, color: Color(0xFFB4520C)),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              tr('Message from our office'),
                              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: Color(0xFFB4520C)),
                            ),
                            const SizedBox(height: 4),
                            Text(r.officeNote!, style: const TextStyle(fontSize: 14, height: 1.45, color: AppColors.textPrimary)),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
              ],
              _Timeline(request: r),
              const SectionHeader(title: 'Your message'),
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(r.message, style: const TextStyle(fontSize: 14, height: 1.5, color: AppColors.textPrimary)),
                    if (r.preferredContact.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      Text(
                        '${tr('Preferred contact')}: ${tr(_cap(r.preferredContact))}',
                        style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
                      ),
                    ],
                  ],
                ),
              ),
              if (r.files.isNotEmpty) ...[
                SectionHeader(title: r.files.length == 1 ? 'Attachment' : 'Attachments'),
                for (final f in r.files)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: AppCard(
                      padding: const EdgeInsets.all(12),
                      child: Row(
                        children: [
                          const IconTile(icon: Icons.insert_drive_file_outlined, size: 38),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              f.fileName,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontWeight: FontWeight.w600),
                            ),
                          ),
                          // Virus scanning is not wired yet (spec 13): show "Uploaded".
                          StatusBadge(label: 'Uploaded', accent: Accent.green),
                        ],
                      ),
                    ),
                  ),
              ],
              const SectionHeader(title: 'Conversation'),
              _Conversation(request: r),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: () => _writeFollowUp(context, r),
                icon: const Icon(Icons.edit_note, size: 22),
                label: Text(tr(r.status.step >= 3 ? 'Reopen with a message' : 'Send a message on this request')),
              ),
              const SizedBox(height: 10),
              OutlinedButton.icon(
                onPressed: () => openWhatsApp(context, topic: r.displayId),
                icon: const Icon(Icons.chat_outlined, size: 20),
                label: Text(tr('Follow up on WhatsApp')),
              ),
            ],
          );
        },
      ),
    );
  }

  static Future<void> _writeFollowUp(BuildContext context, ClientRequest r) async {
    final ctl = TextEditingController();
    final text = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      builder: (c) => Padding(
        padding: EdgeInsets.fromLTRB(16, 16, 16, 16 + MediaQuery.of(c).viewInsets.bottom),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('${tr('Message on')} ${r.displayId}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            Text(
              tr('Our team will see it on the same request and reply here.'),
              style: const TextStyle(fontSize: 13, color: AppColors.textSecondary),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: ctl,
              autofocus: true,
              maxLength: 2000,
              minLines: 3,
              maxLines: 6,
              decoration: InputDecoration(hintText: tr('Write your message')),
            ),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: () {
                if (ctl.text.trim().length >= 2) Navigator.pop(c, ctl.text.trim());
              },
              child: Text(tr('Send')),
            ),
          ],
        ),
      ),
    );
    if (text == null || !context.mounted) return;
    try {
      await Session.instance.backend!.sendFollowUp(r, text);
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(tr('Message sent. Our team will reply here.'))));
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(tr('Could not send. Please check the internet and try again.'))));
      }
    }
  }

  static String _cap(String s) => s.isEmpty ? s : (s == 'whatsapp' ? 'WhatsApp' : s[0].toUpperCase() + s.substring(1));
}

class _Timeline extends StatelessWidget {
  const _Timeline({required this.request});
  final ClientRequest request;

  RequestStatus get status => request.status;

  int get _top => status.step;

  @override
  Widget build(BuildContext context) {
    final steps = [
      'Submitted',
      'Assigned',
      switch (status.value) {
        'awaiting_document' => 'Awaiting Document',
        'approved_reply_sent' => 'Answered',
        _ => 'In Progress',
      },
      'Closed',
    ];
    return AppCard(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 6),
      child: Column(
        children: [
          for (var i = 0; i < steps.length; i++)
            _row(steps[i], done: i <= _top, current: i == _top, last: i == steps.length - 1, at: i <= _top ? request.reachedAt(i) : null),
        ],
      ),
    );
  }

  Widget _row(String label, {required bool done, required bool current, required bool last, DateTime? at}) {
    final color = done ? AppColors.brandGreen : AppColors.cardStroke;
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Column(
            children: [
              Container(
                width: 20,
                height: 20,
                decoration: BoxDecoration(
                  color: done ? color : Colors.white,
                  shape: BoxShape.circle,
                  border: Border.all(color: done ? color : const Color(0xFFCCD3DD), width: 2),
                ),
                child: done ? const Icon(Icons.check, size: 13, color: Colors.white) : null,
              ),
              if (!last) Expanded(child: Container(width: 2, color: done ? color : const Color(0xFFE3E7ED))),
            ],
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      tr(label),
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: current ? FontWeight.w700 : FontWeight.w500,
                        color: done ? AppColors.textPrimary : AppColors.textCaption,
                      ),
                    ),
                  ),
                  if (at != null) Text(dateTimeLabel(at), style: const TextStyle(fontSize: 11.5, color: AppColors.textCaption)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Office replies and the client's follow-up messages, oldest first.
class _Conversation extends StatelessWidget {
  const _Conversation({required this.request});
  final ClientRequest request;

  @override
  Widget build(BuildContext context) {
    final b = Session.instance.backend!;
    return StreamBuilder<List<RequestReply>>(
      stream: b.replies(request.id),
      builder: (context, rs) => StreamBuilder<List<RequestReply>>(
        stream: b.clientMessages(request.id),
        builder: (context, ms) {
          final all = [...?rs.data, ...?ms.data]..sort((x, y) => x.createdAt.compareTo(y.createdAt));
          if (all.isEmpty) {
            return AppCard(
              color: AppColors.brandBlueSoft,
              child: Text(
                tr('No reply yet. Our team will reply here, and you will get a notification.'),
                style: const TextStyle(fontSize: 13.5, height: 1.5, color: AppColors.textSecondary),
              ),
            );
          }
          return Column(children: [for (final m in all) _bubble(m)]);
        },
      ),
    );
  }

  Widget _bubble(RequestReply m) => Padding(
    padding: EdgeInsets.only(bottom: 10, left: m.fromClient ? 36 : 0, right: m.fromClient ? 0 : 36),
    child: AppCard(
      color: m.fromClient ? AppColors.brandBlueSoft : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(m.fromClient ? Icons.person_outline : Icons.support_agent, size: 18, color: AppColors.brandBlue),
              const SizedBox(width: 6),
              Expanded(
                child: m.fromClient
                    ? Text(
                        tr('You'),
                        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: AppColors.brandBlue),
                      )
                    : BrandText(
                        m.author,
                        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: AppColors.brandBlue),
                      ),
              ),
              Text(dateLabel(m.createdAt), style: const TextStyle(fontSize: 11.5, color: AppColors.textCaption)),
            ],
          ),
          const SizedBox(height: 8),
          Text(m.body, style: const TextStyle(fontSize: 14, height: 1.5)),
        ],
      ),
    ),
  );
}
