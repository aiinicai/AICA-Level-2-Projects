import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:file_picker/file_picker.dart';
import 'package:firebase_storage/firebase_storage.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/theme.dart';
import '../../data/models.dart';
import '../../data/pm_models.dart';
import '../../data/repo.dart';
import '../../widgets/pm_widgets.dart';
import '../../widgets/toast.dart';

/// A document kept for a client: in Storage (client_docs/...) and copied by
/// the office script into the client's folder in the office Drive.
class ClientDoc {
  ClientDoc(this.id, Map<String, dynamic> d)
    : clientId = '${d['clientId'] ?? ''}',
      taskId = '${d['taskId'] ?? ''}',
      taskName = '${d['taskName'] ?? ''}',
      taskPeriod = '${d['taskPeriod'] ?? ''}',
      folderName = '${d['folderName'] ?? ''}',
      folderId = '${d['folderId'] ?? ''}',
      folderPath = '${d['folderPath'] ?? ''}',
      name = '${d['name'] ?? ''}',
      size = (d['size'] as num?)?.toInt() ?? 0,
      storagePath = '${d['storagePath'] ?? ''}',
      uploadedBy = '${d['uploadedBy'] ?? ''}',
      createdAt = (d['createdAt'] as Timestamp?)?.toDate(),
      driveStatus = '${d['driveStatus'] ?? 'pending'}',
      driveUrl = '${d['driveUrl'] ?? ''}',
      clientVisible = d['clientVisible'] == true;
  final String id,
      clientId,
      taskId,
      taskName,
      taskPeriod,
      folderName,
      folderId,
      folderPath,
      name,
      storagePath,
      uploadedBy,
      driveStatus,
      driveUrl;
  final int size;
  final DateTime? createdAt;
  final bool clientVisible;
}

class ClientFolder {
  ClientFolder(this.id, Map<String, dynamic> d)
    : clientId = '${d['clientId'] ?? ''}',
      name = '${d['name'] ?? ''}',
      parentId = '${d['parentId'] ?? ''}',
      taskId = '${d['taskId'] ?? ''}',
      taskName = '${d['taskName'] ?? ''}',
      taskPeriod = '${d['taskPeriod'] ?? ''}',
      driveFolderId = '${d['driveFolderId'] ?? ''}',
      layoutVersion = '${d['layoutVersion'] ?? ''}';
  final String id,
      clientId,
      name,
      parentId,
      taskId,
      taskName,
      taskPeriod,
      driveFolderId,
      layoutVersion;
}

class ClientTaskUpload {
  ClientTaskUpload(this.id, Map<String, dynamic> d)
    : name = '${d['name'] ?? ''}',
      storagePath = '${d['storagePath'] ?? ''}',
      size = (d['size'] as num?)?.toInt() ?? 0,
      createdAt = (d['createdAt'] as Timestamp?)?.toDate();
  final String id, name, storagePath;
  final int size;
  final DateTime? createdAt;
}

class Docs {
  static final _db = FirebaseFirestore.instance;
  static const maxBytes = 10 * 1024 * 1024;

  static Stream<List<ClientDoc>> forClient(String clientId) => _db
      .collection('client_docs')
      .where('clientId', isEqualTo: clientId)
      .snapshots()
      .map(
        (s) => [for (final d in s.docs) ClientDoc(d.id, d.data())]
          ..sort(
            (a, b) => (b.createdAt ?? DateTime(0)).compareTo(
              a.createdAt ?? DateTime(0),
            ),
          ),
      );

