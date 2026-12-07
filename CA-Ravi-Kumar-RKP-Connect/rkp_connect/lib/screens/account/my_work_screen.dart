import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/lang.dart';
import '../../app/theme.dart';
import '../../backend/backend.dart';
import '../../backend/session.dart';
import '../../data/account_models.dart';
import '../../widgets/common.dart';
import 'requests_screens.dart' show dateLabel;

/// Which linked client the user is looking at (saved per user).
class ActiveClient {
  static String _key(String uid) => 'active_client_$uid';

  static Future<String?> load(String uid) async {
    try {
      return (await SharedPreferences.getInstance()).getString(_key(uid));
    } catch (_) {
      return null;
    }
  }

  static Future<void> save(String uid, String id) async {
    try {
      await (await SharedPreferences.getInstance()).setString(_key(uid), id);
    } catch (_) {}
  }
}

Accent portalAccent(String s) => switch (s) {
  'documents_awaited' => Accent.orange,
  'filed' || 'completed' || 'completed_invoiced' => Accent.green,
  _ => Accent.blue,
};

/// A page about the linked client(s): loads the links, keeps the chosen
/// client (saved per user) and builds [content] for it. Used as a bottom
/// bar tab ([asTab], no back arrow) or as a pushed screen.
class LinkedClientPage extends StatefulWidget {
  const LinkedClientPage({
    super.key,
    required this.title,
    required this.asTab,
    required this.content,
  });
  final String title;
  final bool asTab;
  final Widget Function(
    String clientId,
    ClientLinks links,
    ValueChanged<String> onPick,
  )
  content;

  @override
  State<LinkedClientPage> createState() => _LinkedClientPageState();
}

class _LinkedClientPageState extends State<LinkedClientPage> {
  Backend? get _b => Session.instance.backend;

  @override
  Widget build(BuildContext context) {
    final b = _b;
    final body = b == null
        ? const SizedBox()
        : StreamBuilder<ClientLinks>(
            stream: b.myLinks(),
            builder: (context, ls) {
              final links = ls.data;
              if (links == null)
                return const Center(child: CircularProgressIndicator());
              if (!links.isLinked) {
                return const EmptyState(
                  icon: Icons.link_off,
                  title: 'You are not linked with any client',
                  message:
                      'Go to Profile > Account linking to send a link request.',
                );
              }
              return ListView(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
                children: [
                  for (final id in links.ids)
                    Card(
                      margin: const EdgeInsets.only(bottom: 10),
                      clipBehavior: Clip.antiAlias,
                      child: ExpansionTile(
                        // Not a PageStorageKey: widgets inside (the search
                        // field's scroll, folder tiles) would share its
                        // storage slot and read its bool as a scroll offset.
                        key: ValueKey('${widget.title}:$id'),
                        leading: const Icon(
                          Icons.business_outlined,
                          color: AppColors.brandBlue,
                        ),
                        title: Text(
                          (links.names[id] ?? '').trim().isEmpty
                              ? tr('Client record')
                              : links.names[id]!.trim(),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontWeight: FontWeight.w700),
                        ),
                        subtitle: Text(
                          widget.title == 'My Work'
                              ? tr('View tasks and their status')
                              : tr('Browse shared documents'),
                        ),
                        children: [
                          Padding(
                            padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                            child: widget.content(id, links, (_) {}),
                          ),
                        ],
                      ),
                    ),
                ],
              );
            },
          );
    if (!widget.asTab) return InnerScaffold(title: widget.title, body: body);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TabTitle(widget.title),
        Expanded(child: body),
      ],
    );
  }
}

/// Client portal (Phase 4): the work the office is doing for the linked
/// client(s), with client-visible statuses, messages from the office and
/// shared documents. Never shows fees, internal notes or staff names (the
/// office copies only client-safe fields into portal_tasks / portal_docs).
class MyWorkScreen extends StatelessWidget {
  const MyWorkScreen({super.key, this.asTab = false});
  final bool asTab;

  @override
  Widget build(BuildContext context) => LinkedClientPage(
    title: 'My Work',
    asTab: asTab,
    content: (id, links, pick) => _ClientWork(clientId: id),
  );
}

