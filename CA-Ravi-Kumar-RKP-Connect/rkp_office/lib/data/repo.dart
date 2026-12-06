import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_storage/firebase_storage.dart';
import 'package:flutter/foundation.dart';

import '../app/config.dart';
import 'models.dart';

/// Everything RKP Desk reads and writes. Firestore rules allow these writes
/// only for active office users (admin-only ones for admins). Push messages,
/// reply emails and full deletes are done by the office script, which picks
/// up small jobs from `push_queue` every minute.
class Repo {
  Repo._();
  static final instance = Repo._();

  final _db = FirebaseFirestore.instance;
  final _auth = FirebaseAuth.instance;

  CollectionReference<Map<String, dynamic>> get _requests =>
      _db.collection('client_queries');
  CollectionReference<Map<String, dynamic>> get _users =>
      _db.collection('office_users');

  String get myEmail => (_auth.currentUser?.email ?? '').toLowerCase();

  // ---- Sign in ----

  Stream<User?> authChanges() => _auth.authStateChanges();

  Future<void> signInWithGoogle() async {
    final provider = GoogleAuthProvider()
      ..setCustomParameters({'prompt': 'select_account'});
    if (kIsWeb) {
      await _auth.signInWithPopup(provider);
    } else {
      await _auth.signInWithProvider(provider);
    }
  }

  Future<void> signOut() => _auth.signOut();

  Stream<OfficeUser?> watchMe() {
    final email = myEmail;
    if (email.isEmpty) return Stream.value(null);
    final users = _serverFirst(
      _users.doc(email).snapshots(includeMetadataChanges: true),
    ).map((s) => s.exists ? OfficeUser.fromDoc(s) : null);
    return _withRole(users)
        .distinct((a, b) => a?.signature == b?.signature)
        .handleError((_) => null);
  }

  /// Adds the permissions of the user's role (follows role changes live).
  /// Admins need none. If the role cannot be read, no extra permissions.
  Stream<OfficeUser?> _withRole(Stream<OfficeUser?> users) {
    late StreamController<OfficeUser?> out;
    StreamSubscription<OfficeUser?>? outer;
    StreamSubscription<DocumentSnapshot<Map<String, dynamic>>>? inner;
    out = StreamController<OfficeUser?>(
      onListen: () {
        outer = users.listen(
          (u) {
            inner?.cancel();
            inner = null;
            if (u == null || u.isAdmin || !u.active) {
              out.add(u);
              return;
            }
            inner = _roles
                .doc(u.roleId)
                .snapshots()
                .listen(
                  (r) => out.add(
                    u.withPerms(
                      r.exists ? UserRole(r.id, r.data()!).perms : const {},
                    ),
                  ),
                  onError: (_) => out.add(u),
                );
          },
          onError: out.addError,
          onDone: out.close,
        );
      },
      onCancel: () async {
        await inner?.cancel();
        await outer?.cancel();
      },
    );
    return out.stream;
  }

  CollectionReference<Map<String, dynamic>> get _roles =>
      _db.collection('roles');

  // ---- User Roles (Admin) ----

  Stream<List<UserRole>> roles() => _roles.snapshots().map((s) {
    final list = [for (final d in s.docs) UserRole(d.id, d.data())];
    const order = ['manager', 'staff', 'articled'];
    int rank(UserRole r) => order.contains(r.id) ? order.indexOf(r.id) : 9;
    return list..sort(
      (a, b) => rank(a) != rank(b)
          ? rank(a).compareTo(rank(b))
          : a.name.toLowerCase().compareTo(b.name.toLowerCase()),
    );
  });

  /// Makes Manager, Staff and Articled Assistant if there are no roles yet.
  Future<void> ensureDefaultRoles() async {
    final have = await _roles.limit(1).get();
    if (have.docs.isNotEmpty) return;
    final b = _db.batch();
    defaultRoles.forEach(
      (id, v) => b.set(_roles.doc(id), {
        'name': v.$1,
        'perms': v.$2,
        'updatedAt': FieldValue.serverTimestamp(),
        'updatedBy': myEmail,
      }),
    );
    await b.commit();
  }

  Future<String> saveRole(
    String? id,
    String name,
    Map<String, String> perms,
  ) async {
    final ref = id == null ? _roles.doc() : _roles.doc(id);
    await ref.set({
      'name': name.trim(),
      'perms': perms,
      'updatedAt': FieldValue.serverTimestamp(),
      'updatedBy': myEmail,
    });
    return ref.id;
  }

