import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:google_mlkit_document_scanner/google_mlkit_document_scanner.dart';
import 'package:image/image.dart' as img;
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:share_plus/share_plus.dart';

/// Document scanner for office staff (same as in RKP Connect).
/// Phone: Google's on-device scanner (finds edges, straightens, cleans up).
/// Computer (web): pick photos, which are shrunk and joined into a PDF.
class DocScanner {
  DocScanner._();

  /// The camera scanner works only in the Android app.
  static bool get canUseCamera => !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  /// Opens the camera scanner. Returns compressed JPEG pages, or null if cancelled.
  static Future<List<Uint8List>?> scan({int maxPages = 30}) async {
    final scanner = DocumentScanner(
      options: DocumentScannerOptions(
        documentFormats: const {DocumentFormat.jpeg},
        pageLimit: maxPages,
        mode: ScannerMode.full,
        isGalleryImport: true,
      ),
    );
    try {
      final res = await scanner.scanDocument();
      final paths = res.images ?? const <String>[];
      if (paths.isEmpty) return null;
      final pages = <Uint8List>[];
      for (final p in paths) {
        final path = p.startsWith('file:') ? Uri.parse(p).toFilePath() : p;
        pages.add(await compute(compressPage, await XFile(path).readAsBytes()));
      }
      return pages;
    } on PlatformException catch (e) {
      if (e.code.toLowerCase().contains('cancel')) return null;
      rethrow;
    } finally {
      await scanner.close();
    }
  }

  /// Photos from the computer or phone gallery, shrunk like scanned pages.
  static Future<List<Uint8List>?> pickImages() async {
    final files = await FilePicker.pickFiles(type: FileType.image);
    if (files.isEmpty) return null;
    final pages = <Uint8List>[];
    for (final f in files) {
      final bytes = await f.xFile.readAsBytes();
      pages.add(kIsWeb ? compressPage(bytes) : await compute(compressPage, bytes));
    }
    return pages;
  }

  /// Long side at most 1600 px, JPEG quality 62: an A4 page is usually
  /// 200-400 KB and still easy to read.
  static Uint8List compressPage(Uint8List bytes) {
    final src = img.decodeImage(bytes);
    if (src == null) return bytes;
    final longSide = src.width > src.height ? src.width : src.height;
    final out = longSide > 1600 ? (src.width >= src.height ? img.copyResize(src, width: 1600) : img.copyResize(src, height: 1600)) : src;
    return Uint8List.fromList(img.encodeJpg(out, quality: 62));
  }

  /// One PDF with one page per image (A4, image fitted).
  static Future<Uint8List> toPdf(List<Uint8List> pages) async {
    final doc = pw.Document(title: 'Scanned document', creator: 'RKP Desk');
    for (final p in pages) {
      final image = pw.MemoryImage(p);
      doc.addPage(
        pw.Page(
          pageFormat: PdfPageFormat.a4,
          margin: const pw.EdgeInsets.all(14),
          build: (_) => pw.Center(child: pw.Image(image, fit: pw.BoxFit.contain)),
        ),
      );
    }
    return doc.save();
  }

  static String fileStamp() {
    final n = DateTime.now();
    String two(int v) => v.toString().padLeft(2, '0');
    return '${n.year}${two(n.month)}${two(n.day)}_${two(n.hour)}${two(n.minute)}${two(n.second)}';
  }

  /// Phone: the system dialog picks a folder. Computer: the file downloads.
  static Future<bool> save(Uint8List bytes, String name, String mime) async {
    final r = await FilePicker.saveFile(fileName: name, bytes: bytes, mimeType: mime, dialogTitle: name);
    return kIsWeb || r != null;
  }

  /// Share sheet: WhatsApp, Gmail, Drive and so on.
  static Future<void> share(List<(Uint8List, String, String)> files, {String? text}) async {
    await SharePlus.instance.share(
      ShareParams(
        text: text,
        files: [for (final f in files) XFile.fromData(f.$1, name: f.$2, mimeType: f.$3)],
        fileNameOverrides: [for (final f in files) f.$2],
      ),
    );
  }
}
