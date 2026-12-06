import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/theme.dart';
import '../../backend/session.dart';
import '../../data/account_models.dart';
import '../../widgets/common.dart';
import 'request_detail_screen.dart';

String dateLabel(DateTime d) => '${d.day} ${monthYear(d)}';

/// "29 Nov, 12:07 PM" in phone local time.
String dateTimeLabel(DateTime d) {
  final l = d.toLocal();
  const months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ];
  final h = l.hour % 12 == 0 ? 12 : l.hour % 12;
  return '${l.day} ${months[l.month - 1]}, $h:${l.minute.toString().padLeft(2, '0')} ${l.hour < 12 ? 'AM' : 'PM'}';
}

/// Status badge with the client-facing label (spec 9).
class RequestStatusBadge extends StatelessWidget {
  const RequestStatusBadge(this.status, {super.key});
  final RequestStatus status;
  @override
  Widget build(BuildContext context) => StatusBadge(
    label: status.label,
    accent: status.accent,
    grey: status.grey,
  );
}

/// One row in My Requests: title, ID, date, status, chevron.
class RequestListItem extends StatelessWidget {
  const RequestListItem({super.key, required this.request});
  final ClientRequest request;

  @override
  Widget build(BuildContext context) {
    final r = request;
    return AppCard(
      padding: const EdgeInsets.fromLTRB(14, 12, 6, 12),
      onTap: () => Navigator.of(context).push(
        MaterialPageRoute(builder: (_) => RequestDetailScreen(requestId: r.id)),
      ),
      child: Row(
        children: [
          const IconTile(icon: Icons.description_outlined, size: 40),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  r.subject.isEmpty ? r.serviceTitle : r.subject,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 14.5,
                    fontWeight: FontWeight.w600,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  '${r.displayId} · ${dateLabel(r.createdAt)}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 12,
                    color: AppColors.textCaption,
                  ),
                ),
                const SizedBox(height: 6),
                RequestStatusBadge(r.status),
              ],
            ),
          ),
          const Icon(Icons.chevron_right, color: AppColors.textCaption),
        ],
      ),
    );
  }
}

/// Spec 7 #10: My Requests tab. Filter by status, pull to refresh, empty state.
class MyRequestsTab extends StatefulWidget {
  const MyRequestsTab({super.key, this.onNewRequest});
  final VoidCallback? onNewRequest;

  @override
  State<MyRequestsTab> createState() => _MyRequestsTabState();
}

class _MyRequestsTabState extends State<MyRequestsTab> {
  RequestStatus? _filter;
  late Stream<List<ClientRequest>> _stream = Session.instance.backend!
      .myRequests();

  @override
  Widget build(BuildContext context) {
    return StreamBuilder<List<ClientRequest>>(
      stream: _stream,
      builder: (context, snap) {
        final all = snap.data ?? const <ClientRequest>[];
        final list = _filter == null
            ? all
            : all.where((r) => r.status.value == _filter!.value).toList();
        return RefreshIndicator(
          onRefresh: () async =>
              setState(() => _stream = Session.instance.backend!.myRequests()),
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              Row(
                children: [
                  const Expanded(child: TabTitle('My Requests')),
                  Padding(
                    padding: const EdgeInsets.only(right: 12, top: 4),
                    child: TextButton.icon(
                      onPressed: widget.onNewRequest,
                      icon: const Icon(Icons.add, size: 20),
                      label: Text(tr('New')),
                    ),
                  ),
                ],
              ),
              SizedBox(
                height: 40,
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  children: [
                    _chip(null, 'All'),
                    for (final s in RequestStatus.filters) _chip(s, s.label),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              if (snap.connectionState == ConnectionState.waiting &&
                  all.isEmpty)
                const Padding(
                  padding: EdgeInsets.all(40),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (snap.hasError && all.isEmpty)
                const EmptyState(
                  icon: Icons.wifi_off,
                  title: 'Could not load your requests',
                  message:
                      'Please check your internet and pull down to try again.',
                )
              else if (list.isEmpty)
                EmptyState(
                  icon: Icons.inbox_outlined,
                  title: _filter == null
                      ? 'No requests yet'
                      : 'No requests with this status',
                  message: _filter == null
                      ? 'Tap New to ask our team for help with any service.'
                      : null,
                )
              else
                for (final r in list)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
                    child: RequestListItem(request: r),
                  ),
            ],
          ),
        );
      },
    );
  }

