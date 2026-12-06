import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

import '../app/theme.dart';
import '../data/models.dart';
import '../data/scanner.dart';
import '../widgets/common.dart';
import '../widgets/toast.dart';

/// Scan papers (phone camera) or join photos (computer) into one PDF or
/// images, then save, or share to WhatsApp, email and other apps.
class ScannerScreen extends StatefulWidget {
  const ScannerScreen({super.key, this.autoStart = false});

  /// Opened from the Scan button: start the camera at once.
  final bool autoStart;

  @override
  State<ScannerScreen> createState() => _ScannerScreenState();
}

class _ScannerScreenState extends State<ScannerScreen> {
  final _pages = <Uint8List>[];
  bool _pdf = true;
  bool _busy = false;
  final _name = TextEditingController();

  int get _bytes => _pages.fold(0, (a, p) => a + p.length);

  @override
  void initState() {
    super.initState();
    if (widget.autoStart && DocScanner.canUseCamera) WidgetsBinding.instance.addPostFrameCallback((_) => _add(DocScanner.scan));
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _snack(String t) => showToast(context, t);

  Future<void> _add(Future<List<Uint8List>?> Function() source) async {
    setState(() => _busy = true);
    try {
      final pages = await source();
      if (pages != null && mounted) setState(() => _pages.addAll(pages));
    } catch (_) {
      _snack('Could not open the scanner. Try "Add photos" instead.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String get _base {
    final n = _name.text.trim().replaceAll(RegExp(r'[^A-Za-z0-9 _\-]'), '').replaceAll(' ', '_');
    return n.isEmpty ? 'Scan_${DocScanner.fileStamp()}' : n;
  }

  /// The scan as files: one PDF, or one JPEG per page.
  Future<List<(Uint8List, String, String)>> _files() async {
    final base = _base;
    if (_pdf) return [(await DocScanner.toPdf(_pages), '$base.pdf', 'application/pdf')];
    return [for (var i = 0; i < _pages.length; i++) (_pages[i], _pages.length == 1 ? '$base.jpg' : '${base}_${i + 1}.jpg', 'image/jpeg')];
  }

  Future<void> _run(Future<void> Function() job) async {
    if (_pages.isEmpty) return;
    setState(() => _busy = true);
    try {
      await job();
    } catch (_) {
      _snack('Something went wrong. Please try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _save() => _run(() async {
    var saved = 0;
    for (final f in await _files()) {
      if (await DocScanner.save(f.$1, f.$2, f.$3)) saved++;
    }
    if (saved > 0) _snack('Saved.');
  });

  Future<void> _share() => _run(() async => DocScanner.share(await _files()));

  @override
  Widget build(BuildContext context) {
    final camera = DocScanner.canUseCamera;
    return InnerScaffold(
      title: 'Document Scanner',
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 640),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
            children: [
              AppCard(
                color: AppColors.brandBlueSoft,
                child: Text(
                  camera
                      ? 'Scan bills, PAN, Aadhaar, notices or any paper. The scanner finds the page edges, straightens it and makes it clear. '
                            'Then save it, or share it on WhatsApp or email.'
                      : 'Add photos of documents. They are made smaller and can be joined into one PDF, ready to download or share. '
                            '(The camera scanner is in the RKP Desk phone app.)',
                  style: const TextStyle(fontSize: 13.5, height: 1.5, color: AppColors.textSecondary),
                ),
              ),
              const SizedBox(height: 14),
              if (camera) ...[
                FilledButton.icon(
                  onPressed: _busy ? null : () => _add(DocScanner.scan),
                  icon: const Icon(Icons.document_scanner_outlined),
                  label: Text(_pages.isEmpty ? 'Scan document' : 'Scan more pages'),
                ),
                const SizedBox(height: 10),
              ],
              (camera ? OutlinedButton.icon : FilledButton.icon)(
                onPressed: _busy ? null : () => _add(DocScanner.pickImages),
                icon: const Icon(Icons.add_photo_alternate_outlined),
                label: Text(_pages.isEmpty ? 'Add photos' : 'Add more photos'),
              ),
              if (_busy)
                const Padding(
                  padding: EdgeInsets.all(16),
                  child: Center(child: CircularProgressIndicator()),
                ),
              if (_pages.isNotEmpty) ...[
                SectionHeader(title: '${_pages.length} ${_pages.length == 1 ? 'page' : 'pages'} · ${sizeLabel(_bytes)}'),
                SizedBox(
                  height: 170,
                  child: ReorderableListView.builder(
                    scrollDirection: Axis.horizontal,
                    buildDefaultDragHandles: true,
                    itemCount: _pages.length,
                    onReorderItem: (a, b) => setState(() => _pages.insert(b, _pages.removeAt(a))),
                    itemBuilder: (_, i) => Padding(
                      key: ObjectKey(_pages[i]),
                      padding: const EdgeInsets.only(right: 10),
                      child: Stack(
                        children: [
                          ClipRRect(
                            borderRadius: BorderRadius.circular(10),
                            child: Image.memory(_pages[i], height: 170, width: 120, fit: BoxFit.cover),
                          ),
                          Positioned(
                            left: 6,
                            bottom: 6,
                            child: CircleAvatar(
                              radius: 11,
                              backgroundColor: AppColors.brandBlue,
                              child: Text('${i + 1}', style: const TextStyle(fontSize: 11, color: Colors.white)),
                            ),
                          ),
                          Positioned(
                            right: 2,
                            top: 2,
                            child: IconButton.filledTonal(
                              visualDensity: VisualDensity.compact,
                              tooltip: 'Remove',
                              icon: const Icon(Icons.close, size: 18),
                              onPressed: _busy ? null : () => setState(() => _pages.removeAt(i)),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 6),
                const Text('Long-press a page to move it.', style: TextStyle(fontSize: 12, color: AppColors.textCaption)),
                const SizedBox(height: 14),
                TextField(
                  controller: _name,
                  decoration: const InputDecoration(labelText: 'File name (optional)', hintText: 'e.g. Sharma_GST_Nov'),
                ),
                const SizedBox(height: 14),
                SegmentedButton<bool>(
                  segments: const [
                    ButtonSegment(value: true, label: Text('One PDF'), icon: Icon(Icons.picture_as_pdf_outlined)),
                    ButtonSegment(value: false, label: Text('Images (JPG)'), icon: Icon(Icons.image_outlined)),
                  ],
                  selected: {_pdf},
                  onSelectionChanged: (v) => setState(() => _pdf = v.first),
                ),
                const SizedBox(height: 14),
                FilledButton.icon(
                  onPressed: _busy ? null : _share,
                  icon: const Icon(Icons.share_outlined),
                  label: Text(camera ? 'Send (WhatsApp, email, Drive…)' : 'Share'),
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: _busy ? null : _save,
                  icon: const Icon(Icons.download_outlined),
                  label: Text(camera ? 'Save to phone' : 'Download'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