/// Client name for [id]: the saved link name, else the name on its tasks.
String linkedName(ClientLinks links, String id, List<PortalTask> tasks) {
  final n = (links.names[id] ?? '').trim();
  if (n.isNotEmpty) return n;
  for (final t in tasks) {
    if (t.clientId == id && t.clientName.trim().isNotEmpty)
      return t.clientName.trim();
  }
  return tr('Client record');
}

/// Shown when the office data cannot be read. The small code helps the
/// office find the cause (e.g. permission-denied).
Widget portalError(String title, Object? e) {
  final code = e is BackendError ? e.message : (e?.toString() ?? '');
  final m = RegExp(r'\[[^\]]*/([a-z-]+)\]').firstMatch(code);
  return Column(
    children: [
      EmptyState(
        icon: Icons.cloud_off,
        title: title,
        message:
            'Please check your internet and try again, or call the office.',
      ),
      if (code.isNotEmpty)
        Text(
          '${tr('Code')}: ${m?.group(1) ?? code.split('\n').first}',
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 11, color: AppColors.textCaption),
        ),
    ],
  );
}

Widget portalSection(String t) => Padding(
  padding: const EdgeInsets.fromLTRB(2, 18, 2, 8),
  child: Text(
    tr(t),
    style: const TextStyle(
      fontSize: 15,
      fontWeight: FontWeight.w700,
      color: AppColors.textPrimary,
    ),
  ),
);

/// The client's name, or chips to switch when several clients are linked.
class ClientSwitcher extends StatelessWidget {
  const ClientSwitcher({
    super.key,
    required this.clientId,
    required this.links,
    required this.onPick,
    required this.nameOf,
  });
  final String clientId;
  final ClientLinks links;
  final ValueChanged<String> onPick;
  final String Function(String) nameOf;

  @override
  Widget build(BuildContext context) {
    if (links.ids.length == 1) {
      return Row(
        children: [
          const Icon(Icons.verified, color: AppColors.brandGreen, size: 20),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              nameOf(clientId),
              style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
            ),
          ),
        ],
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          tr('Choose whose work to see:'),
          style: const TextStyle(color: AppColors.textSecondary),
        ),
        const SizedBox(height: 6),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (final id in links.ids)
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(nameOf(id)),
                    selected: id == clientId,
                    onSelected: (_) => onPick(id),
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

class _ClientWork extends StatelessWidget {
  const _ClientWork({required this.clientId});
  final String clientId;

  @override
  Widget build(BuildContext context) {
    final b = Session.instance.backend!;
    return StreamBuilder<List<PortalTask>>(
      stream: b.portalTasks(clientId),
      builder: (context, ts) {
        final tasks = ts.data ?? const <PortalTask>[];
        final loading = !ts.hasData && !ts.hasError;
        final open = tasks.where((t) => !t.done).toList()
          ..sort(
            (a, b) => (a.dueDate ?? DateTime(2100)).compareTo(
              b.dueDate ?? DateTime(2100),
            ),
          );
        final done = tasks.where((t) => t.done).toList()
          ..sort(
            (a, b) => (b.completedDate ?? b.updatedAt ?? DateTime(0)).compareTo(
              a.completedDate ?? a.updatedAt ?? DateTime(0),
            ),
          );
        final orderedTasks = [...open, ...done];

        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (ts.hasError)
              portalError('Could not load your work', ts.error)
            else if (loading)
              const Padding(
                padding: EdgeInsets.all(32),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (tasks.isEmpty)
              const EmptyState(
                icon: Icons.work_outline,
                title: 'No work to show yet',
                message: 'When the office starts your work, its status will show here.',
              )
            else
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Column(
                  children: [
                    for (final t in orderedTasks)
                      _TaskCard(t: t, clientId: clientId),
                  ],
                ),
              ),
          ],
        );
      },
    );
  }
}

/// All documents the office shared with the linked client, grouped by
/// service (Ravi: "My Documents" tab, service-wise).
class MyDocumentsScreen extends StatelessWidget {
  const MyDocumentsScreen({super.key, this.asTab = false});
  final bool asTab;

  @override
  Widget build(BuildContext context) => LinkedClientPage(
    title: 'Documents',
    asTab: asTab,
    content: (id, links, pick) => _ClientDocs(clientId: id),
  );
}

class _ClientDocs extends StatefulWidget {
  const _ClientDocs({required this.clientId});
  final String clientId;

  @override
  State<_ClientDocs> createState() => _ClientDocsState();
}

