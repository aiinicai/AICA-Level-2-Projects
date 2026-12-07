import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_storage/firebase_storage.dart';

import '../app/config.dart';
import '../app/lang.dart';
import '../data/account_models.dart';
import '../data/limits.dart';
import 'backend.dart';

/// Firebase implementation (project rkp-connect). The app writes only the
/// fields the security rules allow: never `portalEligible`,
/// `clientRecordId`, `userState` or a request `status`.
class FirebaseBackend implements Backend {
  FirebaseBackend();

  final _auth = FirebaseAuth.instance;
  final _db = FirebaseFirestore.instance;
  final _storage = FirebaseStorage.instance;

  CollectionReference<Map<String, dynamic>> get _users =>
      _db.collection('app_users');
  CollectionReference<Map<String, dynamic>> get _requests =>
      _db.collection(AppConfig.requestsCollection);

  String get _uid {
    final u = _auth.currentUser?.uid;
    if (u == null)
      throw const BackendError('Please verify your mobile number first.');
    return u;
  }

  /// Signed in only once the mobile is verified. A Google login that has not
  /// done its one-time OTP yet counts as signed out (the rules agree: no
  /// verified phone, no client data).
  static String? _verifiedUid(User? u) =>
      (u?.phoneNumber ?? '').isEmpty ? null : u!.uid;

  @override
  String? get currentUid => _verifiedUid(_auth.currentUser);

  @override
  Stream<String?> authChanges() => _auth.authStateChanges().map(_verifiedUid);

  // ---- Google ----

  /// Google credential of the current login, kept to move it onto an older
  /// mobile account (see [_usePhone]).
  AuthCredential? _googleCred;

  static GoogleAuthProvider get _google =>
      GoogleAuthProvider()..setCustomParameters({'prompt': 'select_account'});

  @override
  String? get googleEmail {
    for (final p in _auth.currentUser?.providerData ?? const <UserInfo>[]) {
      if (p.providerId == 'google.com')
        return p.email ?? _auth.currentUser?.email;
    }
    return null;
  }

  @override
  Future<String?> signInWithGoogle() async {
    try {
      // A half-finished Google login from before: start clean.
      if (_auth.currentUser != null && _verifiedUid(_auth.currentUser) == null)
        await _auth.signOut();
      final r = await _auth.signInWithProvider(_google);
      _googleCred = r.credential;
      final u = r.user!;
      if ((u.phoneNumber ?? '').isNotEmpty) return null;
      return u.email ?? googleEmail ?? '';
    } catch (e) {
      throw _friendlyGoogle(e);
    }
  }

  @override
  Future<String> linkGoogle() async {
    final u = _auth.currentUser;
    if (u == null)
      throw const BackendError('Please verify your mobile number first.');
    try {
      final r = await u.linkWithProvider(_google);
      final email =
          r.user?.providerData
              .firstWhere((p) => p.providerId == 'google.com')
              .email ??
          '';
      if (email.isNotEmpty) {
        await _users.doc(_uid).set({
          'connectedGoogleEmail': email,
        }, SetOptions(merge: true));
      }
      return email;
    } on FirebaseAuthException catch (e) {
      // Same Gmail already signs in elsewhere (e.g. a staff login in RKP
      // Desk; one Firebase project, one login per Gmail). Joined through
      // "Continue with Google" + mobile OTP, see [_usePhone].
      if (e.code == 'credential-already-in-use' ||
          e.code == 'email-already-in-use')
        throw const GmailInUse();
      throw _friendlyGoogle(e);
    } catch (e) {
      throw _friendlyGoogle(e);
    }
  }

  static BackendError _friendlyGoogle(Object e) {
    final code = e is FirebaseAuthException ? e.code : '';
    return BackendError(switch (code) {
      'credential-already-in-use' ||
      'email-already-in-use' ||
      'account-exists-with-different-credential' => 'This Gmail is already linked to another account. Sign in with that account, or use another Gmail.',
      'provider-already-linked' => 'A Gmail is already linked to this account.',
      'web-context-canceled' ||
      'canceled' ||
      'cancelled' ||
      'user-cancelled' => 'Google sign in was cancelled.',
      'network-request-failed' =>
        'No internet connection. Please check and try again.',
      _ => 'Could not sign in with Google right now. Please try again.',
    });
  }

