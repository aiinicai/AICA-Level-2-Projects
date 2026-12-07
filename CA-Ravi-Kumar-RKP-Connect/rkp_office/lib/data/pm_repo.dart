import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'models.dart';
import 'periods.dart';
import 'pm_models.dart';
import 'repo.dart';

/// Practice management data (Phase 4A). Rules: Admin reads and writes all;
/// staff read the clients and tasks assigned to them and update their tasks.
class Pm {
  Stream<OfficeUser?> me() => Repo.instance.watchMe();

  Pm._();
  static final instance = Pm._();

  final _db = FirebaseFirestore.instance;
  CollectionReference<Map<String, dynamic>> get _clients =>
      _db.collection('clients');
  CollectionReference<Map<String, dynamic>> get _services =>
      _db.collection('services');
  CollectionReference<Map<String, dynamic>> get _tasks =>
      _db.collection('tasks');
  CollectionReference<Map<String, dynamic>> get _renewals =>
      _db.collection('renewals');
  CollectionReference<Map<String, dynamic>> get _links =>
      _db.collection('link_requests');

  String get _me => Repo.instance.myEmail;

  // ---- Clients ----

  Stream<List<Client>> clients(OfficeUser me) {
    final q = me.can('client.viewAll')
        ? _clients.limit(3000)
        : _clients.where('assignedUsers', arrayContains: me.email).limit(3000);
    return q.snapshots().map(
      (s) => [for (final d in s.docs) Client(d.id, d.data())]
        ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase())),
    );
  }

  /// Admin: every client, read once from the server.
  Future<List<Client>> allClientsOnce() async {
    final s = await _clients
        .limit(3000)
        .get(const GetOptions(source: Source.server));
    return [for (final d in s.docs) Client(d.id, d.data())];
  }

  Stream<Client?> client(String id) => _clients
      .doc(id)
      .snapshots()
      .map((s) => s.exists ? Client(s.id, s.data()!) : null);

  /// Creates (id null) or updates a client. Returns its id.
  Future<String> saveClient(String? id, Map<String, dynamic> data) async {
    final clean = {
      ...data,
      for (final k in ['pan', 'gstin', 'cin', 'tan'])
        k: '${data[k] ?? ''}'.trim().toUpperCase(),
      'name': '${data['name'] ?? ''}'.trim(),
      'email': '${data['email'] ?? ''}'.trim().toLowerCase(),
      'updatedAt': FieldValue.serverTimestamp(),
      'updatedBy': _me,
    };
    if (id == null) {
      final ref = _clients.doc();
      await ref.set({
        ...clean,
        'createdAt': FieldValue.serverTimestamp(),
        'createdBy': _me,
        'linkedUids': <String>[],
      });
      return ref.id;
    }
    await _clients.doc(id).update(clean);
    return id;
  }

  /// Admin: which recurring services this client takes, with the FY each
  /// starts from ([on] maps service id to FY; a service missing from [on]
  /// is switched off for this client). Only changed services are written.
  Future<void> setClientServices(
    String clientId,
    List<Service> services,
    Map<String, String> on,
  ) async {
    final b = _db.batch();
    var n = 0;
    for (final s in services) {
      final was = s.clientIds.contains(clientId);
      final fy = on[s.id];
      if (fy == null) {
        if (!was) continue;
        b.update(_services.doc(s.id), {
          'clientIds': FieldValue.arrayRemove([clientId]),
          'clientFrom.$clientId': FieldValue.delete(),
        });
      } else {
        if (was && (s.clientFrom[clientId] ?? '') == fy) continue;
        b.update(_services.doc(s.id), {
          'clientIds': FieldValue.arrayUnion([clientId]),
          'clientFrom.$clientId': fy,
        });
      }
      n++;
    }
    if (n > 0) await b.commit();
  }

  /// A new client document id (for imports that link clients before
  /// saving them).
  String newClientId() => _clients.doc().id;

  /// Import (Admin): adds [adds] (id -> fields), fills [fills] on clients
  /// already in Desk (id -> fields), then switches on recurring services
  /// ([serviceClients]: service id -> {client id: FY}). A client that
  /// already has a service keeps its FY. Written in batches of 400;
  /// [progress] gets the number of clients written so far.
  Future<void> importClients({
    required Map<String, Map<String, dynamic>> adds,
    required Map<String, Map<String, dynamic>> fills,
    required Map<String, Map<String, String>> serviceClients,
    void Function(int done)? progress,
  }) async {
    var b = _db.batch();
    var n = 0, done = 0;
    Future<void> step() async {
      if (++n < 400) return;
      await b.commit();
      b = _db.batch();
      n = 0;
      progress?.call(done);
    }

    for (final e in adds.entries) {
      b.set(_clients.doc(e.key), {
        ...e.value,
        for (final k in ['pan', 'gstin', 'cin', 'tan'])
          k: '${e.value[k] ?? ''}'.trim().toUpperCase(),
        'name': '${e.value['name'] ?? ''}'.trim(),
        'email': '${e.value['email'] ?? ''}'.trim().toLowerCase(),
        'linkedUids': <String>[],
        'createdAt': FieldValue.serverTimestamp(),
        'createdBy': _me,
        'updatedAt': FieldValue.serverTimestamp(),
        'updatedBy': _me,
      });
      done++;
      await step();
    }
    for (final e in fills.entries) {
      if (e.value.isEmpty) continue;
      b.update(_clients.doc(e.key), {
        ...e.value,
        if (e.value.containsKey('email'))
          'email': '${e.value['email']}'.trim().toLowerCase(),
        'updatedAt': FieldValue.serverTimestamp(),
        'updatedBy': _me,
      });
      done++;
      await step();
    }
    if (n > 0) await b.commit();
    progress?.call(done);
    // One update per service; existing clients of a service keep their FY.
    final current = {
      for (final d in (await _services.get()).docs)
        d.id: Service(d.id, d.data()),
    };
    for (final e in serviceClients.entries) {
      final s = current[e.key];
      final ids = [
        for (final c in e.value.keys)
          if (s == null || !s.clientIds.contains(c)) c,
      ];
      if (ids.isEmpty) continue;
      // Large lists in parts so one update stays well under Firestore limits.
      for (var i = 0; i < ids.length; i += 300) {
        final part = ids.sublist(
          i,
          i + 300 > ids.length ? ids.length : i + 300,
        );
        await _services.doc(e.key).update({
          'clientIds': FieldValue.arrayUnion(part),
          for (final c in part) 'clientFrom.$c': e.value[c],
        });
      }
    }
  }

  Future<void> setClientActive(String id, bool active) =>
      _clients.doc(id).update({
        'active': active,
        'updatedAt': FieldValue.serverTimestamp(),
        'updatedBy': _me,
      });

  // ---- Services ----

  Stream<List<Service>> services() => _services.snapshots().map(
    (s) => [for (final d in s.docs) Service(d.id, d.data())]
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase())),
  );

  Stream<Service?> service(String id) => _services
      .doc(id)
      .snapshots()
      .map((s) => s.exists ? Service(s.id, s.data()!) : null);

  Future<String> createService(String name) async {
    final ref = _services.doc();
    await ref.set({
      'name': name.trim(),
      'enabled': true,
      'recurring': false,
      'frequency': 'yearly',
      'forCompletedPeriod': true,
      'creationDay': 1,
      'dueDay': 1,
      'gstPct': 18,
      'billable': true,
      'checklist': <String>[],
      'subtasks': <String>[],
      'customFields': <Map<String, dynamic>>[],
      'clientIds': <String>[],
      'activeFrom': Timestamp.fromDate(DateTime.now()),
      'createdAt': FieldValue.serverTimestamp(),
    });
    return ref.id;
  }

  Future<void> updateService(String id, Map<String, dynamic> data) =>
      _services.doc(id).update({
        ...data,
        'updatedAt': FieldValue.serverTimestamp(),
        'updatedBy': _me,
      });

  Future<void> deleteService(String id) => _services.doc(id).delete();

  // ---- Tasks ----

  Stream<List<PmTask>> tasks(OfficeUser me) {
    final q = me.can('task.viewAll')
        ? _tasks.orderBy('dueDate', descending: true).limit(3000)
        : _tasks.where('assignees', arrayContains: me.email).limit(1500);
    return q.snapshots().map(
      (s) => [for (final d in s.docs) PmTask(d.id, d.data())]..sort(byDue),
    );
  }

  /// Admin: all tasks of one client. Staff filter [tasks] instead.
  Stream<List<PmTask>> clientTasks(String clientId) => _tasks
      .where('clientId', isEqualTo: clientId)
      .snapshots()
      .map(
        (s) => [for (final d in s.docs) PmTask(d.id, d.data())]..sort(byDue),
      );

  Stream<PmTask?> task(String id) => _tasks
      .doc(id)
      .snapshots()
      .map((s) => s.exists ? PmTask(s.id, s.data()!) : null);

  /// Open tasks first by due date; then done ones, latest first.
  static int byDue(PmTask a, PmTask b) {
    if (a.open != b.open) return a.open ? -1 : 1;
    final ad = a.dueDate ?? DateTime(2100), bd = b.dueDate ?? DateTime(2100);
    return a.open ? ad.compareTo(bd) : bd.compareTo(ad);
  }

  Map<String, dynamic> _taskData(
    Client c,
    Service? s, {
    String title = '',
    Period? period,
    List<String>? assignees,
    DateTime? due,
    DateTime? target,
    DateTime? created,
    bool auto = false,
  }) {
    final sch = s?.schedule;
    final p = period;
    final dueAt = due ?? (p != null && sch != null ? sch.dueDate(p) : null);
    final targetAt =
        target ?? (p != null && sch != null ? sch.targetDate(p) : null);
    return {
      'clientId': c.id,
      'clientName': c.name,
      'serviceId': s?.id ?? '',
      'serviceName': s?.name ?? '',
      'title': title,
      'periodKey': p?.key ?? '',
      'periodLabel': p?.label ?? '',
      'fy': p?.fy ?? fyOf(DateTime.now()),
      'assignees':
          assignees ??
          (s != null && s.assignToClientUsers && c.assignedUsers.isNotEmpty
              ? c.assignedUsers
              : s?.autoAssign ?? const <String>[]),
      'createdOn': Timestamp.fromDate(
        created ??
            (p != null && sch != null ? sch.creationDate(p) : DateTime.now()),
      ),
      'dueDate': dueAt == null ? null : Timestamp.fromDate(dueAt),
      'targetDate': targetAt == null ? null : Timestamp.fromDate(targetAt),
      'status': 'pending',
      'clientStatus': 'assigned',
      'checklist': [
        for (final t in s?.checklist ?? const <String>[]) CheckItem(t).toMap(),
      ],
      'subtasks': [
        for (final t in s?.subtasks ?? const <String>[]) CheckItem(t).toMap(),
      ],
      'customValues': <String, String>{},
      'billable': s?.billable ?? true,
      'fee': ?s?.rate,
      'auto': auto,
      'clientVisible': true,
      'createdAt': FieldValue.serverTimestamp(),
      'updatedAt': FieldValue.serverTimestamp(),
      'createdBy': auto ? 'auto' : _me,
      'history': [
        event(
          'Task Created',
          auto ? 'Created by the recurring schedule' : 'New task created',
        ),
      ],
    };
  }

  Future<String> createTask({
    required Client client,
    Service? service,
    String title = '',
    Period? period,
    required List<String> assignees,
    DateTime? due,
    DateTime? target,
    Map<String, dynamic> extra = const {},
  }) async {
    final ref = _tasks.doc();
    await ref.set({
      ..._taskData(
        client,
        service,
        title: title,
        period: period,
        assignees: assignees,
        due: due,
        target: target,
      ),
      ...extra,
    });
    final name = title.isNotEmpty ? title : service?.name ?? 'Task';
    await notifyAssigned(
      assignees,
      kind: 'task',
      refId: ref.id,
      title: '$name · ${client.name}',
    );
    return ref.id;
  }

  /// One history line (stored on the task, newest shown first).
  Map<String, dynamic> event(
    String activity,
    String detail, {
    String status = '',
  }) => {
    'a': activity,
    'd': detail,
    'by': _me,
    'at': Timestamp.now(),
    if (status.isNotEmpty) 's': status,
  };

  /// Staff may change only status, client status, checklist, subtasks,
  /// custom values, note, history and completed date (rules check the same).
  /// A verified task cannot be changed at all.
  Future<void> updateTask(
    String id,
    Map<String, dynamic> data, {
    Map<String, dynamic>? log,
  }) => _tasks.doc(id).update({
    ...data,
    'updatedAt': FieldValue.serverTimestamp(),
    'updatedBy': _me,
    if (log != null) 'history': FieldValue.arrayUnion([log]),
  });

  Map<String, dynamic> _statusData(PmTask t, String status) => {
    'status': status,
    'completedDate': status == 'completed' ? Timestamp.now() : null,
    if (status == 'completed' &&
        !const [
          'completed',
          'completed_invoiced',
          'filed',
        ].contains(t.clientStatus))
      'clientStatus': 'completed',
    if (status == 'in_progress' && t.clientStatus == 'assigned')
      'clientStatus': 'in_progress',
  };

  Future<void> setTaskStatus(PmTask t, String status) {
    if (t.status == status) return Future.value();
    return updateTask(
      t.id,
      _statusData(t, status),
      log: event(
        'Task Status',
        'Status updated from ${taskStatusLabel(t.status)} to ${taskStatusLabel(status)}',
        status: status,
      ),
    );
  }

  /// Admin only. Locks (or unlocks) the task.
  Future<void> setVerified(PmTask t, bool v) => updateTask(t.id, {
    'verified': v,
    'verifiedAt': v ? Timestamp.now() : null,
    'verifiedBy': v ? _me : '',
  }, log: event('Verify Task', v ? 'Task verified' : 'Task un-verified'));

  Future<void> setTaskDate(PmTask t, String field, DateTime? d) {
    final label = field == 'dueDate' ? 'Due date' : 'Target date';
    final old = field == 'dueDate' ? t.dueDate : t.targetDate;
    String f(DateTime? x) => x == null
        ? 'none'
        : '${x.day.toString().padLeft(2, '0')}-${x.month.toString().padLeft(2, '0')}-${x.year}';
    return updateTask(t.id, {
      field: d == null ? null : Timestamp.fromDate(d),
    }, log: event(label, '$label changed from ${f(old)} to ${f(d)}'));
  }

  Future<void> setTaskTags(PmTask t, List<String> tags) => updateTask(
    t.id,
    {'tags': tags},
    log: event(
      'Tags',
      tags.isEmpty ? 'Tags removed' : 'Tags set to ${tags.join(', ')}',
    ),
  );

  Future<void> setTaskAssignees(PmTask t, List<String> users) async {
    await updateTask(
      t.id,
      {'assignees': users},
      log: event(
        'Users',
        users.isEmpty
            ? 'All users removed'
            : 'Assigned to ${users.map(_nameOf).join(', ')}',
      ),
    );
    await notifyAssigned(
      users.where((u) => !t.assignees.contains(u)).toList(),
      kind: 'task',
      refId: t.id,
      title: '${t.name} · ${t.clientName}',
    );
  }

  static String Function(String email) nameResolver = (e) => e.split('@').first;
  String _nameOf(String e) => nameResolver(e);

  /// Deletes only unverified tasks (rules refuse verified ones).
  Future<void> deleteTask(String id) async {
    await _tasks.doc(id).delete();
    // The client's copy (RKP Connect); best effort, the office script also hides it.
    try {
      await _db.collection('portal_tasks').doc(id).delete();
    } catch (_) {}
  }

  // ---- Notifications (bell in the top bar) ----

  CollectionReference<Map<String, dynamic>> get _notes =>
      _db.collection('team_notifications');

  /// Tells each team member (except me) that work was assigned to them.
  Future<void> notifyAssigned(
    List<String> to, {
    required String kind,
    required String refId,
    required String title,
  }) async {
    final targets = to.where((e) => e.isNotEmpty && e != _me).toSet();
    if (targets.isEmpty) return;
    final b = _db.batch();
    for (final e in targets) {
      b.set(_notes.doc(), {
        'to': e,
        'by': _me,
        'kind': kind,
        'refId': refId,
        'title': title,
        'at': FieldValue.serverTimestamp(),
      });
    }
    try {
      await b.commit();
    } catch (_) {
      // A missed note never blocks the work itself.
    }
  }

  Stream<List<DeskNote>> notes() {
    final me = _me;
    if (me.isEmpty) return Stream.value(const []);
    return _notes
        .where('to', isEqualTo: me)
        .limit(60)
        .snapshots()
        .map(
          (s) =>
              [for (final d in s.docs) DeskNote(d.id, d.data())]
                ..sort((a, b) => b.at.compareTo(a.at)),
        );
  }

  Future<void> deleteNote(String id) => _notes.doc(id).delete();

  // ---- Recurring tasks ----

  static const _genKey = 'pm_tasks_generated_on';

  /// Admin, at most once a day per device (or when [force]): makes the auto
  /// tasks whose creation date has come, for every client of every enabled
  /// recurring service. A task id is service_client_period, so a period is
  /// never made twice, even from two devices.
  Future<int> createDueTasks({bool force = false}) async {
    final today = DateTime.now();
    final stamp = '${today.year}-${today.month}-${today.day}';
    SharedPreferences? prefs;
    try {
      prefs = await SharedPreferences.getInstance();
      if (!force && prefs.getString(_genKey) == stamp) return 0;
    } catch (_) {}
    final services = [
      for (final d
          in (await _services.where('recurring', isEqualTo: true).get()).docs)
        Service(d.id, d.data()),
    ].where((s) => s.enabled);
    if (services.isEmpty) return 0;
    final clients = {
      for (final d in (await _clients.get()).docs) d.id: Client(d.id, d.data()),
    };
    var made = 0;
    var batch = _db.batch();
    var inBatch = 0;
    for (final s in services) {
      // Look back 60 days so a few days without opening Desk lose nothing,
      // but never before the service (or its schedule) was set up.
      var from = today.subtract(const Duration(days: 60));
      final af = s.activeFrom;
      if (af != null && af.isAfter(from)) from = af;
      final periods = s.schedule.periodsCreatedBetween(from, today);
      if (periods.isEmpty) continue;
      final existing = {
        for (final d
            in (await _tasks
                    .where('serviceId', isEqualTo: s.id)
                    .where('auto', isEqualTo: true)
                    .get())
                .docs)
          d.id,
      };
      for (final cid in s.clientIds) {
        final c = clients[cid];
        if (c == null || !c.active) continue;
        final fromFy = s.clientFrom[cid] ?? '';
        for (final p in periods) {
          if (fromFy.isNotEmpty && p.fy.compareTo(fromFy) < 0) continue;
          final id = '${s.id}_${c.id}_${p.key}';
          if (existing.contains(id)) continue;
          batch.set(_tasks.doc(id), _taskData(c, s, period: p, auto: true));
          made++;
          if (++inBatch == 400) {
            await batch.commit();
            batch = _db.batch();
            inBatch = 0;
          }
        }
      }
    }
    if (inBatch > 0) await batch.commit();
    try {
      await prefs?.setString(_genKey, stamp);
    } catch (_) {}
    return made;
  }

  // ---- Renewals ----

  Stream<List<Renewal>> renewals() => _renewals.snapshots().map(
    (s) => [for (final d in s.docs) Renewal(d.id, d.data())]
      ..sort(
        (a, b) =>
            (a.expiry ?? DateTime(2100)).compareTo(b.expiry ?? DateTime(2100)),
      ),
  );

  Future<void> saveRenewal(String? id, Map<String, dynamic> data) async {
    final m = {
      ...data,
      'updatedAt': FieldValue.serverTimestamp(),
      'updatedBy': _me,
    };
    if (id == null) {
      await _renewals.add({...m, 'createdAt': FieldValue.serverTimestamp()});
    } else {
      await _renewals.doc(id).update(m);
    }
  }

  Future<void> deleteRenewal(String id) => _renewals.doc(id).delete();

  // ---- Account linking ----

  Stream<List<LinkRequest>> linkRequests() => _links
      .where('status', isEqualTo: 'pending')
      .snapshots()
      .map(
        (s) => [for (final d in s.docs) LinkRequest(d.id, d.data())]
          ..sort(
            (a, b) => (b.createdAt ?? DateTime(0)).compareTo(
              a.createdAt ?? DateTime(0),
            ),
          ),
      );

  /// App users (OTP-verified mobile) with this 10-digit mobile.
  Future<List<({String uid, String name, String phone, String email})>>
  appUsersByMobile(String mobile10) async {
    if (mobile10.length != 10) return const [];
    final q = await _db
        .collection('app_users')
        .where('phone', isEqualTo: '+91$mobile10')
        .limit(5)
        .get();
    return [
      for (final d in q.docs)
        (
          uid: d.id,
          name: '${d.data()['name'] ?? ''}',
          phone: '${d.data()['phone'] ?? ''}',
          email: '${d.data()['connectedGoogleEmail'] ?? ''}',
        ),
    ];
  }

  /// Admin copies a verified Google sign-in address to this one client record.
  Future<void> setAlternateEmail(String clientId, String email) =>
      _clients.doc(clientId).update({
        'alternateEmail': email.trim().toLowerCase(),
        'updatedAt': FieldValue.serverTimestamp(),
        'updatedBy': _me,
      });

  /// Admin: RKP Connect users whose OTP-verified mobile equals a client's
  /// Mobile or Second mobile, not linked yet. Only the verified phone is
  /// used: the email in the app profile can be typed by anyone.
  Future<List<({String uid, String name, String phone, Client client})>>
  suggestedLinks(List<Client> clients) async {
    final byMobile = <String, List<Client>>{};
    String m10(String p) {
      final d = p.replaceAll(RegExp(r'\D'), '');
      return d.length > 10 ? d.substring(d.length - 10) : d;
    }

    for (final c in clients) {
      for (final m in {c.mobile10, m10(c.mobile2)}) {
        if (m.length == 10) (byMobile[m] ??= []).add(c);
      }
    }
    if (byMobile.isEmpty) return const [];
    final q = await _db.collection('app_users').get();
    final out = <({String uid, String name, String phone, Client client})>[];
    for (final d in q.docs) {
      final phone = '${d.data()['phone'] ?? ''}';
      for (final c in byMobile[m10(phone)] ?? const <Client>[]) {
        if (!c.linkedUids.contains(d.id))
          out.add((
            uid: d.id,
            name: '${d.data()['name'] ?? ''}',
            phone: phone,
            client: c,
          ));
      }
    }
    return out;
  }

  /// Admin: link an app user to a client record. The client then sees this
  /// client's tasks and documents in the app.
  Future<void> link(
    String clientId,
    String uid, {
    String? requestId,
    String name = '',
  }) async {
    final b = _db.batch();
    b.update(_clients.doc(clientId), {
      'linkedUids': FieldValue.arrayUnion([uid]),
      'unlinkedUids': FieldValue.arrayRemove([uid]),
      'allowLogin': true,
    });
    // names: shown in the client app (it cannot read client records).
    b.set(_db.collection('client_links').doc(uid), {
      'clientIds': FieldValue.arrayUnion([clientId]),
      if (name.isNotEmpty) 'names': {clientId: name},
      'updatedAt': FieldValue.serverTimestamp(),
      'by': _me,
    }, SetOptions(merge: true));
    if (requestId != null) {
      b.update(_links.doc(requestId), {
        'status': 'approved',
        'clientId': clientId,
        'decidedBy': _me,
        'decidedAt': FieldValue.serverTimestamp(),
      });
    }
    await b.commit();
  }

  Future<void> unlink(String clientId, String uid) async {
    final b = _db.batch();
    // Also remembered, so automatic linking (same mobile) never re-adds it.
    b.update(_clients.doc(clientId), {
      'linkedUids': FieldValue.arrayRemove([uid]),
      'unlinkedUids': FieldValue.arrayUnion([uid]),
    });
    b.set(_db.collection('client_links').doc(uid), {
      'clientIds': FieldValue.arrayRemove([clientId]),
      'names': {clientId: FieldValue.delete()},
      'updatedAt': FieldValue.serverTimestamp(),
    }, SetOptions(merge: true));
    await b.commit();
  }

  Future<void> rejectLink(String requestId) => _links.doc(requestId).update({
    'status': 'rejected',
    'decidedBy': _me,
    'decidedAt': FieldValue.serverTimestamp(),
  });
}