  /// A role still given to someone cannot be deleted (they fall back to no
  /// extra permissions otherwise).
  Future<void> deleteRole(String id) => _roles.doc(id).delete();

  /// Skips cached snapshots until the server has answered once, so a stale
  /// cached copy never decides the role. Falls back to the cache when the
  /// server does not answer within 8 seconds (offline).
  static Stream<DocumentSnapshot<Map<String, dynamic>>> _serverFirst(
    Stream<DocumentSnapshot<Map<String, dynamic>>> src,
  ) async* {
    var server = false;
    DocumentSnapshot<Map<String, dynamic>>? cached;
    final started = DateTime.now();
    await for (final s in src) {
      if (!server && s.metadata.isFromCache) {
        cached = s;
        if (DateTime.now().difference(started) < const Duration(seconds: 8))
          continue;
      }
      server = server || !s.metadata.isFromCache;
      yield s;
    }
    if (!server && cached != null) yield cached;
  }

  // ---- Requests ----

  /// Admins see every request; staff only the ones assigned to them.
  Stream<List<OfficeRequest>> requests(OfficeUser me) {
    final Query<Map<String, dynamic>> q = me.isAdmin
        ? _requests.orderBy('createdAt', descending: true).limit(300)
        : _requests.where('assignedTo', isEqualTo: me.email).limit(300);
    return q.snapshots().map((s) {
      final list =
          [for (final d in s.docs) OfficeRequest(d.id, d.data())]
              .where((r) => !r.deleteRequested)
              .toList()
            ..sort((a, b) => b.createdAt.compareTo(a.createdAt));
      return list;
    });
  }

  /// Replies written by staff and waiting for an admin.
  Stream<int> approvalCount() => _requests
      .where('replyApprovalStatus', isEqualTo: 'pending')
      .snapshots()
      .map((s) => s.size);

  Stream<OfficeRequest?> watchRequest(String id) => _requests
      .doc(id)
      .snapshots()
      .map((s) => s.exists ? OfficeRequest(s.id, s.data()!) : null);

  Stream<List<SentReply>> replies(String id) =>
      _requests.doc(id).collection('replies').snapshots().map((s) {
        final list = [for (final d in s.docs) SentReply(d.data())]
          ..sort((a, b) => a.createdAt.compareTo(b.createdAt));
        return list;
      });

  Stream<List<SentReply>> clientMessages(String id) =>
      _requests.doc(id).collection('client_messages').snapshots().map((s) {
        final list = [
          for (final d in s.docs) SentReply(d.data(), fromClient: true),
        ]..sort((a, b) => a.createdAt.compareTo(b.createdAt));
        return list;
      });

  Stream<List<ReplyDraft>> drafts(String id) =>
      _requests.doc(id).collection('reply_drafts').snapshots().map((s) {
        final list = [for (final d in s.docs) ReplyDraft(d.id, d.data())]
          ..sort((a, b) => a.createdAt.compareTo(b.createdAt));
        return list;
      });

  Future<String> fileUrl(String storagePath) =>
      FirebaseStorage.instance.ref(storagePath).getDownloadURL();

  // ---- Client tier (existing client) ----
  Stream<bool> isExistingClient(String uid) => uid.isEmpty
      ? Stream.value(false)
      : _db
            .doc('app_users/$uid')
            .snapshots()
            .map((s) => s.data()?['clientTier'] == 'existing');

  Future<void> setExistingClient(String uid, bool existing) =>
      _db.doc('app_users/$uid').update({
        'clientTier': existing ? 'existing' : 'normal',
        'clientTierBy': myEmail,
        'clientTierAt': FieldValue.serverTimestamp(),
      });