  /// Signs in with a verified mobile. After a Google login the mobile is added
  /// to that account. If the mobile already has an account (an older client),
  /// the new empty Google account is removed and Google is added to the older
  /// one, so all old requests stay.
  Future<void> _usePhone(PhoneAuthCredential cred) async {
    final u = _auth.currentUser;
    if (u == null || (u.phoneNumber ?? '').isNotEmpty) {
      await _auth.signInWithCredential(cred);
      return;
    }
    try {
      await u.linkWithCredential(cred);
    } on FirebaseAuthException catch (e) {
      if (e.code != 'credential-already-in-use' &&
          e.code != 'account-exists-with-different-credential')
        rethrow;
      final phoneCred = e.credential ?? cred;
      final google = _googleCred;
      try {
        await u.delete();
      } catch (_) {
        await _auth.signOut();
      }
      await _auth.signInWithCredential(phoneCred);
      try {
        if (google != null) {
          await _auth.currentUser!.linkWithCredential(google);
        } else {
          await _auth.currentUser!.linkWithProvider(_google);
        }
      } catch (_) {
        // Signed in with the mobile anyway; Google can be added from Profile.
      }
    }
    _googleCred = null;
    // New token carries the phone number the security rules check.
    await _auth.currentUser?.getIdToken(true);
  }

  // ---- OTP ----

  @override
  Future<OtpStart> sendOtp(String phoneE164, {int? resendToken}) async {
    // SMS (and the "not a robot" page, when shown) in the app's language.
    try {
      await _auth.setLanguageCode(Lang.isHi ? 'hi' : 'en');
    } catch (_) {}
    final done = Completer<OtpStart>();
    _auth
        .verifyPhoneNumber(
          phoneNumber: phoneE164,
          forceResendingToken: resendToken,
          timeout: const Duration(seconds: 120),
          verificationCompleted: (cred) async {
            // Android read the SMS by itself.
            try {
              await _usePhone(cred);
              if (!done.isCompleted) done.complete(const OtpAutoVerified());
            } catch (_) {}
          },
          verificationFailed: (e) {
            if (!done.isCompleted) done.completeError(_friendly(e));
          },
          codeSent: (id, token) {
            if (!done.isCompleted)
              done.complete(OtpCodeSent(id, resendToken: token));
          },
          codeAutoRetrievalTimeout: (_) {},
        )
        .catchError((Object e) {
          if (!done.isCompleted) done.completeError(_friendly(e));
        });
    return done.future;
  }

  @override
  Future<void> verifyOtp(String verificationId, String code) async {
    try {
      await _usePhone(
        PhoneAuthProvider.credential(
          verificationId: verificationId,
          smsCode: code,
        ),
      );
    } catch (e) {
      throw _friendly(e);
    }
  }

  @override
  Future<void> signOut() => _auth.signOut();

  static BackendError _friendly(Object e) {
    final code = e is FirebaseAuthException ? e.code : '';
    final message = switch (code) {
      'invalid-verification-code' =>
        'The OTP is not correct. Please check and try again.',
      'session-expired' ||
      'code-expired' => 'This OTP has expired. Please tap Resend OTP.',
      'invalid-phone-number' => 'Please enter a valid 10-digit mobile number.',
      'too-many-requests' || 'quota-exceeded' =>
        'Too many attempts. Please try again after some time.',
      'network-request-failed' =>
        'No internet connection. Please check and try again.',
      'requires-recent-login' =>
        'Please sign in with Google again and then verify your mobile.',
      _ =>
        'Could not verify right now. Please try again.'
            '${e is FirebaseAuthException && (e.message ?? '').isNotEmpty ? ' - ${e.message}' : ''}',
    };
    // Phone-auth setup/rate-limit failures were indistinguishable behind the
    // generic fallback. Include only the safe provider error code (never the
    // exception message, phone number, or OTP) so support can diagnose it.
    final diagnostic = code.isNotEmpty ? code : e.runtimeType.toString();
    return BackendError('$message (Code: $diagnostic)');
  }

  // ---- Profile ----