class _ClientDocsState extends State<_ClientDocs> {
  final _search = TextEditingController();

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final b = Session.instance.backend!;
    return StreamBuilder<List<PortalFolder>>(
      stream: b.portalFolders(widget.clientId),
      builder: (context, fs) => StreamBuilder<List<PortalDoc>>(
        stream: b.portalDocs(widget.clientId),
        builder: (context, ds) => StreamBuilder<List<PortalTask>>(
          stream: b.portalTasks(widget.clientId),
          builder: (context, ts) {
            final docs = ds.data ?? const <PortalDoc>[];
            final tasks = ts.data ?? const <PortalTask>[];
            final byId = {for (final t in tasks) t.id: t};
            final roots = <String, _PortalFolderNode>{};
            for (final folder in fs.data ?? const <PortalFolder>[]) {
              final rawPath = folder.path.trim();
              final parts = rawPath.isEmpty
                  ? [folder.name]
                  : rawPath
                        .split(RegExp(r'\s*(?:/|›|>)\s*'))
                        .map((s) => s.trim())
                        .where(
                          (s) =>
                              s.isNotEmpty && s.toLowerCase() != 'client root',
                        )
                        .toList();
              if (parts.isEmpty) continue;
              var node = roots.putIfAbsent(
                parts.first,
                () => _PortalFolderNode(parts.first),
              );
              for (final name in parts.skip(1)) {
                node = node.folders.putIfAbsent(
                  name,
                  () => _PortalFolderNode(name),
                );
              }
            }
            for (final d in docs) {
              final t = byId[d.taskId];
              final raw = d.folderPath.trim().isNotEmpty
                  ? d.folderPath.trim()
                  : d.folderName.trim();
              final path = raw.isEmpty
                  ? <String>[]
                  : raw
                        .split(RegExp(r'\s*(?:/|›|>)\s*'))
                        .map((s) => s.trim())
                        .where(
                          (s) =>
                              s.isNotEmpty && s.toLowerCase() != 'client root',
                        )
                        .toList();
              final parts = path;
              if (parts.isEmpty && t != null) {
                final year = t.fy.trim().isNotEmpty
                    ? t.fy.trim()
                    : t.periodLabel.trim();
                if (year.isNotEmpty) {
                  parts.add(
                    year.toLowerCase().startsWith('fy ') ? year : 'FY $year',
                  );
                }
                if (t.serviceName.trim().isNotEmpty)
                  parts.add(t.serviceName.trim());
                if (t.name.trim().isNotEmpty) parts.add(t.name.trim());
              }
              if (parts.isEmpty) parts.add('Other documents');
              var node = roots.putIfAbsent(
                parts.first,
                () => _PortalFolderNode(parts.first),
              );
              for (final name in parts.skip(1)) {
                node = node.folders.putIfAbsent(
                  name,
                  () => _PortalFolderNode(name),
                );
              }
              node.files.add(d);
            }
            final sortedRoots = roots.values.toList()
              ..sort(
                (a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()),
              );
            final query = _search.text.trim().toLowerCase();
            final searchResults = <Widget>[];
            void collectMatches(
              _PortalFolderNode node,
              List<String> parentPath,
            ) {
              final path = [...parentPath, node.name];
              final fullPath = path.join(' / ');
              if (node.name.toLowerCase().contains(query)) {
                searchResults.add(
                  _PortalFolderSearchTile(node: node, path: path, tasks: byId),
                );
              }
              for (final file in node.files) {
                if (file.name.toLowerCase().contains(query) ||
                    fullPath.toLowerCase().contains(query)) {
                  searchResults.add(
                    PortalDocTile(
                      d: file,
                      task: byId[file.taskId],
                      location: fullPath,
                    ),
                  );
                }
              }
              for (final folder in node.folders.values) {
                collectMatches(folder, path);
              }
            }

            if (query.isNotEmpty) {
              for (final root in sortedRoots) {
                collectMatches(root, const []);
              }
            }
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(
                  padding: const EdgeInsets.only(top: 8, bottom: 10),
                  child: TextField(
                    controller: _search,
                    onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                      hintText: tr('Search files and folders'),
                      prefixIcon: const Icon(Icons.search),
                      suffixIcon: query.isEmpty
                          ? null
                          : IconButton(
                              tooltip: tr('Clear search'),
                              onPressed: () {
                                _search.clear();
                                setState(() {});
                              },
                              icon: const Icon(Icons.close),
                            ),
                      border: const OutlineInputBorder(),
                      isDense: true,
                    ),
                  ),
                ),
                if (fs.hasError)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: portalError('Could not load folders', fs.error),
                  )
                else if (!fs.hasData)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 8),
                    child: LinearProgressIndicator(),
                  ),
                if (ds.hasError)
                  portalError('Could not load your documents', ds.error)
                else if (!ds.hasData || !ts.hasData)
                  const Padding(
                    padding: EdgeInsets.all(32),
                    child: Center(child: CircularProgressIndicator()),
                  )
                else if (docs.isEmpty && roots.isEmpty)
                  const EmptyState(
                    icon: Icons.folder_open_outlined,
                    title: 'No documents yet',
                    message: 'Documents the office shares with you (returns, challans, certificates) will show here.',
                  )
                else
                  AppCard(
                    padding: const EdgeInsets.symmetric(vertical: 4),
                    child: Column(
                      children: [
                        if (query.isEmpty)
                          for (final node in sortedRoots)
                            _PortalFolderTile(node: node, tasks: byId)
                        else if (searchResults.isEmpty)
                          Padding(
                            padding: const EdgeInsets.all(16),
                            child: Text(tr('No matching files or folders')),
                          )
                        else
                          ...searchResults,
                      ],
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}

class _PortalFolderNode {
  _PortalFolderNode(this.name);
  final String name;
  final Map<String, _PortalFolderNode> folders = {};
  final List<PortalDoc> files = [];
}

class _PortalFolderTile extends StatelessWidget {
  const _PortalFolderTile({required this.node, required this.tasks});
  final _PortalFolderNode node;
  final Map<String, PortalTask> tasks;

  @override
  Widget build(BuildContext context) {
    final folders = node.folders.values.toList()
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    final files = node.files.toList()
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    return ExpansionTile(
      leading: const Icon(Icons.folder_outlined, color: AppColors.brandBlue),
      title: Text(
        node.name,
        style: const TextStyle(fontWeight: FontWeight.w600),
      ),
      subtitle: Text('${folders.length} folders · ${files.length} files'),
      childrenPadding: const EdgeInsets.only(left: 10),
      children: [
        for (final folder in folders)
          _PortalFolderTile(node: folder, tasks: tasks),
        for (final file in files)
          PortalDocTile(d: file, task: tasks[file.taskId]),
      ],
    );
  }
}

class _PortalFolderSearchTile extends StatelessWidget {
  const _PortalFolderSearchTile({
    required this.node,
    required this.path,
    required this.tasks,
  });
  final _PortalFolderNode node;
  final List<String> path;
  final Map<String, PortalTask> tasks;

  @override
  Widget build(BuildContext context) {
    final folders = node.folders.values.toList()
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    final files = node.files.toList()
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
    return ExpansionTile(
      leading: const Icon(Icons.folder_outlined, color: AppColors.brandBlue),
      title: Text(
        node.name,
        style: const TextStyle(fontWeight: FontWeight.w600),
      ),
      subtitle: Text(path.join(' / ')),
      childrenPadding: const EdgeInsets.only(left: 10),
      children: [
        for (final folder in folders)
          _PortalFolderTile(node: folder, tasks: tasks),
        for (final file in files)
          PortalDocTile(
            d: file,
            task: tasks[file.taskId],
            location: path.join(' / '),
          ),
      ],
    );
  }
}

class _TaskCard extends StatelessWidget {
  const _TaskCard({required this.t, required this.clientId});
  final PortalTask t;
  final String clientId;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: AppCard(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      onTap: () => Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => PortalTaskDetailScreen(clientId: clientId, task: t),
        ),
      ),
      child: Row(
        children: [
          Icon(
            t.done ? Icons.check_circle_outline : Icons.work_outline,
            color: t.done ? AppColors.brandGreen : AppColors.brandBlue,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  t.title,
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 3),
                Text(
                  [
                    if (t.fy.trim().isNotEmpty) '${tr('FY')} ${t.fy.trim()}',
                    if (!t.done && t.dueDate != null)
                      '${tr('Due')} ${dateLabel(t.dueDate!)}',
                    if (t.done && t.completedDate != null)
                      '${tr('Completed on')} ${dateLabel(t.completedDate!)}',
                  ].join(' · '),
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: AppColors.textSecondary,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          StatusBadge(
            label: portalStatusLabel(t.status),
            accent: portalAccent(t.status),
          ),
          const SizedBox(width: 4),
          const Icon(
            Icons.chevron_right,
            color: AppColors.textCaption,
            size: 20,
          ),
        ],
      ),
    ),
  );
}

