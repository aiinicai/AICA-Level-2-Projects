import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:google_mlkit_document_scanner/google_mlkit_document_scanner.dart';
import 'package:image/image.dart' as img;
import 'package:path_provider/path_provider.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:share_plus/share_plus.dart';

import '../data/account_models.dart';

/// Document scanner (Ravi, 29 Nov 2026). Google's on-device scanner finds the
/// page edges, straightens the page and offers clean-up filters; it can also
/// import a photo from the gallery. We then shrink each page (about
/// 200-400 KB) and can join the pages into one PDF.
class DocScanner {
  DocScanner._();

  /// Opens the scanner. Returns compressed JPEG pages, or null if cancelled.
  static Future<List<Uint8List>?> scan({int maxPages = 20}) async {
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
        final file = File(p.startsWith('file:') ? Uri.parse(p).toFilePath() : p);
        pages.add(await compute(compressPage, await file.readAsBytes()));
      }
      return pages;
    } on PlatformException catch (e) {
      if (e.code.toLowerCase().contains('cancel')) return null;
      rethrow;
    } finally {
      await scanner.close();
    }
  }

  /// Long side at most 1600 px, JPEG quality 62: a printed A4 page is
  /// usually 200-400 KB and still easy to read.
  static Uint8List compressPage(Uint8List bytes) {
    final src = img.decodeImage(bytes);
    if (src == null) return bytes;
    final longSide = src.width > src.height ? src.width : src.height;
    final out = longSide > 1600 ? (src.width >= src.height ? img.copyResize(src, width: 1600) : img.copyResize(src, height: 1600)) : src;
    return Uint8List.fromList(img.encodeJpg(out, quality: 62));
  }

  /// One PDF with one page per image (A4, image fitted).
  static Future<Uint8List> toPdf(List<Uint8List> pages) async {
    final doc = pw.Document(title: 'Scanned document', creator: 'RKP Connect');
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

  /// Writes bytes to the app's temp folder and returns it as an attachment.
  static Future<PickedAttachment> asAttachment(Uint8List bytes, String name, String contentType) async {
    final dir = await getTemporaryDirectory();
    final f = File('${dir.path}/$name');
    await f.writeAsBytes(bytes, flush: true);
    return PickedAttachment(name: name, sizeBytes: bytes.length, contentType: contentType, path: f.path, readBytes: () async => bytes);
  }

  /// "Save to phone": the system dialog lets the user pick a folder.
  static Future<bool> saveToPhone(Uint8List bytes, String name, String mime) async {
    final uri = await FilePicker.saveFile(fileName: name, bytes: bytes, mimeType: mime, dialogTitle: name);
    return uri != null;
  }

  static Future<void> share(List<PickedAttachment> files) async {
    await SharePlus.instance.share(
      ShareParams(
        files: [for (final f in files) XFile(f.path!, mimeType: f.contentType, name: f.name)],
      ),
    );
  }
}