  AppUser _userFrom(String uid, Map<String, dynamic> d) => AppUser(
    uid: uid,
    phone: '${d['phone'] ?? _auth.currentUser?.phoneNumber ?? ''}',
    name: '${d['name'] ?? ''}',
    email: '${d['email'] ?? ''}',
    portalEligible: d['portalEligible'] == true,
    clientRecordId: d['clientRecordId'] as String?,
    createdAt: _date(d['createdAt']),
    notificationsEnabled: d['notificationsEnabled'] != false,
    photoUrl: '${d['photoUrl'] ?? ''}',
  );

  @override
  Future<AppUser> loadOrCreateUser() async {
    final uid = _uid;
    final ref = _users.doc(uid);
    final snap = await ref.get();
    final phone = _auth.currentUser?.phoneNumber ?? '';
    if (!snap.exists) {
      final google = googleEmail ?? '';
      await ref.set({
        'uid': uid,
        'name': '',
        'phone': phone,
        'email': google,
        if (google.isNotEmpty) 'connectedGoogleEmail': google,
        // Mobile is always OTP-verified; 'google' = also signs in with Gmail.
        'authProvider': googleEmail != null ? 'google' : 'phone',
        'isPhoneVerified': true,
        'createdAt': FieldValue.serverTimestamp(),
        'lastLoginAt': FieldValue.serverTimestamp(),
        'notificationsEnabled': true,
      });
      return AppUser(
        uid: uid,
        phone: phone,
        email: googleEmail ?? '',
        createdAt: DateTime.now(),
      );
    }
    final google = googleEmail ?? '';
    unawaited(
      ref
          .update({
            'lastLoginAt': FieldValue.serverTimestamp(),
            if (google.isNotEmpty) 'connectedGoogleEmail': google,
          })
          .catchError((_) {}),
    );
    return _userFrom(uid, snap.data() ?? const {});
  }

  @override
  Stream<AppUser?> watchUser() {
    final uid = currentUid;
    if (uid == null) return Stream.value(null);
    return _users
        .doc(uid)
        .snapshots()
        .map((s) => s.exists ? _userFrom(uid, s.data() ?? const {}) : null);
  }

  @override
  Future<void> updateProfile({
    required String name,
    required String email,
    bool? notificationsEnabled,
  }) => _users.doc(_uid).update({
    'name': name.trim(),
    'email': email.trim(),
    'notificationsEnabled': ?notificationsEnabled,
  });

  @override
  Future<String> uploadProfilePhoto(Uint8List bytes, String contentType) async {
    final uid = _uid;
    try {
      final ref = _storage.ref('profile_photos/$uid/photo');
      await ref.putData(bytes, SettableMetadata(contentType: contentType));
      final url = await ref.getDownloadURL();
      await _users.doc(uid).update({'photoUrl': url});
      return url;
    } catch (_) {
      throw const BackendError(
        'Could not save the photo. Please check your internet and try again.',
      );
    }
  }

  // ---- Requests ----

  @override
  Future<LimitStatus> myLimits() async {
    final uid = _uid;
    try {
      final res = await Future.wait([
        _db.doc('app_settings/limits').get(),
        _users.doc(uid).get(),
        _db.doc('client_limits/$uid').get(),
      ]);
      final settings = res[0].data() ?? const <String, dynamic>{};
      final existing = res[1].data()?['clientTier'] == 'existing';
      final limits = existing
          ? TierLimits.from(settings['existing'], TierLimits.existing)
          : TierLimits.from(settings['normal'], TierLimits.normal);
      final c = res[2].data() ?? const <String, dynamic>{};
      final now = DateTime.now();
      int n(String k) => (c[k] as num?)?.toInt() ?? 0;
      return LimitStatus(
        existingClient: existing,
        limits: limits,
        dayCount: n('dayKey') == istDayKey(now) ? n('dayCount') : 0,
        monthCount: n('monthKey') == istMonthKey(now) ? n('monthCount') : 0,
        totalBytes: n('totalBytes'),
      );
    } catch (_) {
      return LimitStatus.unknown;
    }
  }

  /// Message for a limit, with the office numbers (Ravi, 29 Nov 2026).
  static String limitMessage(String what) =>
      '$what Please call our office or message us on WhatsApp: +91 72773 15403.';

