import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_office/data/client_import.dart';
import 'package:rkp_office/data/models.dart';
import 'package:rkp_office/data/pm_models.dart';
import 'package:rkp_office/data/sheet_reader.dart';

List<String> row(Map<String, String> m, List<String> head) => [for (final h in head) m[h] ?? ''];

void main() {
  final head = readSheet('clients-report.csv', File('test/practive_clients_header.csv').readAsBytesSync()).first;
  final map = matchColumns(head);
  const team = [OfficeUser(email: 'ravi@x.com', displayName: 'CA Ravi Kumar', role: 'admin', active: true)];
  ImportedClient c(Map<String, String> m) => importedClient(row(m, head), map, team, 'f.csv');

  test('reads services, balance, billing profile and team', () {
    final a = c({
      'Name': 'Amit  Singh', 'Type': 'Sole Proprietorship', 'Mobile': '+91 98000 00001', 'PAN': 'aaaps1234c',
      'Availed Services': 'ITR, ADT1', 'Recurring Services': 'ITR, Professional Tax, ITR',
      'Balance': '-20000.00', 'Billing Profile': 'Sanjay  Kumar', 'Users': 'Ashish Kumar, CA Ravi Kumar', 'Status': 'Inactive',
    });
    expect(a.name, 'Amit Singh');
    expect(a.data['type'], 'Proprietorship');
    expect(a.mobile, '9800000001');
    expect(a.pan, 'AAAPS1234C');
    expect(a.services, ['ITR', 'Professional Tax']);
    expect(a.data['openingBalance'], 20000);
    expect(a.data['openingBalanceType'], 'Cr');
    expect(a.billTo, 'Sanjay Kumar');
    expect(a.data['assignedUsers'], ['ravi@x.com']);
    expect(a.unknownUsers, ['Ashish Kumar']);
    expect(a.data['active'], false);
  });

  test('duplicates: same PAN+name merged, same PAN other GSTIN kept, shared mobile kept', () {
    final rows = [
      c({'Name': 'Asha  Devi', 'PAN': 'CCCPK2222Q', 'Mobile': '9800000002', 'Recurring Services': 'ITR'}),
      c({'Name': 'Asha Devi', 'PAN': 'CCCPK2222Q', 'Mobile': '9800000002', 'Email': 's@x.com'}),
      c({'Name': 'Alpha Tech', 'PAN': 'AAFCA3333R', 'GSTIN': '07AAFCA3333R2ZW'}),
      c({'Name': 'Alpha Tech (Bihar)', 'PAN': 'AAFCA3333R', 'GSTIN': '10AAFCA3333R1ZA'}),
      c({'Name': 'Amit Singh', 'PAN': 'AAAPS1234C', 'Mobile': '9800000001'}),
      c({'Name': 'Neha Singh', 'PAN': 'BBBPS5678E', 'Mobile': '9800000001'}),
      c({'Name': 'PI, PTC Project Purnia', 'Mobile': '9000000000'}),
      c({'Name': 'PI, PTC (First Floor) Project', 'Mobile': '9000000000'}),
      c({'Name': 'Old Client', 'PAN': 'AAAPA1111A', 'Recurring Services': 'GSTR-9'}),
      c({'Name': 'Shiv Traders', 'PAN': 'DDDPK4444D', 'GSTIN': '10DDDPK4444D1ZJ'}),
      c({'Name': 'Shiv Traders', 'PAN': 'DDDPK4444D'}),
      c({'Name': 'Ramesh Gupta', 'PAN': 'EEEPP5555C'}),
      c({'Name': 'R. Gupta', 'PAN': 'EEEPP5555C'}),
      c({'Name': ''}),
    ];
    final existing = [Client('x1', {'name': 'OLD CLIENT', 'pan': 'AAAPA1111A', 'email': ''})];
    final p = planClientImport(rows, existing, {'itr'});
    expect(p.toAdd.map((e) => e.name), [
      'Asha Devi', 'Alpha Tech', 'Alpha Tech (Bihar)', 'Amit Singh', 'Neha Singh', 'PI, PTC Project Purnia', 'PI, PTC (First Floor) Project', 'Shiv Traders', 'Shiv Traders', 'Ramesh Gupta',
    ]);
    expect(p.toAdd.first.data['email'], 's@x.com');
    expect(p.repeated, 2);
    expect(p.blank, 1);
    expect(p.toUpdate.single.$2.id, 'x1');
    expect(p.missingServices, {'GSTR-9'});
  });

  final real = Platform.environment['PRACTIVE_REPORT'];
  test('dry run of the real report', () {
    final rows = readSheet('client-report.csv', File(real!).readAsBytesSync());
    final m = matchColumns(rows.first);
    final list = [for (final r in rows.skip(1)) importedClient(r, m, team, 'f.csv')];
    final p = planClientImport(list, const [], const {});
    final byPan = <String, List<String>>{};
    for (final c in p.toAdd) {
      if (c.pan.isNotEmpty) (byPan[c.pan] ??= []).add('${c.name} [${c.gstin}]');
    }
    // ignore: avoid_print
    for (final e in byPan.entries.where((e) => e.value.length > 1)) {
      // ignore: avoid_print
      print('${e.key}: ${e.value.join(' | ')}');
    }
    // ignore: avoid_print
    print('rows ${list.length} add ${p.toAdd.length} repeated ${p.repeated} blank ${p.blank} '
        'withServices ${p.withServices} services ${p.missingServices.length} '
        'balances ${p.toAdd.where((c) => c.data['openingBalance'] != null).length} '
        'billTo ${p.toAdd.where((c) => c.billTo.isNotEmpty).length} unknownBillTo ${p.unknownBillTo} '
        'types ${{for (final c in p.toAdd) c.data['type']}}');
  }, skip: real == null);
}
