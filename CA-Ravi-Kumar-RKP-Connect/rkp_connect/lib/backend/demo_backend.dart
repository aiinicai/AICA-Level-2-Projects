import 'dart:async';
import 'dart:typed_data';

import '../data/account_models.dart';
import '../data/limits.dart';
import 'backend.dart';

/// In-memory backend for tests and screenshots. OTP is always 123456.
class DemoBackend implements Backend {
  DemoBackend({
    bool signedIn = false,
    String name = 'Amit Kumar',
    bool seed = false,
  }) {
    if (signedIn) {
      _uid = 'demo-uid';
      _user = AppUser(
        uid: 'demo-uid',
        phone: '+919876543210',
        name: name,
        createdAt: DateTime(2026, 11, 2),
      );
    }
    if (seed) _seed();
  }

  static const demoOtp = '123456';

  String? _uid;
  AppUser? _user;
  String _pendingPhone = '';
  final _requests = <ClientRequest>[];
  final _notifications = <AppNotification>[];
  final _replies = <String, List<RequestReply>>{};
  final _auth = StreamController<String?>.broadcast();
  final _changes = StreamController<void>.broadcast();

  void _seed() {
    _requests.addAll([
      ClientRequest(
        id: 'a1b2c3d4',
        requestId: 'REQ-2026-0014',
        serviceId: 'gst',
        serviceTitle: 'GST Compliance',
        subject: 'GSTR-3B for October',
        message: 'Please file my GSTR-3B for October. Sales and purchase register attached.',
        preferredContact: 'WhatsApp',
        statusValue: 'approved_reply_sent',
        createdAt: DateTime(2026, 11, 18, 11, 20),
        attachment: const RequestAttachment(
          fileName: 'sales_oct.xlsx',
          sizeBytes: 48200,
        ),
      ),
      ClientRequest(
        id: 'e5f6g7h8',
        requestId: 'REQ-2026-0021',
        serviceId: 'income_tax',
        serviceTitle: 'Income Tax',
        subject: 'Revised return',
        message: 'I need to revise my ITR because of a missed FD interest.',
        statusValue: 'awaiting_document',
        createdAt: DateTime(2026, 11, 24, 16, 5),
        history: [
          StatusEvent(status: 'new', at: DateTime(2026, 11, 24, 16, 5)),
          StatusEvent(status: 'assigned', at: DateTime(2026, 11, 24, 17, 30)),
          StatusEvent(
            status: 'awaiting_document',
            at: DateTime(2026, 11, 25, 11, 0),
            note: 'Please share your Form 16 and the FD interest certificate.',
          ),
        ],
      ),
      ClientRequest(
        id: 'i9j0k1l2',
        serviceId: 'tds',
        serviceTitle: 'TDS / TCS',
        subject: 'TDS on rent',
        message: 'How much TDS do I deduct on shop rent?',
        createdAt: DateTime(2026, 11, 27, 10, 40),
      ),
    ]);
    _replies['a1b2c3d4'] = [
      RequestReply(
        body: 'Your GSTR-3B for October has been filed. The acknowledgement is sent to your email.',
        createdAt: DateTime(2026, 11, 19, 15, 0),
      ),
    ];
    _notifications.addAll([
      AppNotification(
        id: 'n1',
        type: 'reply_sent',
        title: 'Reply received',
        body: 'Our team has replied to your GST Compliance request.',
        requestId: 'a1b2c3d4',
        createdAt: DateTime(2026, 11, 19, 15, 0),
      ),
      AppNotification(
        id: 'n2',
        type: 'request_submitted',
        title: 'Request submitted',
        body: 'We have received your TDS / TCS request.',
        requestId: 'i9j0k1l2',
        isRead: true,
        createdAt: DateTime(2026, 11, 27, 10, 40),
      ),
    ]);
  }

  Stream<T> _live<T>(T Function() read) async* {
    yield read();
    await for (final _ in _changes.stream) {
      yield read();
    }
  }

  @override
  String? get currentUid => _uid;

  @override
  Stream<String?> authChanges() => _auth.stream;

  /// Tests: Gmail returned by [signInWithGoogle]; null = cancelled.
  String? demoGmail = 'client@gmail.com';
  String? _gmail;

  @override
  String? get googleEmail => _gmail;

  @override
  Future<String?> signInWithGoogle() async {
    if (demoGmail == null)
      throw const BackendError('Google sign in was cancelled.');
    _gmail = demoGmail;
    return _uid != null ? null : _gmail;
  }

  @override
  Future<String> linkGoogle() async => _gmail = demoGmail ?? '';

  @override
  Future<OtpStart> sendOtp(String phoneE164, {int? resendToken}) async {
    _pendingPhone = phoneE164;
    return const OtpCodeSent('demo-verification');
  }

  @override
  Future<void> verifyOtp(String verificationId, String code) async {
    if (code != demoOtp)
      throw const BackendError(
        'The OTP is not correct. Please check and try again.',
      );
    _uid = 'demo-uid';
    _user ??= AppUser(
      uid: 'demo-uid',
      phone: _pendingPhone,
      createdAt: DateTime.now(),
    );
    _auth.add(_uid);
  }

  @override
  Future<void> signOut() async {
    _uid = null;
    _auth.add(null);
  }