  @override
  Future<ClientRequest> submitRequest(
    RequestDraft draft, {
    void Function(double progress)? onProgress,
  }) async {
    final uid = _uid;
    final doc = _requests.doc();
    final lim = await myLimits();
    final l = lim.limits;
    final totalNew = draft.files.fold<int>(0, (a, f) => a + f.sizeBytes);
    if (lim.dayFull)
      throw LimitReachedError(
        limitMessage(
          'You have sent ${l.perDay} requests today, which is the daily limit.',
        ),
      );
    if (lim.monthFull) {
      throw LimitReachedError(
        limitMessage(
          'You have sent ${l.perMonth} requests this month, which is the monthly limit.',
        ),
      );
    }
    if (draft.files.length > l.files)
      throw LimitReachedError(
        limitMessage('You can attach up to ${l.files} files in one request.'),
      );
    for (final f in draft.files) {
      if (f.sizeBytes > l.fileBytes)
        throw LimitReachedError(
          limitMessage('${f.name} is bigger than ${l.fileMB} MB.'),
        );
    }
    if (totalNew > l.requestBytes)
      throw LimitReachedError(
        limitMessage(
          'Files in one request can be up to ${l.requestMB} MB in total.',
        ),
      );
    if (lim.totalBytes + totalNew > l.totalBytes) {
      throw LimitReachedError(
        limitMessage('Your upload space (${l.totalMB} MB) is full.'),
      );
    }

    final atts = <RequestAttachment>[];
    try {
      final grand = totalNew == 0 ? 1 : totalNew;
      var done = 0;
      for (var i = 0; i < draft.files.length; i++) {
        final f = draft.files[i];
        final safeName = f.name.replaceAll(RegExp(r'[^A-Za-z0-9._-]'), '_');
        final path = 'query_attachments/$uid/${doc.id}_${i + 1}_$safeName';
        final ref = _storage.ref(path);
        final meta = SettableMetadata(
          contentType: f.contentType,
          customMetadata: {'requestId': doc.id, 'uid': uid},
        );
        final task = f.path != null && File(f.path!).existsSync()
            ? ref.putFile(File(f.path!), meta)
            : ref.putData(Uint8List.fromList(await f.readBytes()), meta);
        final sub = task.snapshotEvents.listen(
          (s) => onProgress?.call((done + s.bytesTransferred) / grand),
        );
        try {
          await task;
        } finally {
          await sub.cancel();
        }
        done += f.sizeBytes;
        atts.add(
          RequestAttachment(
            fileName: f.name,
            sizeBytes: f.sizeBytes,
            contentType: f.contentType,
            storagePath: path,
          ),
        );
      }
      final first = atts.firstOrNull;
      final user = _auth.currentUser;
      final now = DateTime.now();
      final b = _db.batch();
      // Field names match the backend already deployed in rkp-connect. The
      // first file also goes in the old single-file fields. `status` must be
      // 'new' on create; only the office changes it later.
      b.set(doc, {
        'appUserId': uid,
        'serviceId': draft.serviceId,
        'serviceTitle': draft.serviceTitle,
        'clientName': draft.name.trim(),
        'clientPhone': user?.phoneNumber ?? '',
        'clientEmail': draft.email.trim(),
        'subject': draft.subject.trim(),
        'message': draft.message.trim(),
        'preferredContact': draft.preferredContact.toLowerCase(),
        'priority': 'Normal',
        'status': 'new',
        'source': 'android_app',
        'createdAt': FieldValue.serverTimestamp(),
        'updatedAt': FieldValue.serverTimestamp(),
        'attachmentFileName': first?.fileName ?? '',
        'attachmentStoragePath': first?.storagePath ?? '',
        'attachmentMimeType': first?.contentType ?? '',
        'attachmentSizeBytes': first?.sizeBytes ?? 0,
        'attachmentUploadStatus': first == null ? 'none' : 'uploaded',
        'attachmentScanStatus': first == null ? 'not_required' : 'pending',
        'attachmentDriveSyncStatus': first == null ? 'not_required' : 'pending',
        'attachments': [for (final a in atts) a.toMap()],
        'attachmentCount': atts.length,
        'attachmentTotalBytes': totalNew,
      });
      b.set(_db.doc('client_limits/$uid'), {
        'dayKey': istDayKey(now),
        'dayCount': lim.dayCount + 1,
        'monthKey': istMonthKey(now),
        'monthCount': lim.monthCount + 1,
        'totalBytes': lim.totalBytes + totalNew,
        'lastRequestId': doc.id,
        'updatedAt': FieldValue.serverTimestamp(),
      });
      await b.commit();
    } on BackendError {
      rethrow;
    } on FirebaseException catch (e) {
      throw BackendError(
        e.code == 'unavailable'
            ? 'No internet connection. Please check and try again.'
            : e.code == 'permission-denied'
            ? limitMessage(
                'Could not send this request because a limit was reached.',
              )
            : 'Could not send your request. Please try again.',
      );
    } on SocketException {
      throw const BackendError(
        'No internet connection. Please check and try again.',
      );
    }
    return ClientRequest(
      id: doc.id,
      serviceId: draft.serviceId,
      serviceTitle: draft.serviceTitle,
      subject: draft.subject.trim(),
      message: draft.message.trim(),
      preferredContact: draft.preferredContact,
      createdAt: DateTime.now(),
      attachments: atts,
    );
  }

