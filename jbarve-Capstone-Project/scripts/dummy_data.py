"""Adds about 50 fictional assets, with custodians, purchases and repairs.

Run from the Codebase folder:
    python -m pip install pg8000
    python scripts/dummy_data.py            add the dummy data
    python scripts/dummy_data.py --remove   take the dummy data out again

The database address is read from .env. Everything is saved together or not at all.
"""
import argparse
import json
import random
import ssl
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

try:
    import pg8000.dbapi
except ImportError:
    sys.exit('One package is missing. Run: python -m pip install pg8000')

ROOT = Path(__file__).resolve().parent.parent
TODAY = date.today()
SERIAL = 'DUMMY-'  # Every dummy asset has a serial number that starts with this.


def text(key, label, required=False):
    return {'key': key, 'label': label, 'type': 'text', 'required': required}


def select(key, label, options, required=False):
    return {'key': key, 'label': label, 'type': 'select', 'options': options, 'required': required}


# Entries that already exist are left as they are.
RAM = ['8 GB', '16 GB', '32 GB']
TYPES = [
    ('Laptop', 'LAP', [text('processor', 'Processor'), select('ram', 'RAM', RAM, True), text('storage', 'Storage'), text('operating_system', 'Operating system')]),
    ('Desktop', 'DSK', [text('processor', 'Processor'), select('ram', 'RAM', RAM)]),
    ('Server', 'SRV', [text('hostname', 'Hostname', True), text('ip_address', 'IP address')]),
    ('Network device', 'NET', [{'key': 'ports', 'label': 'Ports', 'type': 'number', 'required': False}, text('ip_address', 'IP address')]),
    ('Printer', 'PRN', [select('colour', 'Printing', ['Mono', 'Colour'])]),
    ('Mobile phone', 'MOB', [text('imei', 'IMEI')]),
    ('Monitor', 'MON', [select('screen_size', 'Screen size', ['22 inch', '24 inch', '27 inch', '32 inch'])]),
    ('Tablet', 'TAB', [select('storage', 'Storage', ['64 GB', '128 GB', '256 GB'])]),
    ('Projector', 'PRJ', [select('resolution', 'Resolution', ['HD', 'Full HD', '4K'])]),
    ('UPS', 'UPS', [select('capacity', 'Capacity', ['1 kVA', '3 kVA', '6 kVA', '10 kVA'])]),
]
LOCATIONS = [
    ('Demo Head Office', 'Main Building', 'Floor 1', 'Reception'),
    ('Demo Head Office', 'Main Building', 'Floor 2', 'Finance'),
    ('Demo Head Office', 'Main Building', 'Floor 3', 'IT Store'),
    ('Demo Head Office', 'Main Building', 'Floor 3', 'Server Room'),
    ('Demo Head Office', 'Main Building', 'Floor 4', 'Conference Room'),
    ('Demo Branch Office', '', '', ''),
    ('Demo Warehouse', 'Block A', 'Ground', 'Office'),
]
OFFICES = [LOCATIONS[i] for i in (0, 1, 5, 6)]
STORE, SERVER_ROOM, CONFERENCE = LOCATIONS[2], LOCATIONS[3], LOCATIONS[4]
VENDORS = [
    ('Demo Computers', 'supplier'), ('Demo Networks', 'both'), ('Demo Repairs', 'service'),
    ('Demo Office Supplies', 'supplier'), ('Demo Tech Care', 'service'), ('Demo Mobiles', 'both'),
]
PEOPLE = [
    ('DEMO01', 'Aarav Demo', 'Finance'), ('DEMO02', 'Bhavna Demo', 'Finance'), ('DEMO03', 'Chetan Demo', 'IT'),
    ('DEMO04', 'Divya Demo', 'IT'), ('DEMO05', 'Farhan Demo', 'Sales'), ('DEMO06', 'Gauri Demo', 'Sales'),
    ('DEMO07', 'Harish Demo', 'Operations'), ('DEMO08', 'Isha Demo', 'Operations'), ('DEMO09', 'Joseph Demo', 'HR'),
    ('DEMO10', 'Kavita Demo', 'Admin'), ('DEMO11', 'Lakshmi Demo', 'Finance'), ('DEMO12', 'Manish Demo', 'Sales'),
    ('DEMO13', 'Neha Demo', 'Marketing'), ('DEMO14', 'Omkar Demo', 'Marketing'), ('DEMO15', 'Pooja Demo', 'Operations'),
    ('DEMO16', 'Rahul Demo', 'Sales'), ('DEMO17', 'Sana Demo', 'HR'), ('DEMO18', 'Tanvi Demo', 'Legal'),
    ('DEMO19', 'Uday Demo', 'Operations'), ('DEMO20', 'Varun Demo', 'IT'),
]