class PortalTaskDetailScreen extends StatefulWidget {
  const PortalTaskDetailScreen({
    super.key,
    required this.clientId,
    required this.task,
  });
  final String clientId;
  final PortalTask task;

  @override
  State<PortalTaskDetailScreen> createState() => _PortalTaskDetailScreenState();
}

class _PortalTaskDetailScreenState extends State<PortalTaskDetailScreen> {
  bool _uploading = false;
  double _progress = 0;

  Future<void> _pickAndUpload() async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      final picked = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: AttachmentRules.extensions,
      );
      if (picked.isEmpty || !mounted) return;
      for (final f in picked) {
        final size = await f.xFile.length();
        final invalid = AttachmentRules.validate(f.name, size);
        if (invalid != null) {
          messenger.showSnackBar(SnackBar(content: Text(invalid)));
          continue;
        }
        final attachment = PickedAttachment(
          name: f.name,
          sizeBytes: size,
          contentType: AttachmentRules.contentTypeFor(f.name),
          path: f.path,
          readBytes: () => f.xFile.readAsBytes(),
        );
        setState(() {
          _uploading = true;
          _progress = 0;
        });
        await Session.instance.backend!.uploadPortalTaskDocument(
          widget.clientId,
          widget.task,
          attachment,
          onProgress: (value) {
            if (mounted) setState(() => _progress = value);
          },
        );
      }
      if (mounted) {
        messenger.showSnackBar(
          const SnackBar(content: Text('Document sent to the office.')),
        );
      }
    } on BackendError catch (e) {
      if (mounted)
        messenger.showSnackBar(SnackBar(content: Text(tr(e.message))));
    } catch (_) {
      if (mounted) {
        messenger.showSnackBar(
          const SnackBar(
            content: Text('Could not send the document. Please try again.'),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _openUpload(PortalTaskUpload file) async {
    try {
      final url = await Session.instance.backend!.portalTaskUploadUrl(file);
      if (url.isNotEmpty) {
        await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not open this file.')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final backend = Session.instance.backend!;
    return InnerScaffold(
      title: widget.task.title,
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        children: [
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        widget.task.title,
                        style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    StatusBadge(
                      label: portalStatusLabel(widget.task.status),
                      accent: portalAccent(widget.task.status),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  [
                    if (widget.task.fy.trim().isNotEmpty)
                      '${tr('FY')} ${widget.task.fy.trim()}',
                    if (widget.task.dueDate != null)
                      '${tr('Due')} ${dateLabel(widget.task.dueDate!)}',
                    if (widget.task.completedDate != null)
                      '${tr('Completed on')} ${dateLabel(widget.task.completedDate!)}',
                  ].join(' · '),
                  style: const TextStyle(color: AppColors.textSecondary),
                ),
              ],
            ),
          ),
          if (widget.task.note.trim().isNotEmpty) ...[
            portalSection('Message from office'),
            AppCard(child: Text(widget.task.note.trim())),
          ],
          portalSection('Documents from office'),
          StreamBuilder<List<PortalDoc>>(
            stream: backend.portalDocs(widget.clientId),
            builder: (context, snap) {
              if (snap.hasError)
                return portalError('Could not load task documents', snap.error);
              if (!snap.hasData)
                return const Center(child: CircularProgressIndicator());
              final files = snap.data!
                  .where((d) => d.taskId == widget.task.id)
                  .toList();
              if (files.isEmpty)
                return const Text('No documents shared for this task yet.');
              return AppCard(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Column(
                  children: [
                    for (final file in files)
                      PortalDocTile(d: file, task: widget.task),
                  ],
                ),
              );
            },
          ),
          if (widget.task.status == 'documents_awaited') ...[
            portalSection('Send a requested document'),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    widget.task.note.trim().isNotEmpty
                        ? 'Upload the document mentioned in the office message above.'
                        : 'The office is waiting for documents for this work.',
                  ),
                  const SizedBox(height: 12),
                  if (_uploading) ...[
                    LinearProgressIndicator(
                      value: _progress > 0 ? _progress : null,
                    ),
                    const SizedBox(height: 8),
                  ],
                  FilledButton.icon(
                    onPressed: _uploading ? null : _pickAndUpload,
                    icon: _uploading
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.upload_file),
                    label: Text(_uploading ? 'Uploading…' : 'Choose document'),
                  ),
                  const SizedBox(height: 6),
                  const Text(
                    'PDF, Word, Excel or image · file size follows your app limit.',
                    style: TextStyle(
                      fontSize: 12,
                      color: AppColors.textCaption,
                    ),
                  ),
                ],
              ),
            ),
          ],
          portalSection('Documents you sent'),
          StreamBuilder<List<PortalTaskUpload>>(
            stream: backend.portalTaskUploads(widget.clientId, widget.task.id),
            builder: (context, snap) {
              if (snap.hasError)
                return portalError('Could not load your uploads', snap.error);
              if (!snap.hasData)
                return const Center(child: CircularProgressIndicator());
              if (snap.data!.isEmpty)
                return const Text('No documents sent for this task.');
              return AppCard(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Column(
                  children: [
                    for (final file in snap.data!)
                      ListTile(
                        leading: const Icon(
                          Icons.insert_drive_file_outlined,
                          color: AppColors.brandBlue,
                        ),
                        title: Text(
                          file.name,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(
                          '${(file.sizeBytes / 1024).ceil()} KB · ${dateLabel(file.createdAt ?? DateTime.now())}',
                        ),
                        trailing: IconButton(
                          tooltip: 'Open document',
                          icon: const Icon(Icons.open_in_new),
                          onPressed: () => _openUpload(file),
                        ),
                      ),
                  ],
                ),
              );
            },
          ),
        ],
      ),
    );
  }
}