  ClientRequest _requestFrom(DocumentSnapshot<Map<String, dynamic>> s) {
    final d = s.data() ?? const <String, dynamic>{};
    return ClientRequest(
      id: s.id,
      requestId: d['requestId'] as String?,
      serviceId: '${d['serviceId'] ?? ''}',
      serviceTitle: '${d['serviceTitle'] ?? ''}',
      subject: '${d['subject'] ?? ''}',
      message: '${d['message'] ?? ''}',
      preferredContact: '${d['preferredContact'] ?? ''}',
      statusValue: d['status'] as String?,
      createdAt: _date(d['createdAt']) ?? DateTime.now(),
      updatedAt: _date(d['updatedAt']),
      attachment: (d['attachmentFileName'] ?? '').toString().isNotEmpty
          ? RequestAttachment(
              fileName: '${d['attachmentFileName']}',
              sizeBytes: (d['attachmentSizeBytes'] as num?)?.toInt() ?? 0,
              contentType: '${d['attachmentMimeType'] ?? ''}',
              storagePath: '${d['attachmentStoragePath'] ?? ''}',
            )
          : RequestAttachment.fromMap(d['attachment']),
      attachments: [
        if (d['attachments'] is List)
          for (final a in d['attachments'] as List)
            if (RequestAttachment.fromMap(a) case final RequestAttachment x) x,
      ],
      history: [
        if (d['statusHistory'] is List)
          for (final e in d['statusHistory'] as List)
            if (e is Map && _date(e['at']) != null)
              StatusEvent(
                status: '${e['status'] ?? ''}',
                at: _date(e['at'])!,
                note: e['note'] as String?,
              ),
      ]..sort((a, b) => a.at.compareTo(b.at)),
    );
  }

  @override
  Stream<List<ClientRequest>> myRequests() {
    final uid = currentUid;
    if (uid == null) return Stream.value(const []);
    // Sorted on the phone, so no composite index is needed.
    return _requests
        .where('appUserId', isEqualTo: uid)
        .limit(200)
        .snapshots()
        .map((q) {
          final list = q.docs.map(_requestFrom).toList()
            ..sort((a, b) => b.createdAt.compareTo(a.createdAt));
          return list;
        });
  }

  @override
  Stream<ClientRequest?> watchRequest(String id) => _requests
      .doc(id)
      .snapshots()
      .map((s) => s.exists ? _requestFrom(s) : null);

  @override
  Stream<List<RequestReply>> replies(String requestId) {
    // Backend writes approved replies here (spec 9 / 10.3). Drafts live in
    // `reply_drafts`, which the client cannot read.
    return _requests
        .doc(requestId)
        .collection('replies')
        .where('status', isEqualTo: 'approved')
        .snapshots()
        .map((q) {
          final list = [
            for (final d in q.docs)
              if ((d.data()['status'] ?? 'approved') == 'approved')
                RequestReply(
                  body: '${d.data()['body'] ?? d.data()['message'] ?? ''}',
                  createdAt: _date(d.data()['createdAt']) ?? DateTime.now(),
                  author:
                      '${d.data()['authorLabel'] ?? 'R K Poddar & Associates'}',
                ),
          ]..sort((a, b) => a.createdAt.compareTo(b.createdAt));
          return list;
        });
  }