def computer(processor, ram, **more):
    return lambda n: {'processor': processor, 'ram': ram, **more}


WIN = {'storage': '512 GB SSD', 'operating_system': 'Windows 11 Pro'}
# type, make, model, price before tax, how many, extra fields
CATALOGUE = [
    ('LAP', 'Dell', 'Latitude 5440', 78000, 4, computer('Core i5', '16 GB', **WIN)),
    ('LAP', 'Lenovo', 'ThinkPad E14', 65000, 4, computer('Core i5', '16 GB', **WIN)),
    ('LAP', 'HP', 'ProBook 450', 62000, 4, computer('Core i3', '8 GB', **WIN)),
    ('LAP', 'Apple', 'MacBook Air', 104000, 2, computer('Apple M3', '16 GB', storage='512 GB SSD', operating_system='macOS')),
    ('DSK', 'HP', 'ProDesk 400', 42000, 4, computer('Core i5', '8 GB')),
    ('DSK', 'Dell', 'OptiPlex 7010', 51000, 4, computer('Core i7', '16 GB')),
    ('MON', 'Dell', 'P2422H', 14500, 5, lambda n: {'screen_size': '24 inch'}),
    ('MON', 'LG', '27UP850', 31000, 3, lambda n: {'screen_size': '27 inch'}),
    ('SRV', 'Dell', 'PowerEdge R450', 385000, 2, lambda n: {'hostname': f'demo-srv-{n:02}', 'ip_address': f'192.0.2.{n}'}),
    ('SRV', 'HPE', 'ProLiant DL380', 420000, 1, lambda n: {'hostname': f'demo-srv-{n:02}', 'ip_address': f'192.0.2.{n}'}),
    ('NET', 'Cisco', 'Catalyst 9200', 146000, 2, lambda n: {'ports': 48, 'ip_address': f'192.0.2.{n}'}),
    ('NET', 'Fortinet', 'FortiGate 60F', 68000, 2, lambda n: {'ports': 10, 'ip_address': f'192.0.2.{n}'}),
    ('PRN', 'HP', 'LaserJet M428', 31000, 2, lambda n: {'colour': 'Mono'}),
    ('PRN', 'Canon', 'imageCLASS MF746', 54000, 2, lambda n: {'colour': 'Colour'}),
    ('MOB', 'Samsung', 'Galaxy A55', 33000, 3, lambda n: {'imei': f'DUMMY-IMEI-{n:03}'}),
    ('MOB', 'Apple', 'iPhone 15', 66000, 2, lambda n: {'imei': f'DUMMY-IMEI-{n:03}'}),
    ('TAB', 'Samsung', 'Galaxy Tab S9', 58000, 2, lambda n: {'storage': '128 GB'}),
    ('PRJ', 'Epson', 'EB-FH52', 72000, 1, lambda n: {'resolution': 'Full HD'}),
    ('UPS', 'APC', 'Smart-UPS 3000', 88000, 1, lambda n: {'capacity': '3 kVA'}),
]
PERSONAL = {'LAP', 'DSK', 'MON', 'MOB', 'TAB'}  # Types that are issued to a person.
REPAIRS = {
    'LAP': [('repair', 'Battery drains within an hour', 'Battery', 5200, 'Battery replaced'),
            ('upgrade', 'More memory needed', '16 GB RAM', 4800, 'Memory added'),
            ('repair', 'Keyboard keys not working', 'Keyboard', 3400, 'Keyboard replaced')],
    'DSK': [('repair', 'Hard disk failure', '1 TB disk', 4600, 'Disk replaced'),
            ('repair', 'Does not switch on', 'Power supply', 2900, 'Power supply replaced')],
    'MON': [('repair', 'Screen flickers', 'Display cable', 900, 'Cable replaced')],
    'SRV': [('preventive', 'Yearly service', '', 12000, 'Serviced, no faults found')],
    'NET': [('preventive', 'Firmware update and check', '', 4000, 'Updated and tested')],
    'PRN': [('repair', 'Paper jams', 'Roller kit', 2200, 'Rollers replaced'),
            ('preventive', 'Regular service', 'Cleaning kit', 1500, 'Cleaned and tested')],
    'MOB': [('repair', 'Cracked screen', 'Screen', 7800, 'Screen replaced')],
    'TAB': [('repair', 'Charging port loose', 'Charging port', 2600, 'Port replaced')],
    'PRJ': [('repair', 'Image is dim', 'Lamp', 8500, 'Lamp replaced')],
    'UPS': [('preventive', 'Battery check', 'Battery set', 16000, 'Batteries replaced')],
}


def read_settings(path):
    if not path.exists():
        sys.exit(f'Settings file not found: {path}')
    settings = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        name, equals, value = line.partition('=')
        if equals and not name.lstrip().startswith('#'):
            settings[name.strip()] = value.strip().strip('"\'')
    return settings


