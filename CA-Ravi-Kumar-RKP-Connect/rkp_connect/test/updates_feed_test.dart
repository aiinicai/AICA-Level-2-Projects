import 'package:flutter_test/flutter_test.dart';
import 'package:rkp_connect/app/lang.dart';
import 'package:rkp_connect/data/due_dates_feed.dart';
import 'package:rkp_connect/data/updates_feed.dart';

void main() {
  const csv =
      'Show,Date,Title,Details,Type,Link,Title Hindi,Details Hindi\r\n'
      'yes,2026-11-25,GSTR-9 due,"Annual return, due ""31 Dec"".",Firm update,,GSTR-9 की डेट,"सालाना रिटर्न"\r\n'
      'no,2026-11-24,Hidden,x,Firm update,,,\r\n'
      ',25/11/2026,Indian date,"Line one\nline two",Reminder,https://example.com,,\r\n'
      'yes,5 Dec 2026,Month name,y,Official update,,,\r\n'
      'yes,not a date,Bad,z,,,,\r\n';

  test('parses the sheet CSV', () {
    final items = UpdatesFeed.parseCsv(csv);
    expect(items.map((e) => e.title), ['GSTR-9 due', 'Indian date', 'Month name']);
    expect(items[0].body, 'Annual return, due "31 Dec".');
    expect(items[0].date, DateTime(2026, 11, 25));
    expect(items[1].date, DateTime(2026, 11, 25));
    expect(items[1].body, 'Line one\nline two');
    expect(items[1].url, 'https://example.com');
    expect(items[1].iconKey, 'alert');
    expect(items[2].date, DateTime(2026, 12, 5));
  });

  test('Hindi columns are used when Hindi is on', () {
    final item = UpdatesFeed.parseCsv(csv).first;
    Lang.current = AppLang.hi;
    expect(item.title, 'GSTR-9 की डेट');
    expect(item.source, 'फर्म अपडेट');
    final other = UpdatesFeed.parseCsv(csv)[2];
    expect(other.title, 'Month name'); // no Hindi given: English stays
    Lang.current = AppLang.en;
    expect(item.title, 'GSTR-9 due');
  });

  test('round trips through the offline cache format', () {
    final item = UpdatesFeed.parseCsv(csv).first;
    expect(item.toJson()['title_hi'], 'GSTR-9 की डेट');
  });

  test('due dates sheet: extended date replaces the original', () {
    const csv =
        'show,date,extended_date,category,title,note,title_hindi,note_hindi\n'
        'yes,2026-11-29,2026-12-31,ROC,MGT-7 annual return,AGM + 60 days,MGT-7,\n'
        'yes,2026-11-20,,GST,GSTR-3B,Monthly,,\n'
        'no,2026-11-21,,GST,Hidden,,,\n';
    final d = DueDatesFeed.parseCsv(csv);
    expect(d.length, 2);
    expect(d[0].date, DateTime(2026, 12, 31));
    expect(d[0].originalDate, DateTime(2026, 11, 29));
    expect(d[0].extended, isTrue);
    expect(d[1].extended, isFalse);
  });
}