  @override
  Stream<List<RequestReply>> clientMessages(String requestId) => _requests
      .doc(requestId)
      .collection('client_messages')
      .where('appUserId', isEqualTo: _uid)
      .snapshots()
      .map((q) {
        return [
          for (final d in q.docs)
            RequestReply(
              body: '${d.data()['body'] ?? ''}',
              createdAt: _date(d.data()['createdAt']) ?? DateTime.now(),
              author: 'You',
              fromClient: true,
            ),
        ]..sort((a, b) => a.createdAt.compareTo(b.createdAt));
      });

  @override
  Future<void> sendFollowUp(ClientRequest r, String text) async {
    final body = text.trim();
    final reopen = const {
      'approved_reply_sent',
      'awaiting_document',
      'closed',
    }.contains(r.statusValue);
    final b = _db.batch();
    final ref = _requests.doc(r.id);
    b.set(ref.collection('client_messages').doc(), {
      'body': body,
      'appUserId': _uid,
      'createdAt': FieldValue.serverTimestamp(),
    });
    b.update(ref, {
      if (reopen) 'status': 'under_review',
      if (reopen)
        'statusHistory': FieldValue.arrayUnion([
          {'status': 'under_review', 'at': Timestamp.now(), 'by': 'client'},
        ]),
      'clientFollowUp': true,
      'followUpPending': true,
      'lastClientMessage': body,
      'lastClientMessageAt': FieldValue.serverTimestamp(),
      'updatedAt': FieldValue.serverTimestamp(),
    });
    await b.commit();
  }

  // ---- Notifications ----

  @override
  Stream<List<AppNotification>> notifications() {
    final uid = currentUid;
    if (uid == null) return Stream.value(const []);
    return _db
        .collection('user_notifications')
        .where('uid', isEqualTo: uid)
        .limit(100)
        .snapshots()
        .map((q) {
          final list = [
            for (final d in q.docs)
              AppNotification(
                id: d.id,
                type: '${d.data()['type'] ?? ''}',
                title: '${d.data()['title'] ?? ''}',
                body: '${d.data()['body'] ?? ''}',
                requestId: d.data()['requestId'] as String?,
                isRead: d.data()['isRead'] == true,
                createdAt: _date(d.data()['createdAt']) ?? DateTime.now(),
              ),
          ]..sort((a, b) => b.createdAt.compareTo(a.createdAt));
          return list;
        });
  }

  @override
  Future<void> markNotificationRead(String id) =>
      _db.collection('user_notifications').doc(id).update({'isRead': true});

  @override
  Future<void> markAllNotificationsRead(List<String> ids) async {
    if (ids.isEmpty) return;
    final batch = _db.batch();
    for (final id in ids.take(400)) {
      batch.update(_db.collection('user_notifications').doc(id), {
        'isRead': true,
      });
    }
    await batch.commit();
  }

  @override
  Future<void> registerDevice(
    String token, {
    required String platform,
    required String appVersion,
  }) async {
    final uid = currentUid;
    if (uid == null) return;
    await _db.collection('user_devices').doc(token).set({
      'uid': uid,
      'platform': platform,
      'fcmToken': token,
      'appVersion': appVersion,
      'lastSeenAt': FieldValue.serverTimestamp(),
    });
    await _users.doc(uid).update({'primaryFcmToken': token}).catchError((_) {});
  }

  static DateTime? _date(Object? v) => switch (v) {
    Timestamp t => t.toDate(),
    DateTime d => d,
    String s => DateTime.tryParse(s),
    _ => null,
  };