def connect(settings):
    address = urlsplit(settings.get('DATABASE_URL', ''))
    if address.scheme not in ('postgres', 'postgresql') or not address.hostname:
        sys.exit('DATABASE_URL in .env is missing or not valid.')
    secure = None
    if address.hostname not in ('localhost', '127.0.0.1'):
        # Same as the app: always encrypted, and verified when a certificate file is given.
        secure = ssl.create_default_context(cafile=settings.get('DATABASE_CA_FILE') or None)
        if not settings.get('DATABASE_CA_FILE'):
            secure.check_hostname = False
            secure.verify_mode = ssl.CERT_NONE
    return pg8000.dbapi.connect(
        user=unquote(address.username or ''), password=unquote(address.password or ''), host=address.hostname,
        port=address.port or 5432, database=address.path.lstrip('/') or 'postgres', ssl_context=secure, timeout=60)


def days(count):
    return timedelta(days=count)


def add(cur):
    cur.execute('select count(*) from assets where serial_number like %s', (SERIAL + '%',))
    if cur.fetchone()[0]:
        sys.exit('The dummy data is already there. Nothing was added.')
    pick = random.Random(2026)  # A fixed seed gives the same data every time.

    for name, code, fields in TYPES:
        cur.execute('insert into asset_types (name, code, fields) values (%s, %s, cast(%s as jsonb)) on conflict do nothing', (name, code, json.dumps(fields)))
    for place in LOCATIONS:
        cur.execute('insert into locations (site, building, floor, room) values (%s, %s, %s, %s) on conflict do nothing', place)
    for vendor in VENDORS:
        cur.execute('insert into vendors (name, service_type) values (%s, %s) on conflict do nothing', vendor)
    for code, name, department in PEOPLE:
        email = name.lower().replace(' ', '.') + '@example.com'
        cur.execute('insert into people (employee_code, full_name, email, department) values (%s, %s, %s, %s) on conflict do nothing', (code, name, email, department))

    def ids(query):
        cur.execute(query)
        return {tuple(row[1:]) if len(row) > 2 else row[1]: row[0] for row in cur.fetchall()}

    types = ids('select id, code from asset_types')
    places = ids('select id, site, building, floor, room from locations')
    vendors = ids('select id, name from vendors')
    people = ids('select id, employee_code from people')
    custodians = [people[code] for code, _, _ in PEOPLE]
    suppliers = [vendors[name] for name, kind in VENDORS if kind != 'service']
    workshops = [vendors[name] for name, kind in VENDORS if kind != 'supplier']

    items = [(code, make, model, price, extra) for code, make, model, price, count, extra in CATALOGUE for _ in range(count)]
    personal = [n for n, item in enumerate(items) if item[0] in PERSONAL]
    pick.shuffle(personal)
    retired, lost, in_stock = set(personal[:3]), set(personal[3:4]), set(personal[4:11])
    others = [n for n, item in enumerate(items) if item[0] == 'PRN']
    open_repair = set(personal[11:14]) | {others[0]}
    warranty_soon = {n: 8 + 13 * i for i, n in enumerate(personal[14:20])}  # These end within 90 days.

    for n, (code, make, model, price, extra) in enumerate(items):
        number = n + 1
        age = pick.randint(1500, 1800) if n in retired else pick.randint(90, 1200)
        years = 1 if code in ('MOB', 'TAB') else 3
        bought = TODAY - days(age)
        warranty_end = bought + days(365 * years)
        if n in warranty_soon:
            warranty_end = TODAY + days(warranty_soon[n])
            bought = warranty_end - days(365 * years)
            age = (TODAY - bought).days
        condition = 'poor' if n in retired else 'new' if n in in_stock and age < 300 else 'good' if age < 900 else 'fair'
        if code in PERSONAL:
            place = STORE if n in retired | in_stock else pick.choice(OFFICES)
        else:
            place = {'PRN': pick.choice(OFFICES), 'PRJ': CONFERENCE}.get(code, SERVER_ROOM)

        cur.execute(
            '''insert into assets (type_id, make, model, serial_number, condition, location_id, custom_values, notes)
               values (%s, %s, %s, %s, %s, %s, cast(%s as jsonb), 'Dummy data') returning id''',
            (types[code], make, model, f'{SERIAL}{number:03}', condition, places[place], json.dumps(extra(number))))
        asset = cur.fetchone()[0]
        cur.execute("insert into location_moves (asset_id, to_location_id, moved_on, reason) values (%s, %s, %s, 'Initial location')", (asset, places[place], bought))
        cur.execute(
            '''insert into purchases (asset_id, vendor_id, po_number, invoice_number, purchase_date, cost, tax, warranty_start, warranty_end)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s)''',
            (asset, pick.choice(suppliers), f'DEMO-PO-{number:03}', f'DEMO-INV-{number:03}', bought, price, round(price * 0.18, 2), bought, warranty_end))

        if code in PERSONAL and n not in in_stock:
            first, second = pick.sample(custodians, 2)
            issued = bought + days(pick.randint(3, 15))
            handed_back = TODAY - days(pick.randint(30, 60)) if n in retired | lost else None
            if not handed_back and pick.random() < 0.35:  # An earlier custodian, so the history has two entries.
                returned = issued + days(age // 2)
                assign(cur, asset, first, issued, returned, 'Moved to another team')
                first, issued = second, returned + days(2)
            assign(cur, asset, first, issued, handed_back, 'Handed back' if handed_back else '')

        if n in open_repair:
            kind, issue, _, _, _ = REPAIRS[code][0]
            repair(cur, asset, kind, issue, pick.choice(workshops), '', 0, TODAY - days(pick.randint(2, 20)), None, '')
        elif n not in in_stock | lost and pick.random() < 0.5:
            kind, issue, parts, cost, result = pick.choice(REPAIRS[code])
            opened = TODAY - days(pick.randint(75, min(age - 10, 350)))
            repair(cur, asset, kind, issue, pick.choice(workshops), parts, cost, opened, opened + days(pick.randint(1, 7)), result)

        if n in retired | lost:
            state, note = ('retired', 'Too old to repair') if n in retired else ('lost', 'Reported missing while travelling')
            cur.execute('update assets set lifecycle = %s, lifecycle_date = %s, lifecycle_note = %s where id = %s', (state, TODAY - days(pick.randint(5, 25)), note, asset))

    cur.execute('select status, count(*) from asset_overview where serial_number like %s group by status order by status', (SERIAL + '%',))
    print(f'Added {len(items)} dummy assets:')
    for status, count in cur.fetchall():
        print(f'  {status.replace("_", " ")}: {count}')


def assign(cur, asset, person, issued, returned, notes):
    cur.execute(
        'insert into assignments (asset_id, person_id, issued_on, returned_on, return_condition, notes) values (%s, %s, %s, %s, %s, %s)',
        (asset, person, issued, returned, 'good' if returned else None, notes))


def repair(cur, asset, kind, issue, vendor, parts, cost, opened, closed, result):
    cur.execute(
        '''insert into maintenance (asset_id, type, issue, vendor_id, parts, cost, opened_on, closed_on, resolution)
           values (%s, %s, %s, %s, %s, %s, %s, %s, %s)''',
        (asset, kind, issue, vendor, parts, cost, opened, closed, result))


def remove(cur):
    dummy = '(select id from assets where serial_number like %s)'
    like = (SERIAL + '%',)
    cur.execute(f'select count(*) from attachments where asset_id in {dummy}', like)
    if cur.fetchone()[0]:
        sys.exit('Some dummy assets have uploaded files. Delete those files in the app first. Nothing was removed.')
    for table in ('maintenance', 'assignments', 'location_moves', 'purchases'):
        cur.execute(f'delete from {table} where asset_id in {dummy}', like)
    cur.execute('delete from assets where serial_number like %s', like)
    assets = cur.rowcount
    # Demo people, vendors and locations go too, unless a real asset uses them.
    cur.execute("""delete from people p where employee_code like 'DEMO%%' and email like '%%@example.com'
                   and not exists (select 1 from assignments where person_id = p.id)""")
    people = cur.rowcount
    cur.execute("""delete from vendors v where name like 'Demo %%'
                   and not exists (select 1 from purchases where vendor_id = v.id)
                   and not exists (select 1 from maintenance where vendor_id = v.id)""")
    vendors = cur.rowcount
    cur.execute("""delete from locations l where site like 'Demo %%'
                   and not exists (select 1 from assets where location_id = l.id)
                   and not exists (select 1 from location_moves where l.id in (from_location_id, to_location_id))""")
    print(f'Removed {assets} assets, {people} people, {vendors} vendors and {cur.rowcount} locations. Asset types were kept.')


def main():
    parser = argparse.ArgumentParser(description='Add or remove dummy data.')
    parser.add_argument('--remove', action='store_true', help='remove the dummy data')
    parser.add_argument('--env', type=Path, default=ROOT / '.env', help='settings file (default: .env)')
    options = parser.parse_args()
    if options.remove and input('This permanently removes the dummy data. Type YES to continue: ') != 'YES':
        sys.exit('Nothing was removed.')
    connection = connect(read_settings(options.env))
    try:
        cur = connection.cursor()
        cur.execute("select set_config('app.actor_name', 'Dummy data script', true)")
        (remove if options.remove else add)(cur)
        connection.commit()
    finally:
        connection.close()  # Anything not committed is undone.


if __name__ == '__main__':
    main()