class PortalDocTile extends StatelessWidget {
  const PortalDocTile({
    super.key,
    required this.d,
    this.dense = false,
    this.task,
    this.location = '',
  });
  final PortalDoc d;
  final bool dense;
  final String location;

  /// When set, the subtitle also names the task period (My Documents).
  final PortalTask? task;

  Future<void> _open(BuildContext context) async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      final url = await Session.instance.backend!.portalDocUrl(d);
      if (url.isEmpty) return;
      await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
    } on BackendError catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(tr(e.message))));
    } catch (_) {
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            tr(
              'Could not open the document. Please try again, or call the office.',
            ),
          ),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) => ListTile(
    dense: dense,
    contentPadding: EdgeInsets.symmetric(horizontal: dense ? 0 : 12),
    leading: Icon(
      d.name.toLowerCase().endsWith('.pdf')
          ? Icons.picture_as_pdf_outlined
          : Icons.insert_drive_file_outlined,
      color: AppColors.brandBlue,
    ),
    title: Text(d.name, maxLines: 1, overflow: TextOverflow.ellipsis),
    subtitle: Text(
      [
        if (location.trim().isNotEmpty)
          location.trim()
        else if (task != null && task!.periodLabel.trim().isNotEmpty)
          task!.periodLabel.trim(),
        if (d.sizeBytes > 0) AttachmentRules.sizeLabel(d.sizeBytes),
        if (d.createdAt != null) dateLabel(d.createdAt!),
      ].join(' · '),
    ),
    trailing: IconButton(
      tooltip: tr('Download'),
      icon: const Icon(Icons.download_outlined, color: AppColors.brandBlue),
      onPressed: () => _open(context),
    ),
    onTap: () => _open(context),
  );
}

/// Home (verified user): opens My Work. Shown only when the account is
/// linked to a client record.
class MyWorkBanner extends StatelessWidget {
  const MyWorkBanner({super.key});

  @override
  Widget build(BuildContext context) {
    final b = Session.instance.backend;
    if (b == null) return const SizedBox.shrink();
    return StreamBuilder<ClientLinks>(
      stream: b.myLinks(),
      builder: (context, s) {
        if (!(s.data?.isLinked ?? false)) return const SizedBox.shrink();
        return Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          child: AppCard(
            color: AppColors.brandGreenSoft,
            onTap: () => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => const MyWorkScreen())),
            child: Row(
              children: [
                const IconTile(
                  icon: Icons.work_outline,
                  accent: Accent.green,
                  size: 44,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        tr('My Work'),
                        style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        tr('Status of your work and documents from the office'),
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.chevron_right, color: AppColors.brandGreen),
              ],
            ),
          ),
        );
      },
    );
  }
}