  @override
  Future<AppUser> loadOrCreateUser() async {
    if (_uid == null)
      throw const BackendError('Please verify your mobile number first.');
    return _user!;
  }

  @override
  Stream<AppUser?> watchUser() => _live(() => _uid == null ? null : _user);

  @override
  Future<void> updateProfile({
    required String name,
    required String email,
    bool? notificationsEnabled,
  }) async {
    _user = _user?.copyWith(
      name: name.trim(),
      email: email.trim(),
      notificationsEnabled: notificationsEnabled,
    );
    _changes.add(null);
  }

  /// Demo only: accepts the photo but keeps no URL (no network in tests).
  @override
  Future<String> uploadProfilePhoto(
    Uint8List bytes,
    String contentType,
  ) async => '';

  @override
  Future<ClientRequest> submitRequest(
    RequestDraft draft, {
    void Function(double progress)? onProgress,
  }) async {
    onProgress?.call(1);
    final r = ClientRequest(
      id: 'demo${_requests.length + 1}xyz',
      serviceId: draft.serviceId,
      serviceTitle: draft.serviceTitle,
      subject: draft.subject,
      message: draft.message,
      preferredContact: draft.preferredContact,
      createdAt: DateTime.now(),
      attachments: [
        for (final f in draft.files)
          RequestAttachment(fileName: f.name, sizeBytes: f.sizeBytes),
      ],
    );
    _requests.insert(0, r);
    _changes.add(null);
    return r;
  }

  @override
  Future<LimitStatus> myLimits() async => const LimitStatus(
    existingClient: false,
    limits: TierLimits.normal,
    dayCount: 1,
    monthCount: 2,
  );

  @override
  Stream<List<ClientRequest>> myRequests() => _live(() => List.of(_requests));

  @override
  Stream<ClientRequest?> watchRequest(String id) =>
      _live(() => _requests.where((r) => r.id == id).firstOrNull);

  @override
  Stream<List<RequestReply>> replies(String requestId) =>
      _live(() => _replies[requestId] ?? const []);

  final _clientMsgs = <String, List<RequestReply>>{};

  @override
  Stream<List<RequestReply>> clientMessages(String requestId) =>
      _live(() => _clientMsgs[requestId] ?? const []);

  @override
  Future<void> sendFollowUp(ClientRequest r, String text) async {
    (_clientMsgs[r.id] ??= []).add(
      RequestReply(
        body: text.trim(),
        createdAt: DateTime.now(),
        author: 'You',
        fromClient: true,
      ),
    );
    _changes.add(null);
  }

  @override
  Stream<List<AppNotification>> notifications() =>
      _live(() => List.of(_notifications));

  @override
  Future<void> markNotificationRead(String id) =>
      markAllNotificationsRead([id]);

  @override
  Future<void> markAllNotificationsRead(List<String> ids) async {
    for (var i = 0; i < _notifications.length; i++) {
      final n = _notifications[i];
      if (ids.contains(n.id)) {
        _notifications[i] = AppNotification(
          id: n.id,
          type: n.type,
          title: n.title,
          body: n.body,
          requestId: n.requestId,
          createdAt: n.createdAt,
          isRead: true,
        );
      }
    }
    _changes.add(null);
  }

  @override
  Future<void> registerDevice(
    String token, {
    required String platform,
    required String appVersion,
  }) async {}

  ClientLinks demoLinks = const ClientLinks();
  LinkRequestInfo? _linkRequest;

  @override
  Stream<ClientLinks> myLinks() => _live(() => demoLinks);

  @override
  Stream<LinkRequestInfo?> myLinkRequest() => _live(() => _linkRequest);

  @override
  Future<void> sendLinkRequest({
    required String name,
    required String pan,
    required String note,
  }) async {
    _linkRequest = LinkRequestInfo(
      status: 'pending',
      createdAt: DateTime.now(),
    );
    _changes.add(null);
  }

  /// Tests: client portal data per client id.
  final demoPortalTasks = <String, List<PortalTask>>{};
  final demoPortalDocs = <String, List<PortalDoc>>{};
  final demoPortalFolders = <String, List<PortalFolder>>{};
  final demoTaskUploads = <String, List<PortalTaskUpload>>{};

  @override
  Stream<List<PortalTask>> portalTasks(String clientId) =>
      _live(() => List.of(demoPortalTasks[clientId] ?? const <PortalTask>[]));

  @override
  Stream<List<PortalDoc>> portalDocs(String clientId) =>
      _live(() => List.of(demoPortalDocs[clientId] ?? const <PortalDoc>[]));

  @override
  Stream<List<PortalFolder>> portalFolders(String clientId) => _live(
    () => List.of(demoPortalFolders[clientId] ?? const <PortalFolder>[]),
  );

  @override
  Stream<List<PortalTaskUpload>> portalTaskUploads(
    String clientId,
    String taskId,
  ) => _live(
    () => (demoTaskUploads['$clientId:$taskId'] ?? const <PortalTaskUpload>[])
        .toList(),
  );

  @override
  Future<void> uploadPortalTaskDocument(
    String clientId,
    PortalTask task,
    PickedAttachment file, {
    void Function(double progress)? onProgress,
  }) async {}

  @override
  Future<String> portalTaskUploadUrl(PortalTaskUpload file) async => '';

  @override
  Future<String> portalDocUrl(PortalDoc d) async => '';
}
