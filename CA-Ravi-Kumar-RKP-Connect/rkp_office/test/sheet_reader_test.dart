import 'dart:convert';

import 'package:archive/archive.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_office/data/sheet_reader.dart';

void main() {
  test('csv with quotes and blank lines', () {
    final r = readCsv('Name,Mobile\r\n"Sharma, Ram",9876543210\n\n"A ""B""",1\n');
    expect(r, [
      ['Name', 'Mobile'],
      ['Sharma, Ram', '9876543210'],
      ['A "B"', '1'],
    ]);
  });

  test('xlsx shared strings, numbers and gaps', () {
    final a = Archive()
      ..addFile(
        ArchiveFile.bytes(
          'xl/sharedStrings.xml',
          utf8.encode('<sst><si><t>Name</t></si><si><t>PAN</t></si><si><r><t>Ram </t></r><r><t>Kumar</t></r></si></sst>'),
        ),
      )
      ..addFile(
        ArchiveFile.bytes(
          'xl/worksheets/sheet1.xml',
          utf8.encode(
            '<worksheet><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>9.87654321E9</v></c><c r="C2" t="inlineStr"><is><t>ABCDE1234F</t></is></c></row>'
            '</sheetData></worksheet>',
          ),
        ),
      );
    final r = readSheet('x.xlsx', ZipEncoder().encode(a));
    expect(r, [
      ['Name', '', 'PAN'],
      ['Ram Kumar', '9876543210', 'ABCDE1234F'],
    ]);
  });
}