  // ---- Settings ----
  DocumentReference<Map<String, dynamic>> get limitsDoc =>
      _db.doc('app_settings/limits');
  DocumentReference<Map<String, dynamic>> get clientAppSettingsDoc =>
      _db.doc('app_settings/client_app');
  Stream<Map<String, dynamic>> clientAppSettings() => clientAppSettingsDoc
      .snapshots()
      .map((s) => s.data() ?? const {});
  Future<void> saveClientAppPlayStoreLink(String link) =>
      clientAppSettingsDoc.set({
        'playStoreUrl': link.trim(),
        'updatedBy': myEmail,
        'updatedAt': FieldValue.serverTimestamp(),
      }, SetOptions(merge: true));
  Stream<Map<String, dynamic>> settings() =>
      limitsDoc.snapshots().map((s) => s.data() ?? const {});
  Stream<Map<String, dynamic>> usage() => _db
      .doc('app_settings/usage')
      .snapshots()
      .map((s) => s.data() ?? const {});
  Future<void> saveSettings(Map<String, dynamic> data) => limitsDoc.set({
    ...data,
    'updatedBy': myEmail,
    'updatedAt': FieldValue.serverTimestamp(),
  });

  /// Requests an immediate Drive-to-Desk folder reconciliation for one client.
  Future<void> syncClientFolders(String clientId) => _db
      .collection('push_queue')
      .add(_job('sync_client_folders', {'clientId': clientId}));

  /// Asks the office script to remove a document from Storage, Drive and the
  /// client portal. Admins can do this; other users need the role permission.
  Future<void> deleteClientDoc(String clientDocId) => _db
      .collection('push_queue')
      .add(_job('delete_client_doc', {'clientDocId': clientDocId}));

  Future<void> restoreClientDoc(String auditId) => _db
      .collection('push_queue')
      .add(_job('restore_client_doc', {'auditId': auditId}));

  Map<String, dynamic> _event(String status, {String? note}) => {
    'status': status,
    'at': Timestamp.now(),
    'by': myEmail,
    if (note != null && note.trim().isNotEmpty) 'note': note.trim(),
  };

  Map<String, dynamic> _job(String kind, Map<String, dynamic> m) => {
    'kind': kind,
    'createdBy': myEmail,
    'createdAt': FieldValue.serverTimestamp(),
    ...m,
  };

  void _clientJob(
    WriteBatch b,
    OfficeRequest r,
    String type,
    String title,
    String body, {
    String? replyText,
  }) {
    if (r.appUserId.isEmpty) return;
    b.set(
      _db.collection('push_queue').doc(),
      _job('client', {
        'uid': r.appUserId,
        'requestDocId': r.id,
        'type': type,
        'title': title,
        'body': body,
        if (replyText != null) 'emailReply': true,
        'replyText': ?replyText,
      }),
    );
  }

  /// Admin: give the request to a staff member (or an admin).
  Future<void> assign(OfficeRequest r, OfficeUser to) async {
    final b = _db.batch();
    // Status follows the assignment: a new (or wrongly 'assigned' but empty) request becomes Assigned.
    final firstTime =
        r.status == 'new' || (r.status == 'assigned' && r.assignedTo.isEmpty);
    b.update(_requests.doc(r.id), {
      'assignedTo': to.email,
      'assignedToName': to.name,
      'assignmentStatus': 'assigned',
      if (firstTime) 'status': 'assigned',
      if (firstTime)
        'statusHistory': FieldValue.arrayUnion([_event('assigned')]),
      'updatedAt': FieldValue.serverTimestamp(),
    });
    if (firstTime) {
      final t = ReqStatus.clientText['assigned']!;
      _clientJob(b, r, t.$1, t.$2, t.$3.replaceAll('{id}', r.displayId));
    }
    if (to.email != myEmail) {
      b.set(_db.collection('team_notifications').doc(), {
        'to': to.email,
        'by': myEmail,
        'kind': 'request',
        'refId': r.id,
        'title': '${r.displayId} · ${r.clientName}',
        'at': FieldValue.serverTimestamp(),
      });
      b.set(
        _db.collection('push_queue').doc(),
        _job('office', {
          'email': to.email,
          'requestDocId': r.id,
          'title': 'Request assigned to you: ${r.displayId}',
          'body': '${r.clientName}: ${r.subject}',
        }),
      );
    }
    await b.commit();
  }

  /// Admin or assigned staff: change the status, with an optional note the client sees.
  Future<void> setStatus(OfficeRequest r, String status, String note) async {
    final b = _db.batch();
    b.update(_requests.doc(r.id), {
      'status': status,
      'statusHistory': FieldValue.arrayUnion([_event(status, note: note)]),
      'updatedAt': FieldValue.serverTimestamp(),
    });
    final t = ReqStatus.clientText[status];
    if (t != null) {
      _clientJob(
        b,
        r,
        t.$1,
        t.$2,
        note.trim().isNotEmpty
            ? note.trim()
            : t.$3.replaceAll('{id}', r.displayId),
      );
    }
    await b.commit();
  }

