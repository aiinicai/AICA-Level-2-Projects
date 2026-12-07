import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

import '../../app/lang.dart';
import '../../app/assets.dart';
import '../../app/theme.dart';
import '../../backend/scanner.dart';
import '../../data/account_models.dart';
import '../../widgets/common.dart';
import '../request_gate.dart';

/// Tools > Document Scanner (Ravi, 29 Nov 2026). Scan pages (or pick a photo
/// from the gallery), then save to the phone or share as PDF or images, or
/// send them to us in a new request.
class DocScannerScreen extends StatefulWidget {
  const DocScannerScreen({super.key, this.autoStart = false});

  /// Opened from the Scan button in the bottom bar: start the camera at once.
  final bool autoStart;

  @override
  State<DocScannerScreen> createState() => _DocScannerScreenState();
}

class _DocScannerScreenState extends State<DocScannerScreen> {
  final _pages = <Uint8List>[];
  bool _pdf = true;
  bool _busy = false;

  int get _bytes => _pages.fold(0, (a, p) => a + p.length);

  @override
  void initState() {
    super.initState();
    if (widget.autoStart) WidgetsBinding.instance.addPostFrameCallback((_) => _scan());
  }

  Future<void> _scan() async {
    setState(() => _busy = true);
    try {
      final pages = await DocScanner.scan();
      if (pages != null && mounted) setState(() => _pages.addAll(pages));
    } catch (_) {
      _snack('Scanner could not start on this phone. You can still attach a photo or PDF in the request form.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _snack(String t) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(tr(t))));

  /// The scan as files: one PDF, or one JPEG per page.
  Future<List<PickedAttachment>> _files() async {
    final stamp = DocScanner.fileStamp();
    if (_pdf) {
      final bytes = await DocScanner.toPdf(_pages);
      return [await DocScanner.asAttachment(bytes, 'Scan_$stamp.pdf', 'application/pdf')];
    }
    return [for (var i = 0; i < _pages.length; i++) await DocScanner.asAttachment(_pages[i], 'Scan_${stamp}_${i + 1}.jpg', 'image/jpeg')];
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
    final files = await _files();
    var saved = 0;
    for (final f in files) {
      if (await DocScanner.saveToPhone(Uint8List.fromList(await f.readBytes()), f.name, f.contentType)) saved++;
    }
    if (saved > 0) _snack('Saved to your phone.');
  });

  Future<void> _share() => _run(() async => DocScanner.share(await _files()));

  Future<void> _request() => _run(() async {
    final files = await _files();
    if (mounted) await startRequestAssistance(context, files: files);
  });

  @override
  Widget build(BuildContext context) {
    return InnerScaffold(
      title: 'Document Scanner',
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        children: [
          AppCard(
            color: AppColors.brandBlueSoft,
            child: Text(
              tr(
                'Scan bills, PAN, Aadhaar, notices or any paper. The scanner finds the page edges, straightens it and makes it clear. You can also pick a photo from the gallery.',
              ),
              style: const TextStyle(fontSize: 13.5, height: 1.5, color: AppColors.textSecondary),
            ),
          ),
          const SizedBox(height: 14),
          FilledButton.icon(
            onPressed: _busy ? null : _scan,
            icon: const Icon(Icons.document_scanner_outlined),
            label: Text(tr(_pages.isEmpty ? 'Scan document' : 'Scan more pages')),
          ),
          if (_busy)
            const Padding(
              padding: EdgeInsets.all(16),
              child: Center(child: CircularProgressIndicator()),
            ),
          if (_pages.isNotEmpty) ...[
            SectionHeader(title: '${_pages.length} ${tr(_pages.length == 1 ? 'page' : 'pages')} · ${AttachmentRules.sizeLabel(_bytes)}'),
            SizedBox(
              height: 170,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: _pages.length,
                separatorBuilder: (_, _) => const SizedBox(width: 10),
                itemBuilder: (_, i) => Stack(
                  children: [
                    ClipRRect(
                      borderRadius: BorderRadius.circular(10),
                      child: Image.memory(_pages[i], height: 170, width: 120, fit: BoxFit.cover),
                    ),
                    Positioned(
                      right: 2,
                      top: 2,
                      child: IconButton.filledTonal(
                        visualDensity: VisualDensity.compact,
                        tooltip: tr('Remove'),
                        icon: const Icon(Icons.close, size: 18),
                        onPressed: _busy ? null : () => setState(() => _pages.removeAt(i)),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),
            SegmentedButton<bool>(
              segments: [
                ButtonSegment(value: true, label: Text(tr('One PDF')), icon: const Icon(Icons.picture_as_pdf_outlined)),
                ButtonSegment(value: false, label: Text(tr('Images (JPG)')), icon: const Icon(Icons.image_outlined)),
              ],
              selected: {_pdf},
              onSelectionChanged: (v) => setState(() => _pdf = v.first),
            ),
            const SizedBox(height: 14),
            if (!SharedTools.officeMode) ...[
              FilledButton.icon(
                onPressed: _busy ? null : _request,
                icon: const Icon(Icons.send_outlined),
                label: Text(tr('Send to us in a request')),
              ),
              const SizedBox(height: 10),
            ],
            OutlinedButton.icon(
              onPressed: _busy ? null : _save,
              icon: const Icon(Icons.download_outlined),
              label: Text(tr('Save to phone')),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(onPressed: _busy ? null : _share, icon: const Icon(Icons.share_outlined), label: Text(tr('Share'))),
          ],
        ],
      ),
    );
  }
}