  @override
  Stream<ClientLinks> myLinks() {
    final uid = currentUid;
    if (uid == null) return Stream.value(const ClientLinks());
    return _db
        .doc('client_links/$uid')
        .snapshots()
        .map((s) {
          final d = s.data() ?? const <String, dynamic>{};
          final ids = [
            for (final x in (d['clientIds'] as List? ?? const [])) '$x',
          ];
          final names = {
            for (final e in ((d['names'] as Map?) ?? const {}).entries)
              '${e.key}': '${e.value}',
          };
          return ClientLinks(ids: ids, names: names);
        })
        // Not linked yet (or rules not published): show "not linked".
        .handleError((_) {});
  }

  @override
  Stream<LinkRequestInfo?> myLinkRequest() {
    final uid = currentUid;
    if (uid == null) return Stream.value(null);
    return _db
        .collection('link_requests')
        .where('uid', isEqualTo: uid)
        .limit(20)
        .snapshots()
        .map((q) {
          final list =
              [
                for (final d in q.docs)
                  LinkRequestInfo(
                    status: '${d.data()['status'] ?? 'pending'}',
                    createdAt: (d.data()['createdAt'] as Timestamp?)?.toDate(),
                  ),
              ]..sort(
                (a, b) => (b.createdAt ?? DateTime(2100)).compareTo(
                  a.createdAt ?? DateTime(2100),
                ),
              );
          return list.isEmpty ? null : list.first;
        })
        .handleError((_) {});
  }

  @override
  Future<void> sendLinkRequest({
    required String name,
    required String pan,
    required String note,
  }) async {
    final u = _auth.currentUser;
    if (u == null || (u.phoneNumber ?? '').isEmpty)
      throw const BackendError('Please sign in with your mobile number first.');
    try {
      await _db.collection('link_requests').add({
        'uid': u.uid,
        'name': name.trim(),
        'phone': u.phoneNumber,
        'pan': pan.trim().toUpperCase(),
        'note': note.trim(),
        'status': 'pending',
        'createdAt': FieldValue.serverTimestamp(),
      });
    } on FirebaseException catch (_) {
      throw const BackendError(
        'Could not send the request. Please try again, or call the office.',
      );
    }
  }

  static DateTime? _ts(Object? v) => v is Timestamp ? v.toDate() : null;

  @override
  Stream<List<PortalTask>> portalTasks(String clientId) => _db
      .collection('portal_tasks')
      .where('clientId', isEqualTo: clientId)
      .limit(500)
      .snapshots()
      .map((q) {
        final list =
            [
              for (final d in q.docs)
                PortalTask(
                  id: d.id,
                  clientId: clientId,
                  clientName: '${d.data()['clientName'] ?? ''}',
                  name: '${d.data()['name'] ?? ''}',
                  serviceName: '${d.data()['serviceName'] ?? ''}',
                  periodLabel: '${d.data()['periodLabel'] ?? ''}',
                  fy: '${d.data()['fy'] ?? ''}',
                  status: '${d.data()['status'] ?? 'assigned'}',
                  note: '${d.data()['note'] ?? ''}',
                  dueDate: _ts(d.data()['dueDate']),
                  completedDate: _ts(d.data()['completedDate']),
                  updatedAt: _ts(d.data()['updatedAt']),
                ),
            ]..sort(
              (a, b) => (b.updatedAt ?? DateTime(0)).compareTo(
                a.updatedAt ?? DateTime(0),
              ),
            );
        return list;
      });

  @override
  Stream<List<PortalDoc>> portalDocs(String clientId) => _db
      .collection('portal_docs')
      .where('clientId', isEqualTo: clientId)
      .limit(500)
      .snapshots()
      .map((q) {
        final list =
            [
              for (final d in q.docs)
                PortalDoc(
                  id: d.id,
                  clientId: clientId,
                  taskId: '${d.data()['taskId'] ?? ''}',
                  taskName: '${d.data()['taskName'] ?? ''}',
                  folderName: '${d.data()['folderName'] ?? ''}',
                  folderPath: '${d.data()['folderPath'] ?? ''}',
                  name: '${d.data()['name'] ?? ''}',
                  sizeBytes: (d.data()['size'] as num?)?.toInt() ?? 0,
                  storagePath: '${d.data()['storagePath'] ?? ''}',
                  createdAt: _ts(d.data()['createdAt']),
                ),
            ]..sort(
              (a, b) => (b.createdAt ?? DateTime(0)).compareTo(
                a.createdAt ?? DateTime(0),
              ),
            );
        return list;
      });

