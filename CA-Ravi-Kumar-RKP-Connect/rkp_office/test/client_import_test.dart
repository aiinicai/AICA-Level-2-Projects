import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_office/data/sheet_reader.dart';
import 'package:rkp_office/data/client_import.dart';


void main() {
  test('Practive clients report columns are matched', () {
    // Header row only (no client data in the repository).
    final head = readSheet('clients-report.csv', File('test/practive_clients_header.csv').readAsBytesSync()).first;
    final matched = <String, String>{};
    final used = <int>{};
    for (final (key, _, names) in importFields) {
      for (var i = 0; i < head.length; i++) {
        if (!used.contains(i) && names.contains(normHead(head[i]))) {
          matched[key] = head[i];
          used.add(i);
          break;
        }
      }
    }
    expect(matched, {
      'name': 'Name',
      'type': 'Type',
      'contactPerson': 'Contact Person',
      'pan': 'PAN',
      'gstin': 'GSTIN',
      'cin': 'CIN',
      'tan': 'TAN Number',
      'mobile': 'Mobile',
      'mobile2': 'Sec. Mobile',
      'email': 'Email',
      'address': 'Address',
      'city': 'City',
      'pincode': 'Pincode',
      'state': 'State',
      'dob': 'DOB',
      'status': 'Status',
      'users': 'Users',
      'group': 'Group',
      'fileNo': 'File No.',
      'tags': 'Tags',
      'services': 'Recurring Services',
      'availed': 'Availed Services',
      'balance': 'Balance',
      'billTo': 'Billing Profile',
    });
  });
}