  /// Staff: a reply draft for admin approval.
  Future<void> submitDraft(OfficeRequest r, OfficeUser me, String text) async {
    final b = _db.batch();
    b.set(_requests.doc(r.id).collection('reply_drafts').doc(), {
      'body': text.trim(),
      'authorEmail': me.email,
      'authorName': me.name,
      'status': 'pending',
      'createdAt': FieldValue.serverTimestamp(),
    });
    b.update(_requests.doc(r.id), {
      'replyApprovalStatus': 'pending',
      if (r.status == 'new' || r.status == 'assigned') 'status': 'under_review',
      if (r.status == 'new' || r.status == 'assigned')
        'statusHistory': FieldValue.arrayUnion([_event('under_review')]),
      'updatedAt': FieldValue.serverTimestamp(),
    });
    b.set(
      _db.collection('push_queue').doc(),
      _job('admins', {
        'requestDocId': r.id,
        'title': 'Reply waiting for approval: ${r.displayId}',
        'body': '${me.name} wrote a reply for ${r.clientName}.',
      }),
    );
    await b.commit();
  }

  /// Admin: send a reply to the client (direct, or by approving a draft).
  /// The client gets it in the app, a notification, a push and an email.
  Future<void> sendReply(
    OfficeRequest r,
    String text, {
    ReplyDraft? draft,
  }) async {
    final body = text.trim();
    final b = _db.batch();
    b.set(_requests.doc(r.id).collection('replies').doc(), {
      'body': body,
      'status': 'approved',
      'authorLabel': AppConfig.replyAuthor,
      'approvedBy': myEmail,
      if (draft != null) 'writtenBy': draft.authorEmail,
      'createdAt': FieldValue.serverTimestamp(),
    });
    if (draft != null) {
      b.update(_requests.doc(r.id).collection('reply_drafts').doc(draft.id), {
        'status': 'approved',
        'body': body,
        'approvedBy': myEmail,
        'approvedAt': FieldValue.serverTimestamp(),
      });
    }
    b.update(_requests.doc(r.id), {
      'status': 'approved_reply_sent',
      'statusHistory': FieldValue.arrayUnion([_event('approved_reply_sent')]),
      'latestReplyStatus': 'approved',
      'replyApprovalStatus': 'approved',
      'clientFollowUp': false,
      'updatedAt': FieldValue.serverTimestamp(),
    });
    _clientJob(
      b,
      r,
      'reply_sent',
      'New reply on ${r.displayId}',
      body.length > 150 ? '${body.substring(0, 147)}...' : body,
      replyText: body,
    );
    if (draft != null && draft.authorEmail != myEmail) {
      b.set(
        _db.collection('push_queue').doc(),
        _job('office', {
          'email': draft.authorEmail,
          'requestDocId': r.id,
          'title': 'Reply approved: ${r.displayId}',
          'body': 'Your reply was sent to ${r.clientName}.',
        }),
      );
    }
    await b.commit();
  }

  /// Admin: send a draft back to its writer with a note.
  Future<void> rejectDraft(OfficeRequest r, ReplyDraft d, String note) async {
    final b = _db.batch();
    b.update(_requests.doc(r.id).collection('reply_drafts').doc(d.id), {
      'status': 'rejected',
      'rejectNote': note.trim(),
      'approvedBy': myEmail,
      'approvedAt': FieldValue.serverTimestamp(),
    });
    b.update(_requests.doc(r.id), {
      'replyApprovalStatus': 'rejected',
      'updatedAt': FieldValue.serverTimestamp(),
    });
    if (d.authorEmail != myEmail) {
      b.set(
        _db.collection('push_queue').doc(),
        _job('office', {
          'email': d.authorEmail,
          'requestDocId': r.id,
          'title': 'Reply needs changes: ${r.displayId}',
          'body': note.trim().isEmpty
              ? 'Please revise your reply.'
              : note.trim(),
        }),
      );
    }
    await b.commit();
  }

