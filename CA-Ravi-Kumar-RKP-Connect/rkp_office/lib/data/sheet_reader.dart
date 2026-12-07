import 'dart:convert';

import 'package:archive/archive.dart';
import 'package:xml/xml.dart';

/// Reads the first sheet of an .xlsx file, or a .csv file, as rows of text.
/// Small and offline: used to import clients from a Practive export.
List<List<String>> readSheet(String fileName, List<int> bytes) {
  final n = fileName.toLowerCase();
  if (n.endsWith('.csv') || n.endsWith('.txt')) return readCsv(utf8.decode(bytes, allowMalformed: true));
  if (n.endsWith('.xlsx')) return readXlsx(bytes);
  throw const FormatException('Please choose an Excel (.xlsx) or CSV file. Old .xls files: open in Excel and save as .xlsx.');
}

List<List<String>> readCsv(String text) {
  if (text.startsWith('﻿')) text = text.substring(1);
  final rows = <List<String>>[];
  var row = <String>[];
  final cell = StringBuffer();
  var quoted = false;
  for (var i = 0; i < text.length; i++) {
    final ch = text[i];
    if (quoted) {
      if (ch == '"') {
        if (i + 1 < text.length && text[i + 1] == '"') {
          cell.write('"');
          i++;
        } else {
          quoted = false;
        }
      } else {
        cell.write(ch);
      }
    } else if (ch == '"') {
      quoted = true;
    } else if (ch == ',') {
      row.add(cell.toString());
      cell.clear();
    } else if (ch == '\n' || ch == '\r') {
      if (ch == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++;
      row.add(cell.toString());
      cell.clear();
      rows.add(row);
      row = <String>[];
    } else {
      cell.write(ch);
    }
  }
  if (cell.isNotEmpty || row.isNotEmpty) {
    row.add(cell.toString());
    rows.add(row);
  }
  return [
    for (final r in rows)
      if (r.any((c) => c.trim().isNotEmpty)) [for (final c in r) c.trim()],
  ];
}

List<List<String>> readXlsx(List<int> bytes) {
  final zip = ZipDecoder().decodeBytes(bytes);
  String? text(String path) {
    final f = zip.findFile(path);
    return f == null ? null : utf8.decode(f.content, allowMalformed: true);
  }

  final shared = <String>[];
  final ss = text('xl/sharedStrings.xml');
  if (ss != null) {
    for (final si in XmlDocument.parse(ss).findAllElements('si')) {
      shared.add(si.findAllElements('t').map((t) => t.innerText).join());
    }
  }
  // First sheet in workbook order.
  var sheetPath = 'xl/worksheets/sheet1.xml';
  final wb = text('xl/workbook.xml');
  final rels = text('xl/_rels/workbook.xml.rels');
  if (wb != null && rels != null) {
    final first = XmlDocument.parse(wb).findAllElements('sheet').firstOrNull;
    final rid = first?.attributes.where((a) => a.name.local == 'id').firstOrNull?.value;
    if (rid != null) {
      for (final r in XmlDocument.parse(rels).findAllElements('Relationship')) {
        if (r.getAttribute('Id') == rid) {
          final t = r.getAttribute('Target') ?? '';
          sheetPath = t.startsWith('/') ? t.substring(1) : 'xl/$t';
        }
      }
    }
  }
  final sheet = text(sheetPath) ?? text('xl/worksheets/sheet1.xml');
  if (sheet == null) throw const FormatException('Could not read the Excel file.');
  final rows = <List<String>>[];
  for (final r in XmlDocument.parse(sheet).findAllElements('row')) {
    final row = <String>[];
    var next = 0;
    for (final c in r.findElements('c')) {
      final ref = c.getAttribute('r');
      final col = ref == null ? next : _colIndex(ref);
      while (row.length < col) {
        row.add('');
      }
      final type = c.getAttribute('t');
      String v;
      if (type == 'inlineStr') {
        v = c.findAllElements('t').map((t) => t.innerText).join();
      } else {
        final raw = c.findElements('v').firstOrNull?.innerText ?? '';
        if (type == 's') {
          final i = int.tryParse(raw);
          v = i != null && i < shared.length ? shared[i] : '';
        } else {
          v = _number(raw);
        }
      }
      row.add(v.trim());
      next = col + 1;
    }
    if (row.any((c) => c.isNotEmpty)) rows.add(row);
  }
  return rows;
}

int _colIndex(String ref) {
  var n = 0;
  for (final u in ref.codeUnits) {
    if (u < 65 || u > 90) break;
    n = n * 26 + (u - 64);
  }
  return n - 1;
}

/// 9876543210.0 or 9.87654321E9 -> 9876543210 (mobile numbers in Excel).
String _number(String raw) {
  final d = double.tryParse(raw);
  if (d == null || !raw.contains(RegExp('[.eE]'))) return raw;
  if (d == d.roundToDouble() && d.abs() < 1e15) return d.toStringAsFixed(0);
  return raw;
}