  Widget _chip(RequestStatus? s, String label) => Padding(
    padding: const EdgeInsets.only(right: 8),
    child: ChoiceChip(
      label: Text(tr(label)),
      selected: _filter?.value == s?.value,
      onSelected: (_) => setState(() => _filter = s),
    ),
  );
}

/// Notification center (spec 7 #12).
class NotificationsScreen extends StatelessWidget {
  const NotificationsScreen({super.key});

  static Future<void> open(BuildContext context) =>
      Navigator.of(context)
          .push(MaterialPageRoute(builder: (_) => const NotificationsScreen()));

  @override
  Widget build(BuildContext context) {
    final b = Session.instance.backend!;
    return StreamBuilder<List<AppNotification>>(
      stream: b.notifications(),
      builder: (context, snap) {
        final list = snap.data ?? const <AppNotification>[];
        final unread = [
          for (final n in list)
            if (!n.isRead) n.id,
        ];
        return InnerScaffold(
          title: 'Notifications',
          actions: [
            if (unread.isNotEmpty)
              TextButton(
                onPressed: () => b.markAllNotificationsRead(unread),
                child: Text(tr('Mark all read')),
              ),
          ],
          body: list.isEmpty
              ? (snap.connectionState == ConnectionState.waiting
                    ? const Center(child: CircularProgressIndicator())
                    : const EmptyState(
                        icon: Icons.notifications_none,
                        title: 'No notifications yet',
                        message: 'Updates on your requests and shared tasks will appear here.',
                      ))
              : ListView.separated(
                  padding: const EdgeInsets.all(16),
                  itemCount: list.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 10),
                  itemBuilder: (context, i) =>
                      NotificationItem(notification: list[i]),
                ),
        );
      },
    );
  }
}

class NotificationItem extends StatelessWidget {
  const NotificationItem({super.key, required this.notification});
  final AppNotification notification;

  IconData get _icon => switch (notification.type) {
    'reply_sent' => Icons.mark_chat_read_outlined,
    'document_requested' => Icons.upload_file_outlined,
    'request_assigned' => Icons.assignment_ind_outlined,
    'request_closed' => Icons.task_alt,
    'task_update' => Icons.assignment_outlined,
    'document_shared' => Icons.folder_shared_outlined,
    'link_approved' => Icons.verified_user_outlined,
    _ => Icons.notifications_none,
  };

  @override
  Widget build(BuildContext context) {
    final n = notification;
    return AppCard(
      color: n.isRead ? null : AppColors.brandBlueSoft.withValues(alpha: 0.5),
      padding: const EdgeInsets.all(14),
      onTap: () {
        if (!n.isRead) Session.instance.backend?.markNotificationRead(n.id);
        if (n.requestId != null) {
          Navigator.of(context).push(
            MaterialPageRoute(
              builder: (_) => RequestDetailScreen(requestId: n.requestId!),
            ),
          );
        }
      },
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          IconTile(icon: _icon, size: 38),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  n.title,
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: n.isRead ? FontWeight.w500 : FontWeight.w700,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  n.body,
                  style: const TextStyle(
                    fontSize: 13,
                    height: 1.4,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  dateLabel(n.createdAt),
                  style: const TextStyle(
                    fontSize: 11.5,
                    color: AppColors.textCaption,
                  ),
                ),
              ],
            ),
          ),
          if (!n.isRead)
            Container(
              width: 8,
              height: 8,
              margin: const EdgeInsets.only(top: 6, left: 6),
              decoration: const BoxDecoration(
                color: AppColors.brandOrange,
                shape: BoxShape.circle,
              ),
            ),
        ],
      ),
    );
  }
}

/// Bell icon with unread badge for the verified top bar.
class NotificationBell extends StatelessWidget {
  const NotificationBell({super.key});

  @override
  Widget build(BuildContext context) {
    return StreamBuilder<List<AppNotification>>(
      stream: Session.instance.backend!.notifications(),
      builder: (context, snap) {
        final unread = (snap.data ?? const []).where((n) => !n.isRead).length;
        return IconButton(
          tooltip: tr('Notifications'),
          onPressed: () => NotificationsScreen.open(context),
          icon: Badge(
            isLabelVisible: unread > 0,
            label: Text('$unread'),
            backgroundColor: AppColors.brandOrange,
            child: const Icon(
              Icons.notifications_none,
              color: AppColors.brandBlue,
            ),
          ),
        );
      },
    );
  }
}