  /// Admin: hides the request now; the office script deletes it fully
  /// (data, attachment, Drive copy, notifications) within a minute.
  Future<void> deleteRequest(OfficeRequest r) async {
    final b = _db.batch();
    b.update(_requests.doc(r.id), {
      'deleteRequested': true,
      'updatedAt': FieldValue.serverTimestamp(),
    });
    b.set(
      _db.collection('push_queue').doc(),
      _job('delete_request', {'requestDocId': r.id}),
    );
    await b.commit();
  }

  // ---- Staff (admin) ----

  Stream<List<OfficeUser>> staff() => _users.snapshots().map((s) {
    final list = [for (final d in s.docs) OfficeUser.fromDoc(d)]
      ..sort((a, b) {
        if (a.active != b.active) return a.active ? -1 : 1;
        if (a.isAdmin != b.isAdmin) return a.isAdmin ? -1 : 1;
        return a.name.toLowerCase().compareTo(b.name.toLowerCase());
      });
    return list;
  });

  Future<void> addStaff({
    required String email,
    required String name,
    required String role,
    String roleId = 'staff',
    String mobile = '',
  }) => _users.doc(email.trim().toLowerCase()).set({
    'email': email.trim().toLowerCase(),
    'displayName': name.trim(),
    'role': role,
    'roleId': roleId,
    'mobile': mobile.trim(),
    'active': true,
    'notificationsEnabled': true,
    'receivesNewQueryAlerts': role == 'admin',
    'addedBy': myEmail,
    'createdAt': FieldValue.serverTimestamp(),
  });

  Future<void> updateStaff(
    String email, {
    bool? active,
    String? role,
    String? roleId,
    String? name,
    String? mobile,
  }) => _users.doc(email).update({
    'active': ?active,
    'role': ?role,
    'roleId': ?roleId,
    'displayName': ?name?.trim(),
    'mobile': ?mobile?.trim(),
    if (role != null) 'receivesNewQueryAlerts': role == 'admin',
  });

  // ---- My profile ----

  /// Requests still open (New, Assigned, Under Review, Awaiting document)
  /// with this person. Closed and answered ones keep their name for history.
  Future<List<OfficeRequest>> openRequestsOf(String email) async {
    final q = await _requests
        .where('assignedTo', isEqualTo: email.trim().toLowerCase())
        .get();
    return [for (final d in q.docs) OfficeRequest(d.id, d.data())]
        .where((r) => r.isPending && !r.deleteRequested)
        .toList();
  }

  /// Admin: take requests off their assignee. Assigned ones go back to New.
  /// Internal only: the client is not told anything.
  Future<void> unassign(List<OfficeRequest> list) async {
    for (var i = 0; i < list.length; i += 400) {
      final b = _db.batch();
      for (final r in list.skip(i).take(400)) {
        b.update(_requests.doc(r.id), {
          'assignedTo': '',
          'assignedToName': '',
          'assignmentStatus': 'unassigned',
          if (ReqStatus.key(r.status) == 'assigned') 'status': 'new',
          'updatedAt': FieldValue.serverTimestamp(),
        });
      }
      await b.commit();
    }
  }

  /// Admin: give many requests to one person in one go.
  Future<void> reassignAll(List<OfficeRequest> list, OfficeUser to) async {
    for (final r in list) {
      await assign(r, to);
    }
  }

  /// Admin: remove a staff member for good. Any request still open with them
  /// goes back to New; closed requests keep their name.
  Future<void> removeStaff(String email) async {
    email = email.trim().toLowerCase();
    if (email == myEmail || AppConfig.adminEmails.contains(email)) {
      throw StateError('This account cannot be removed.');
    }
    await unassign(await openRequestsOf(email));
    await _users.doc(email).delete();
  }

  Future<void> updateMyName(String name) =>
      _users.doc(myEmail).update({'displayName': name.trim()});

  Future<String> uploadMyPhoto(Uint8List jpeg) async {
    final ref = FirebaseStorage.instance.ref(
      'office_photos/$myEmail/photo.jpg',
    );
    await ref.putData(jpeg, SettableMetadata(contentType: 'image/jpeg'));
    final url = await ref.getDownloadURL();
    await _users.doc(myEmail).update({'photoUrl': url});
    return url;
  }

  Future<void> saveFcmToken(String token) async {
    if (myEmail.isEmpty) return;
    await _users.doc(myEmail).update({
      'fcmTokens': FieldValue.arrayUnion([token]),
      'lastLoginAt': FieldValue.serverTimestamp(),
    });
  }
}