  static Stream<List<ClientFolder>> foldersFor(String clientId) => _db
      .collection('client_folders')
      .where('clientId', isEqualTo: clientId)
      .snapshots()
      .map(
        (s) => [
          for (final d in s.docs) ClientFolder(d.id, d.data()),
        ]..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase())),
      );

  static Stream<List<ClientTaskUpload>> taskUploadsFor(
    String clientId,
    String taskId,
  ) => _db
      .collection('client_task_uploads')
      .where('clientId', isEqualTo: clientId)
      .limit(500)
      .snapshots()
      .map(
        (s) =>
            [
              for (final d in s.docs)
                if ('${d.data()['taskId'] ?? ''}' == taskId)
                  ClientTaskUpload(d.id, d.data()),
            ]..sort(
              (a, b) => (b.createdAt ?? DateTime(0)).compareTo(
                a.createdAt ?? DateTime(0),
              ),
            ),
      );

  static Future<String> createFolder(
    Client c,
    String name, {
    String parentId = '',
    PmTask? task,
    String taskName = '',
    String layoutVersion = '',
  }) async {
    final ref = _db.collection('client_folders').doc();
    await ref.set({
      'clientId': c.id,
      'clientName': c.name,
      'name': name.trim(),
      'parentId': parentId,
      'taskId': task?.id ?? '',
      'taskName': task?.name ?? taskName,
      'taskPeriod': task?.periodLabel ?? '',
      'driveFolderId': '',
      'driveStatus': 'pending',
      'layoutVersion': layoutVersion,
      'createdAt': FieldValue.serverTimestamp(),
      'updatedAt': FieldValue.serverTimestamp(),
      'updatedBy': Repo.instance.myEmail,
    });
    return ref.id;
  }

  /// Ensures a task is linked to a folder in the default client hierarchy:
  /// Client / FY / Service / Task. The task ID stays on its folder so the
  /// team can later move that folder anywhere without breaking task links.
  static Future<String> ensureTaskFolder(Client c, PmTask task) async {
    final rows = await _db
        .collection('client_folders')
        .where('clientId', isEqualTo: c.id)
        .get();
    var folders = [for (final d in rows.docs) ClientFolder(d.id, d.data())];
    final rawFy = task.fy.trim().isNotEmpty
        ? task.fy.trim()
        : task.periodLabel.trim();
    final fyName = rawFy.isEmpty
        ? 'Unassigned period'
        : rawFy.toLowerCase().startsWith('fy ')
        ? rawFy
        : 'FY $rawFy';

    Future<ClientFolder> ensureFolder(
      String name, {
      required String parentId,
      String taskId = '',
      String taskName = '',
      String layoutVersion = '',
    }) async {
      var folder = folders
          .where(
            (f) =>
                f.parentId == parentId &&
                f.name.toLowerCase() == name.toLowerCase() &&
                f.taskId == taskId,
          )
          .firstOrNull;
      if (folder != null) return folder;
      final id = await createFolder(
        c,
        name,
        parentId: parentId,
        task: taskId.isEmpty ? null : task,
        taskName: taskName,
        layoutVersion: layoutVersion,
      );
      folder = ClientFolder(id, {
        'clientId': c.id,
        'name': name,
        'parentId': parentId,
        'taskId': taskId,
        'taskName': taskName,
        'taskPeriod': task.periodLabel,
        'layoutVersion': layoutVersion,
      });
      folders = [...folders, folder];
      return folder;
    }

    final year = await ensureFolder(fyName, parentId: '');
    final serviceName = task.serviceName.trim().isEmpty
        ? 'Other services'
        : task.serviceName.trim();
    final service = await ensureFolder(serviceName, parentId: year.id);

    // Reuse the existing task-linked folder when available. Older builds
    // attached the task ID to the Period child; move/rename that same Drive
    // folder so existing files stay attached to this task.
    var taskFolder = folders.where((f) => f.taskId == task.id).firstOrNull;
    taskFolder ??= folders
        .where(
          (f) =>
              f.taskId.isEmpty &&
              f.parentId.isEmpty &&
              f.taskName == task.name &&
              f.name == task.name,
        )
        .firstOrNull;
    if (taskFolder == null) {
      return ensureFolder(
        task.name,
        parentId: service.id,
        taskId: task.id,
        taskName: task.name,
        layoutVersion: 'fy_service_task',
      ).then((f) => f.id);
    }
    // Once the default FY / service / task structure is established, staff may
    // move the task folder anywhere in the client's tree. Keep that chosen path.
    if (taskFolder.layoutVersion == 'fy_service_task') return taskFolder.id;
    await _db.collection('client_folders').doc(taskFolder.id).update({
      'name': task.name,
      'parentId': service.id,
      'taskId': task.id,
      'taskName': task.name,
      'taskPeriod': task.periodLabel,
      'layoutVersion': 'fy_service_task',
      'driveStatus': 'pending',
      'updatedAt': FieldValue.serverTimestamp(),
      'updatedBy': Repo.instance.myEmail,
    });
    return taskFolder.id;
  }

  static String _type(String name) {
    final n = name.toLowerCase();
    if (n.endsWith('.pdf')) return 'application/pdf';
    if (n.endsWith('.png')) return 'image/png';
    if (n.endsWith('.jpg') || n.endsWith('.jpeg')) return 'image/jpeg';
    if (n.endsWith('.webp')) return 'image/webp';
    if (n.endsWith('.doc')) return 'application/msword';
    if (n.endsWith('.docx'))
      return 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
    if (n.endsWith('.xls')) return 'application/vnd.ms-excel';
    if (n.endsWith('.xlsx'))
      return 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
    return '';
  }

  /// Picks files and uploads them. Returns a message for the user.
  static Future<String> pickAndUpload(
    Client c, {
    PmTask? task,
    String folderName = '',
    ClientFolder? folder,
    String folderPath = '',
    bool visible = false,
  }) async {
    final files = await FilePicker.pickFiles();
    if (files.isEmpty) return '';
    var ok = 0;
    final skipped = <String>[];
    for (final f in files) {
      final type = _type(f.name);
      final bytes = await f.xFile.readAsBytes();
      if (type.isEmpty) {
        skipped.add('${f.name} (type not allowed)');
        continue;
      }
      if (bytes.length > maxBytes) {
        skipped.add('${f.name} (over 10 MB)');
        continue;
      }
      final safe = f.name.replaceAll(RegExp(r'[^\w.\- ]'), '_');
      final folderSegment =
          folder?.id ??
          (task?.id ?? 'general-${Uri.encodeComponent(folderName.trim())}');
      final path =
          'client_docs/${c.id}/$folderSegment/${DateTime.now().millisecondsSinceEpoch}_$safe';
      await FirebaseStorage.instance
          .ref(path)
          .putData(bytes, SettableMetadata(contentType: type));
      await _db.collection('client_docs').add({
        'clientId': c.id,
        'clientName': c.name,
        'taskId': task?.id ?? '',
        'taskName': task?.name ?? '',
        'taskPeriod': task?.periodLabel ?? '',
        'folderName': task == null ? folderName.trim() : '',
        'folderId': folder?.id ?? '',
        'folderPath': folderPath.isNotEmpty
            ? folderPath
            : folder?.name ?? folderName.trim(),
        'name': f.name,
        'size': bytes.length,
        'contentType': type,
        'storagePath': path,
        'uploadedBy': Repo.instance.myEmail,
        'createdAt': FieldValue.serverTimestamp(),
        'updatedAt': FieldValue.serverTimestamp(),
        'driveStatus': 'pending',
        'clientVisible': visible,
      });
      ok++;
    }
    return [
      if (ok > 0) '$ok file${ok == 1 ? '' : 's'} uploaded.',
      if (skipped.isNotEmpty) 'Skipped: ${skipped.join(', ')}.',
    ].join(' ');
  }

  static Future<void> open(ClientDoc d) async {
    final url = d.driveUrl.isNotEmpty
        ? d.driveUrl
        : await FirebaseStorage.instance.ref(d.storagePath).getDownloadURL();
    await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  }
}