  @override
  Stream<List<PortalFolder>> portalFolders(String clientId) => _db
      .collection('portal_folders')
      .where('clientId', isEqualTo: clientId)
      .limit(500)
      .snapshots()
      .map(
        (q) => [
          for (final d in q.docs)
            PortalFolder(
              id: '${d.data()['folderId'] ?? d.id}',
              clientId: clientId,
              name: '${d.data()['name'] ?? ''}',
              parentId: '${d.data()['parentId'] ?? ''}',
              path: '${d.data()['path'] ?? ''}',
            ),
        ]..sort((a, b) => a.path.toLowerCase().compareTo(b.path.toLowerCase())),
      );

  @override
  Stream<List<PortalTaskUpload>> portalTaskUploads(
    String clientId,
    String taskId,
  ) => _db
      .collection('client_task_uploads')
      .where('clientId', isEqualTo: clientId)
      .limit(500)
      .snapshots()
      .map(
        (q) =>
            [
              for (final d in q.docs)
                if ('${d.data()['taskId'] ?? ''}' == taskId)
                  PortalTaskUpload(
                    id: d.id,
                    clientId: clientId,
                    taskId: taskId,
                    name: '${d.data()['name'] ?? ''}',
                    storagePath: '${d.data()['storagePath'] ?? ''}',
                    sizeBytes: (d.data()['size'] as num?)?.toInt() ?? 0,
                    createdAt: _ts(d.data()['createdAt']),
                  ),
            ]..sort(
              (a, b) => (b.createdAt ?? DateTime(0)).compareTo(
                a.createdAt ?? DateTime(0),
              ),
            ),
      );

  @override
  Future<void> uploadPortalTaskDocument(
    String clientId,
    PortalTask task,
    PickedAttachment file, {
    void Function(double progress)? onProgress,
  }) async {
    final uid = _uid;
    if (task.clientId != clientId || task.status != 'documents_awaited') {
      throw const BackendError(
        'This task is not currently asking for documents.',
      );
    }
    final limits = await myLimits();
    if (file.sizeBytes > limits.limits.fileBytes) {
      throw LimitReachedError(
        'This file is larger than ${limits.limits.fileMB} MB.',
      );
    }
    final safeName = file.name.replaceAll(RegExp(r'[^A-Za-z0-9._-]'), '_');
    final path =
        'client_task_uploads/$clientId/${task.id}/$uid/${DateTime.now().millisecondsSinceEpoch}_$safeName';
    final ref = _storage.ref(path);
    final bytes = Uint8List.fromList(await file.readBytes());
    final upload = ref.putData(
      bytes,
      SettableMetadata(contentType: file.contentType),
    );
    final sub = upload.snapshotEvents.listen((s) {
      if (s.totalBytes > 0) onProgress?.call(s.bytesTransferred / s.totalBytes);
    });
    try {
      await upload;
      await _db.collection('client_task_uploads').add({
        'clientId': clientId,
        'taskId': task.id,
        'clientUid': uid,
        'name': file.name,
        'size': file.sizeBytes,
        'contentType': file.contentType,
        'storagePath': path,
        'status': 'received',
        'createdAt': FieldValue.serverTimestamp(),
      });
      onProgress?.call(1);
    } on FirebaseException catch (e) {
      try {
        await ref.delete();
      } catch (_) {}
      throw BackendError(
        e.code == 'permission-denied'
            ? 'The office needs to publish the task upload permissions first.'
            : 'Could not upload this document. Please try again.',
      );
    } finally {
      await sub.cancel();
    }
  }

  @override
  Future<String> portalTaskUploadUrl(PortalTaskUpload file) async {
    try {
      return await _storage.ref(file.storagePath).getDownloadURL();
    } on FirebaseException catch (_) {
      throw const BackendError('Could not open this uploaded document.');
    }
  }

  @override
  Future<String> portalDocUrl(PortalDoc d) async {
    try {
      return await _storage.ref(d.storagePath).getDownloadURL();
    } on FirebaseException catch (_) {
      throw const BackendError(
        'Could not open the document. Please try again, or call the office.',
      );
    }
  }
}