/// Documents of a client, grouped as General and per task. [task] limits the
/// list (and uploads) to one task.
class ClientDocs extends StatefulWidget {
  const ClientDocs({
    super.key,
    required this.c,
    required this.me,
    this.task,
    this.shrink = false,
  });
  final Client c;
  final OfficeUser me;
  final PmTask? task;
  final bool shrink;

  @override
  State<ClientDocs> createState() => _ClientDocsState();
}

class _ClientDocsState extends State<ClientDocs> {
  final _search = TextEditingController();
  String _folderId = '';
  String _taskFolderId = '';
  String _visibility = 'all';
  bool _legacyMigrationStarted = false;
  String _ensuredTaskKey = '';
  String? _uploadFolderOverride;

  Client get c => widget.c;
  PmTask? get task => widget.task;

  Future<void> _migrateLegacy(
    List<ClientDoc> docs,
    List<ClientFolder> folders,
  ) async {
    final legacy = docs
        .where(
          (d) =>
              d.taskId.isEmpty &&
              d.folderId.isEmpty &&
              d.folderName.trim().isNotEmpty,
        )
        .toList();
    final ids = <String, String>{};
    for (final d in legacy) {
      final name = d.folderName.trim();
      if (!ids.containsKey(name)) {
        final existing = folders
            .where(
              (f) => f.parentId.isEmpty && f.taskId.isEmpty && f.name == name,
            )
            .firstOrNull;
        ids[name] = existing?.id ?? await Docs.createFolder(c, name);
      }
    }
    for (var start = 0; start < legacy.length; start += 400) {
      final batch = FirebaseFirestore.instance.batch();
      for (final d in legacy.skip(start).take(400)) {
        batch.update(
          FirebaseFirestore.instance.collection('client_docs').doc(d.id),
          {
            'folderId': ids[d.folderName.trim()],
            'folderPath': d.folderName.trim(),
            'driveStatus': 'pending',
            'updatedAt': FieldValue.serverTimestamp(),
          },
        );
      }
      await batch.commit();
    }
    if (legacy.isNotEmpty && mounted)
      Toaster.of(context).show(
        'Existing folders are being organized. Drive sync may take a minute.',
      );
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<String?> _nameDialog({
    String title = 'New folder',
    String initial = '',
  }) async {
    final controller = TextEditingController(text: initial);
    final result = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: TextField(
          controller: controller,
          autofocus: true,
          maxLength: 60,
          decoration: const InputDecoration(
            labelText: 'Folder name',
            hintText: 'e.g. GST Returns',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () {
              final v = controller.text.trim();
              if (v.isNotEmpty) Navigator.pop(ctx, v);
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
    controller.dispose();
    return result;
  }

  Future<void> _newFolder() async {
    final name = await _nameDialog();
    if (name == null) return;
    try {
      final id = await Docs.createFolder(
        c,
        name,
        parentId: _folderId,
        task: task,
      );
      if (mounted) setState(() => _folderId = id);
    } catch (e) {
      if (mounted) Toaster.of(context).show('Could not create folder: $e');
    }
  }

  Future<void> _syncDriveFolders() async {
    try {
      await Repo.instance.syncClientFolders(c.id);
      if (mounted) {
        Toaster.of(context).show(
          'Drive folder sync requested. New folders should appear shortly.',
        );
      }
    } catch (e) {
      if (mounted) Toaster.of(context).show('Could not sync Drive folders: $e');
    }
  }

  Future<String?> _chooseUploadFolder(List<ClientFolder> folders) async {
    var selected = _folderId;
    if (!folders.any((f) => f.id == selected)) selected = '';
    return showDialog<String>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialog) => AlertDialog(
          title: const Text('Choose another save location'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              DropdownButtonFormField<String>(
                initialValue: selected,
                decoration: const InputDecoration(labelText: 'Save file in'),
                items: [
                  DropdownMenuItem(
                    value: '',
                    child: Text('${c.name} (client root)'),
                  ),
                  for (final folder in folders)
                    DropdownMenuItem(
                      value: folder.id,
                      child: Text(_folderPath(folder.id, folders)),
                    ),
                ],
                onChanged: (value) => setDialog(() => selected = value ?? ''),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, selected),
              child: const Text('Use this location'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _chooseOtherLocation(List<ClientFolder> folders) async {
    final selected = await _chooseUploadFolder(folders);
    if (!mounted || selected == null) return;
    setState(() => _uploadFolderOverride = selected);
  }

  Future<void> _deleteDocument(ClientDoc doc) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete this file?'),
        content: Text(
          '“${doc.name}” will be removed from RKP Desk and the client app. '
          'Its Drive copy will be moved to Trash.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              backgroundColor: AppColors.alertRed,
              foregroundColor: Colors.white,
            ),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete file'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      await Repo.instance.deleteClientDoc(doc.id);
      if (mounted) {
        Toaster.of(
          context,
        ).show('Delete requested. The file will disappear after Drive sync.');
      }
    } catch (e) {
      if (mounted) {
        final denied = e is FirebaseException && e.code == 'permission-denied';
        Toaster.of(context).show(
          denied
              ? 'Delete permission denied. Publish the latest Firestore rules and check the user’s Delete client documents role.'
              : 'Could not delete file: $e',
        );
      }
    }
  }

  Future<void> _toggleDocumentVisibility(ClientDoc doc) async {
    final visible = !doc.clientVisible;
    try {
      await FirebaseFirestore.instance
          .collection('client_docs')
          .doc(doc.id)
          .update({
            'clientVisible': visible,
            'updatedAt': FieldValue.serverTimestamp(),
          });
      if (mounted) {
        Toaster.of(context).show(
          visible
              ? 'File is now visible to the client.'
              : 'File is now office-only.',
        );
      }
    } catch (e) {
      if (mounted) {
        final denied = e is FirebaseException && e.code == 'permission-denied';
        Toaster.of(context).show(
          denied
              ? 'You do not have permission to change file visibility.'
              : 'Could not update file visibility: $e',
        );
      }
    }
  }

  Widget _folderCard(
    ClientFolder folder,
    List<ClientFolder> folders,
    List<ClientDoc> docs, {
    required int colorIndex,
    String query = '',
  }) {
    final subfolders = folders.where((f) => f.parentId == folder.id).length;
    final files = docs.where((d) => d.folderId == folder.id).length;
    final counts = [
      if (subfolders > 0) '$subfolders folders',
      '$files ${files == 1 ? 'file' : 'files'}',
    ].join(' · ');
    const colors = [
      AppColors.brandBlueSoft,
      AppColors.brandGreenSoft,
      AppColors.brandOrangeSoft,
      Color(0xFFF3EDF9),
    ];
    return Card(
      margin: EdgeInsets.zero,
      color: colors[colorIndex % colors.length],
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: AppColors.cardStroke),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => setState(() {
          _folderId = folder.id;
          _search.clear();
        }),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 4, 8),
          child: Row(
            children: [
              const Icon(
                Icons.folder_outlined,
                color: AppColors.brandBlue,
                size: 24,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      folder.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    Text(
                      query.isEmpty ? counts : _folderPath(folder.id, folders),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ],
                ),
              ),
              PopupMenuButton<String>(
                tooltip: 'Folder options',
                icon: const Icon(Icons.more_vert, size: 20),
                itemBuilder: (_) => _folderActionItems(),
                onSelected: (action) => _manageFolder(folder, folders, action),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _openClientTaskUpload(ClientTaskUpload file) async {
    try {
      final url = await FirebaseStorage.instance
          .ref(file.storagePath)
          .getDownloadURL();
      await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
    } catch (e) {
      if (mounted) Toaster.of(context).show('Could not open client upload: $e');
    }
  }

  Future<void> _moveDocument(ClientDoc doc, List<ClientFolder> folders) async {
    var destination = doc.folderId;
    if (!folders.any((f) => f.id == destination)) destination = '';
    final picked = await showDialog<String>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialog) => AlertDialog(
          title: const Text('Move file'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              DropdownButtonFormField<String>(
                initialValue: destination,
                decoration: const InputDecoration(labelText: 'Move to folder'),
                items: [
                  const DropdownMenuItem(value: '', child: Text('Client root')),
                  for (final folder in folders)
                    DropdownMenuItem(
                      value: folder.id,
                      child: Text(_folderPath(folder.id, folders)),
                    ),
                ],
                onChanged: (value) =>
                    setDialog(() => destination = value ?? ''),
              ),
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  onPressed: () async {
                    final name = await _nameDialog(
                      title: 'New destination folder',
                    );
                    if (name == null) return;
                    try {
                      final id = await Docs.createFolder(
                        c,
                        name,
                        parentId: destination,
                        task: task,
                      );
                      setDialog(() => destination = id);
                    } catch (e) {
                      if (mounted)
                        Toaster.of(context).show('Could not create folder: $e');
                    }
                  },
                  icon: const Icon(Icons.create_new_folder_outlined),
                  label: const Text('Create destination folder'),
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, destination),
              child: const Text('Move file'),
            ),
          ],
        ),
      ),
    );
    if (picked == null || picked == doc.folderId) return;
    final folder = folders.where((f) => f.id == picked).firstOrNull;
    final folderPath = folder == null ? '' : _folderPath(folder.id, folders);
    await FirebaseFirestore.instance
        .collection('client_docs')
        .doc(doc.id)
        .update({
          'folderId': picked,
          'folderPath': folderPath,
          'driveStatus': 'pending',
          'updatedAt': FieldValue.serverTimestamp(),
        });
    if (mounted)
      Toaster.of(context).show('File moved. Drive sync may take a minute.');
  }

  List<PopupMenuEntry<String>> _folderActionItems() => const [
    PopupMenuItem(value: 'new', child: Text('New subfolder')),
    PopupMenuItem(value: 'rename', child: Text('Rename folder')),
    PopupMenuItem(value: 'move', child: Text('Move folder')),
  ];

  Future<void> _manageFolder(
    ClientFolder folder,
    List<ClientFolder> folders,
    String action,
  ) async {
    if (action == 'new') {
      final name = await _nameDialog(title: 'New subfolder');
      if (name == null) return;
      try {
        await Docs.createFolder(c, name, parentId: folder.id, task: task);
        if (mounted)
          Toaster.of(context)
              .show('Folder created. Drive sync may take a minute.');
      } catch (e) {
        if (mounted) Toaster.of(context).show('Could not create folder: $e');
      }
      return;
    }
    if (action == 'rename') {
      final name = await _nameDialog(
        title: 'Rename folder',
        initial: folder.name,
      );
      if (name != null)
        await FirebaseFirestore.instance
            .collection('client_folders')
            .doc(folder.id)
            .update({
              'name': name,
              'driveStatus': 'pending',
              'updatedAt': FieldValue.serverTimestamp(),
              'updatedBy': Repo.instance.myEmail,
            });
    } else if (action == 'move' && mounted) {
      final candidates = folders
          .where(
            (f) => f.id != folder.id && !_isChild(f.id, folder.id, folders),
          )
          .toList();
      String parent = folder.parentId;
      final picked = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Move folder'),
          content: StatefulBuilder(
            builder: (ctx, setDialog) => Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                DropdownButtonFormField<String>(
                  initialValue: parent,
                  decoration: const InputDecoration(
                    labelText: 'New parent folder',
                  ),
                  items: [
                    const DropdownMenuItem(
                      value: '',
                      child: Text('Client root'),
                    ),
                    for (final f in candidates)
                      DropdownMenuItem(
                        value: f.id,
                        child: Text(_folderPath(f.id, folders)),
                      ),
                  ],
                  onChanged: (v) => setDialog(() => parent = v ?? ''),
                ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    onPressed: () async {
                      final name = await _nameDialog(
                        title: 'New destination folder',
                      );
                      if (name == null) return;
                      try {
                        final id = await Docs.createFolder(
                          c,
                          name,
                          parentId: parent,
                          task: task,
                        );
                        setDialog(() => parent = id);
                      } catch (e) {
                        if (mounted)
                          Toaster.of(context)
                              .show('Could not create folder: $e');
                      }
                    },
                    icon: const Icon(Icons.create_new_folder_outlined),
                    label: const Text('Create destination folder'),
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, parent),
              child: const Text('Move'),
            ),
          ],
        ),
      );
      if (picked != null)
        await FirebaseFirestore.instance
            .collection('client_folders')
            .doc(folder.id)
            .update({
              'parentId': picked,
              'driveStatus': 'pending',
              'updatedAt': FieldValue.serverTimestamp(),
              'updatedBy': Repo.instance.myEmail,
            });
    }
  }

  bool _isChild(
    String candidateId,
    String ancestorId,
    List<ClientFolder> folders,
  ) {
    var parent =
        folders.where((f) => f.id == candidateId).firstOrNull?.parentId ?? '';
    final seen = <String>{};
    while (parent.isNotEmpty && seen.add(parent)) {
      if (parent == ancestorId) return true;
      parent = folders.where((f) => f.id == parent).firstOrNull?.parentId ?? '';
    }
    return false;
  }

  String _folderPath(String folderId, List<ClientFolder> folders) {
    final names = <String>[];
    final seen = <String>{};
    var cursor = folders.where((f) => f.id == folderId).firstOrNull;
    while (cursor != null && seen.add(cursor.id) && names.length < 20) {
      names.insert(0, cursor.name);
      cursor = folders.where((f) => f.id == cursor!.parentId).firstOrNull;
    }
    return names.isEmpty ? 'Client root' : names.join('  ›  ');
  }

  @override
  Widget build(BuildContext context) => StreamBuilder<List<ClientFolder>>(
    stream: Docs.foldersFor(c.id),
    builder: (context, fs) => StreamBuilder<List<ClientDoc>>(
      stream: Docs.forClient(c.id),
      builder: (context, s) => StreamBuilder<List<ClientTaskUpload>>(
        stream: Docs.taskUploadsFor(c.id, task?.id ?? ''),
        builder: (context, us) {
          final allFolders = fs.data ?? const <ClientFolder>[];
          if (task != null && fs.hasData) {
            final key = '${c.id}:${task!.id}';
            if (_ensuredTaskKey != key) {
              _ensuredTaskKey = key;
              WidgetsBinding.instance.addPostFrameCallback((_) async {
                try {
                  final id = await Docs.ensureTaskFolder(c, task!);
                  if (mounted) {
                    setState(() {
                      _taskFolderId = id;
                      _folderId = id;
                    });
                  }
                } catch (e) {
                  if (mounted) {
                    Toaster.of(context)
                        .show('Could not prepare task folder: $e');
                  }
                }
              });
            }
          }
          // Task Documents browses the same complete client tree. The task
          // filter applies to files, while folder moves can target any client
          // folder (for example FY / ROC Compliance / MGT-7).
          final folders = allFolders;
          if (s.hasData && fs.hasData && !_legacyMigrationStarted) {
            _legacyMigrationStarted = true;
            WidgetsBinding.instance.addPostFrameCallback(
              (_) => _migrateLegacy(s.data!, folders),
            );
          }
          final allDocs = (s.data ?? const <ClientDoc>[])
              .where((d) => task == null || d.taskId == task!.id)
              .toList();
          if (_folderId.isNotEmpty && !allFolders.any((f) => f.id == _folderId))
            _folderId = '';
          final current = allFolders
              .where((f) => f.id == _folderId)
              .firstOrNull;
          final childrenFolders = folders
              .where((f) => f.parentId == _folderId)
              .toList();
          var docs = allDocs
              .where(
                (d) =>
                    d.folderId == _folderId ||
                    (d.folderId.isEmpty && _folderId.isEmpty),
              )
              .toList();
          if (_visibility == 'client')
            docs = docs.where((d) => d.clientVisible).toList();
          if (_visibility == 'office')
            docs = docs.where((d) => !d.clientVisible).toList();
          final q = _search.text.trim().toLowerCase();
          final searchDocs = q.isEmpty
              ? docs
              : allDocs
                    .where(
                      (d) =>
                          <String>[
                            d.name,
                            d.taskName,
                            d.taskPeriod,
                            d.folderName,
                            d.folderPath,
                            if (d.folderId.isNotEmpty)
                              _folderPath(d.folderId, allFolders),
                          ].any((value) => value.toLowerCase().contains(q)) &&
                          (_visibility == 'all' ||
                              (_visibility == 'client' && d.clientVisible) ||
                              (_visibility == 'office' && !d.clientVisible)),
                    )
                    .toList();
          final shownFolders = q.isEmpty
              ? childrenFolders
              : folders
                    .where(
                      (f) => <String>[
                        f.name,
                        f.taskName,
                        f.taskPeriod,
                        _folderPath(f.id, allFolders),
                      ].any((value) => value.toLowerCase().contains(q)),
                    )
                    .toList();
          final lineage = <ClientFolder>[];
          var cursor = current;
          while (cursor != null && lineage.length < 20) {
            lineage.insert(0, cursor);
            cursor = allFolders
                .where((f) => f.id == cursor!.parentId)
                .firstOrNull;
          }
          final uploadTargetId = _uploadFolderOverride ?? _folderId;
          final uploadTarget = uploadTargetId.isEmpty
              ? null
              : allFolders.where((f) => f.id == uploadTargetId).firstOrNull;
          final savePath = uploadTarget == null
              ? (task == null
                    ? 'Client root'
                    : '${task!.name}${task!.periodLabel.isEmpty ? '' : ' / ${task!.periodLabel}'}')
              : _folderPath(uploadTarget.id, allFolders);
          final children = <Widget>[
            Row(
              children: [
                Expanded(
                  child: Text(
                    task == null ? 'Documents' : 'Task documents',
                    style: const TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                if (task != null && _taskFolderId.isNotEmpty)
                  PopupMenuButton<String>(
                    tooltip: 'Task folder options',
                    icon: const Icon(Icons.more_horiz),
                    itemBuilder: (_) => _folderActionItems(),
                    onSelected: (action) {
                      final folder = allFolders
                          .where((f) => f.id == _taskFolderId)
                          .firstOrNull;
                      if (folder != null)
                        _manageFolder(folder, allFolders, action);
                    },
                  ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        TextButton(
                          onPressed: () => setState(() {
                            _folderId = '';
                            _uploadFolderOverride = null;
                          }),
                          child: Text(
                            task == null ? 'All folders' : 'Task root',
                          ),
                        ),
                        for (final f in lineage) ...[
                          const Icon(
                            Icons.chevron_right,
                            size: 18,
                            color: AppColors.textCaption,
                          ),
                          TextButton(
                            onPressed: () => setState(() => _folderId = f.id),
                            child: Text(f.name),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
                TextButton.icon(
                  onPressed: _newFolder,
                  icon: const Icon(Icons.add, size: 19),
                  label: const Text('Create folder'),
                ),
              ],
            ),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _search,
                    onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                      prefixIcon: const Icon(Icons.search),
                      hintText: 'Search files and folders',
                      isDense: true,
                      border: const OutlineInputBorder(),
                      suffixIcon: q.isEmpty
                          ? null
                          : IconButton(
                              tooltip: 'Clear search',
                              icon: const Icon(Icons.clear),
                              onPressed: () => setState(_search.clear),
                            ),
                    ),
                  ),
                ),
              ],
            ),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: _syncDriveFolders,
                icon: const Icon(Icons.sync, size: 18),
                label: const Text('Sync Drive'),
              ),
            ),
            const SizedBox(height: 4),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'all', label: Text('All')),
                ButtonSegment(value: 'client', label: Text('Client-visible')),
                ButtonSegment(value: 'office', label: Text('Office-only')),
              ],
              selected: {_visibility},
              onSelectionChanged: (v) => setState(() => _visibility = v.first),
            ),
            const SizedBox(height: 8),
            if (fs.hasError)
              Text(
                'Could not load folders: ${fs.error}',
                style: const TextStyle(color: AppColors.alertRed),
              ),
            if (q.isNotEmpty && shownFolders.isEmpty && searchDocs.isEmpty)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 12),
                child: Text(
                  'No matching files or folders for “${_search.text.trim()}”.',
                ),
              ),
            if (shownFolders.isNotEmpty)
              LayoutBuilder(
                builder: (context, constraints) {
                  final columns = constraints.maxWidth >= 900
                      ? 4
                      : constraints.maxWidth >= 560
                      ? 3
                      : constraints.maxWidth >= 350
                      ? 2
                      : 1;
                  const gap = 8.0;
                  final cardWidth =
                      (constraints.maxWidth - gap * (columns - 1)) / columns;
                  return Wrap(
                    spacing: gap,
                    runSpacing: gap,
                    children: [
                      for (var i = 0; i < shownFolders.length; i++)
                        SizedBox(
                          width: cardWidth,
                          child: _folderCard(
                            shownFolders[i],
                            folders,
                            allDocs,
                            colorIndex: i,
                            query: q,
                          ),
                        ),
                    ],
                  );
                },
              ),
            if (q.isEmpty &&
                task == null &&
                current == null &&
                folders.isEmpty &&
                docs.isEmpty)
              const Padding(
                padding: EdgeInsets.all(20),
                child: Text(
                  'Create a folder to start organizing this client’s documents.',
                ),
              ),
            if (q.isEmpty &&
                task == null &&
                current == null &&
                folders.isEmpty &&
                docs.isNotEmpty)
              const Padding(
                padding: EdgeInsets.all(8),
                child: Text(
                  'Older files are listed below. New uploads can be filed into folders.',
                ),
              ),
            const SizedBox(height: 12),
            Wrap(
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 8,
              runSpacing: 4,
              children: [
                PopupMenuButton<bool>(
                  tooltip: 'Choose upload visibility',
                  onSelected: (visible) async {
                    final messenger = Toaster.of(context);
                    try {
                      final message = await Docs.pickAndUpload(
                        c,
                        task: task,
                        folder: uploadTarget,
                        folderName: uploadTarget?.name ?? '',
                        folderPath: savePath,
                        visible: visible,
                      );
                      if (message.isNotEmpty) messenger.show(message);
                      setState(() {
                        _folderId = uploadTarget?.id ?? '';
                        _uploadFolderOverride = null;
                      });
                    } catch (e) {
                      messenger.show('Upload failed: $e');
                    }
                  },
                  itemBuilder: (_) => const [
                    PopupMenuItem(
                      value: true,
                      child: Text('Upload for client'),
                    ),
                    PopupMenuItem(
                      value: false,
                      child: Text('Upload for office only'),
                    ),
                  ],
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 10,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.brandBlue,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: const Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          Icons.cloud_upload_outlined,
                          color: Colors.white,
                          size: 19,
                        ),
                        SizedBox(width: 8),
                        Text(
                          'Upload document',
                          style: TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                IconButton(
                  tooltip: 'Choose another folder',
                  onPressed: () => _chooseOtherLocation(allFolders),
                  icon: const Icon(Icons.drive_file_move_outline),
                ),
              ],
            ),
            Text(
              'Saving to: $savePath',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.textCaption,
              ),
            ),
            const SizedBox(height: 4),
            const Text(
              'PDF, Word, Excel or image · up to 10 MB each.',
              style: TextStyle(fontSize: 12, color: AppColors.textCaption),
            ),
            const Divider(height: 22),
            if (task != null) ...[
              const Text(
                'Files received from client',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 4),
              if (us.hasError)
                Text(
                  'Could not load client uploads: ${us.error}',
                  style: const TextStyle(color: AppColors.alertRed),
                )
              else if (!us.hasData)
                const LinearProgressIndicator()
              else if (us.data!.isEmpty)
                const Padding(
                  padding: EdgeInsets.only(bottom: 8),
                  child: Text('No client uploads for this task yet.'),
                )
              else
                for (final file in us.data!)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(
                      Icons.file_download_outlined,
                      color: AppColors.brandBlue,
                    ),
                    title: Text(
                      file.name,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: Text(
                      '${sizeLabel(file.size)} · ${dateLabel(file.createdAt)}',
                    ),
                    trailing: IconButton(
                      tooltip: 'Open client upload',
                      icon: const Icon(Icons.open_in_new),
                      onPressed: () => _openClientTaskUpload(file),
                    ),
                  ),
              const Divider(height: 20),
            ],
            if (s.hasError)
              Text(
                'Could not load documents: ${s.error}',
                style: const TextStyle(color: AppColors.alertRed),
              ),
            if (q.isEmpty && s.hasData && docs.isEmpty)
              Padding(
                padding: const EdgeInsets.all(14),
                child: Text(
                  childrenFolders.isEmpty
                      ? 'No documents in this folder yet.'
                      : 'Choose a folder above or upload files here.',
                ),
              ),
            if (searchDocs.isNotEmpty)
              const Padding(
                padding: EdgeInsets.only(top: 18, bottom: 4),
                child: Text(
                  'Files',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                ),
              ),
            for (final d in searchDocs)
              ListTile(
                contentPadding: EdgeInsets.zero,
                minLeadingWidth: 34,
                leading: Icon(
                  d.name.toLowerCase().endsWith('.pdf')
                      ? Icons.picture_as_pdf_outlined
                      : d.name.toLowerCase().endsWith('.xlsx') ||
                            d.name.toLowerCase().endsWith('.xls')
                      ? Icons.table_chart_outlined
                      : Icons.insert_drive_file_outlined,
                  color: AppColors.brandBlue,
                ),
                title: Text(
                  d.name,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                subtitle: Text(
                  [
                    if (q.isNotEmpty)
                      d.folderId.isNotEmpty
                          ? _folderPath(d.folderId, folders)
                          : task == null
                          ? 'Client root'
                          : '${task!.name}${task!.periodLabel.isEmpty ? '' : ' / ${task!.periodLabel}'}',
                    sizeLabel(d.size),
                    dateLabel(d.createdAt),
                  ].join(' · '),
                  maxLines: q.isNotEmpty ? 2 : 1,
                  overflow: TextOverflow.ellipsis,
                ),
                onTap: q.isEmpty
                    ? null
                    : () => setState(() {
                        _folderId = d.folderId;
                        _search.clear();
                      }),
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    IconButton(
                      visualDensity: VisualDensity.compact,
                      constraints: const BoxConstraints.tightFor(
                        width: 36,
                        height: 40,
                      ),
                      padding: EdgeInsets.zero,
                      tooltip: d.clientVisible
                          ? 'Client-visible — tap to make office-only'
                          : 'Office-only — tap to share with client',
                      icon: Icon(
                        d.clientVisible
                            ? Icons.visibility_outlined
                            : Icons.visibility_off_outlined,
                        color: d.clientVisible
                            ? AppColors.brandBlue
                            : AppColors.textCaption,
                        size: 20,
                      ),
                      onPressed: () => _toggleDocumentVisibility(d),
                    ),
                    IconButton(
                      visualDensity: VisualDensity.compact,
                      constraints: const BoxConstraints.tightFor(
                        width: 36,
                        height: 40,
                      ),
                      padding: EdgeInsets.zero,
                      tooltip: 'Open file',
                      icon: const Icon(Icons.open_in_new, size: 19),
                      onPressed: () => Docs.open(d),
                    ),
                    IconButton(
                      visualDensity: VisualDensity.compact,
                      constraints: const BoxConstraints.tightFor(
                        width: 36,
                        height: 40,
                      ),
                      padding: EdgeInsets.zero,
                      tooltip: 'Move to folder',
                      icon: const Icon(Icons.drive_file_move_outline, size: 20),
                      onPressed: () => _moveDocument(d, allFolders),
                    ),
                    if (widget.me.isAdmin ||
                        widget.me.perms['document.delete'] == 'all')
                      IconButton(
                        visualDensity: VisualDensity.compact,
                        constraints: const BoxConstraints.tightFor(
                          width: 36,
                          height: 40,
                        ),
                        padding: EdgeInsets.zero,
                        tooltip: 'Delete file',
                        icon: const Icon(
                          Icons.delete_outline,
                          size: 20,
                          color: AppColors.alertRed,
                        ),
                        onPressed: () => _deleteDocument(d),
                      ),
                  ],
                ),
              ),
          ];
          if (widget.shrink)
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: children,
            );
          return ListView(
            padding: const EdgeInsets.all(16),
            children: children,
          );
        },
      ),
    ),
  );
}
