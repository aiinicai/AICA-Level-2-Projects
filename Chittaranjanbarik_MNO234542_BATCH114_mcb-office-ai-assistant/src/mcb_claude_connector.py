"""MCB Office - Claude connector 1.3.

1.3: send_client_email - any email to a client from MCB (document requests, intimations), preview first, logged in Email Center.

1.2: Claude can read all office data (client master incl. contacts, tasks, compliance, bills, receipts, outstanding,
     read-only SQL reports with password / key / vault / chat tables refused) and - only when a Partner switches it on -
     create bills, record fee receipts, email payment reminders / invoices and create / update tasks. Every change is
     shown to the user as a preview first and needs confirm=true; repeats within 15 minutes are ignored.

1.1: "Sign in with MCB" (OAuth 2.1 + PKCE). In Claude add the connector with only the URL; on Connect the MCB
     login page opens, a Partner signs in and clicks Allow. The x-api-key way still works.

Lets Claude (claude.ai custom connector, remote MCP) search clients, list a client's documents and open a
document, so a Partner can ask in Claude: "get <client>'s 2025-26 ITR acknowledgement from MCB".

Safety
  * Endpoint https://<office>/mcp only answers requests carrying a valid connector key (header x-api-key,
    x-auth-token or Authorization: Bearer). Keys are created by a Partner on /claude-connector, shown once,
    stored only as a SHA-256 hash, can be switched off at any time, and belong to that Partner.
  * Nothing can be deleted. Changes (bills, receipts, tasks, emails) only when the Partner switches them on.
  * Partner chooses document categories / clients that Claude may never see.
  * Every search, list and open is written to the audit log and to the connector access log.
  * Original files are given as a download link that expires after 15 minutes.
"""
import base64
import hashlib
import hmac
import io
import json
import re
import secrets
import sqlite3
import threading
import time
import zipfile
from pathlib import Path

from flask import Blueprint, request, session, jsonify, abort, redirect, url_for, render_template_string, send_file, flash

VERSION = '1.3.0'
ACCESS_HOURS = 8
REFRESH_DAYS = 90
PROTOCOLS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
LINK_MINUTES = 15
MAX_TEXT = 60000          # characters of extracted text per document
MAX_IMAGE = 3 * 1024 * 1024
MAX_IMAGES = 4

PAGE = r"""{% extends "base.html" %}{% block title %}Claude Connector · M C B & Co.{% endblock %}{% block content %}
<style>
.cc-card{background:#fff;border:1px solid #e5e7eb;border-radius:14px;padding:18px 20px;margin-bottom:18px}
.cc-card h3{margin:0 0 10px;font-size:17px}.cc-muted{color:#64748b;font-size:13.5px}
.cc-key{font-family:monospace;font-size:15px;background:#0b1f14;color:#4ade80;padding:12px;border-radius:8px;word-break:break-all}
.cc-table{width:100%;border-collapse:collapse;font-size:13.5px}.cc-table th,.cc-table td{border-bottom:1px solid #eef2f7;padding:7px 6px;text-align:left;vertical-align:top}
.cc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:6px 14px}
.cc-btn{border:1px solid #0f766e;background:#0f766e;color:#fff;border-radius:8px;padding:7px 14px;cursor:pointer}
.cc-btn.light{background:#fff;color:#0f766e}.cc-btn.red{background:#fff;color:#b91c1c;border-color:#b91c1c}
.cc-ok{color:#047857;font-weight:600}.cc-off{color:#b91c1c;font-weight:600}
</style>
<h2>Claude Connector</h2>
<p class="cc-muted">Lets Claude open client documents and office data when you ask, for example: <i>"Get the FY 2025-26 ITR acknowledgement of Sharma from MCB"</i> or <i>"Which clients owe more than 50,000?"</i>. Changes only if you allow them below. Every access is logged below and in the Audit Log.</p>

{% if new_key %}<div class="cc-card" style="border-color:#0f766e"><h3>New connector key – copy it now</h3>
<p class="cc-muted">Only needed if your Claude app has a "Request headers" box – otherwise just add the connector with the URL and click Connect (MCB sign-in). This key is shown only once. In Claude: <b>Customize → Connectors → + Add → Add custom connector</b>. Name: <b>MCB Office</b>, URL: <b>{{ mcp_url }}</b>, then under <b>Request headers</b> add <b>x-api-key</b> with this value:</p>
<div class="cc-key" id="cckey">{{ new_key }}</div><p><button class="cc-btn" type="button" onclick="navigator.clipboard.writeText(document.getElementById('cckey').innerText);this.innerText='Copied'">Copy key</button></p></div>{% endif %}

<div class="cc-card"><h3>How to connect Claude</h3><p class="cc-muted">In Claude: Settings → Plugins/Connectors → Add custom connector → URL below → Add → <b>Connect</b>. The MCB sign-in page opens: sign in as a Partner and click <b>Allow</b>. Each sign-in appears under Keys and can be switched off.</p></div>
<div class="cc-card"><h3>Connector address</h3><div class="cc-key" style="background:#f1f5f9;color:#0f172a">{{ mcp_url }}</div>
<p class="cc-muted" style="margin-top:8px">Status: {% if settings.enabled %}<span class="cc-ok">ON</span>{% else %}<span class="cc-off">OFF – Claude cannot reach any document</span>{% endif %}</p></div>

<div class="cc-card"><h3>Keys</h3>
<table class="cc-table"><tr><th>Name</th><th>Belongs to</th><th>Starts with</th><th>Created</th><th>Last used</th><th>Status</th><th></th></tr>
{% for k in keys %}<tr><td>{{k.name}}{% if k.kind=='oauth' %} <span class="cc-muted">(signed in from Claude)</span>{% endif %}</td><td>{{k.full_name}}</td><td><code>{{k.prefix}}…</code></td><td>{{k.created_at}}</td><td>{{k.last_used_at or '—'}}</td>
<td>{% if k.active %}<span class="cc-ok">Active</span>{% else %}<span class="cc-off">Off</span>{% endif %}</td>
<td><form method="post" style="display:inline"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="key_id" value="{{k.id}}">
{% if k.active %}<button class="cc-btn red" name="action" value="disable">Switch off</button>{% else %}<button class="cc-btn light" name="action" value="enable">Switch on</button> <button class="cc-btn red" name="action" value="delete" onclick="return confirm('Delete this key?')">Delete</button>{% endif %}</form></td></tr>
{% else %}<tr><td colspan="7" class="cc-muted">No key yet.</td></tr>{% endfor %}</table>
<form method="post" style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><input type="hidden" name="csrf" value="{{csrf}}">
<input name="name" placeholder="Key name, e.g. Claude – {{ session.get('name') }}" style="flex:1;min-width:220px;padding:7px;border:1px solid #cbd5e1;border-radius:8px">
<button class="cc-btn" name="action" value="create">Create new key</button></form></div>

<div class="cc-card"><h3>What Claude may open</h3>
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="action" value="settings">
<p><label><input type="checkbox" name="enabled" value="1" {% if settings.enabled %}checked{% endif %}> Connector switched on</label></p>
<p class="cc-muted">Tick the document categories Claude must <b>never</b> see:</p>
<div class="cc-grid">{% for c in categories %}<label><input type="checkbox" name="blocked" value="{{c}}" {% if c in settings.blocked_categories %}checked{% endif %}> {{c}}</label>{% endfor %}</div>
<p class="cc-muted" style="margin-top:12px">Clients Claude must never see (tick):</p>
<div class="cc-grid" style="max-height:220px;overflow:auto;border:1px solid #eef2f7;padding:8px;border-radius:8px">{% for c in clients %}<label><input type="checkbox" name="blocked_client" value="{{c.id}}" {% if c.id in settings.blocked_clients %}checked{% endif %}> {{c.name}}</label>{% endfor %}</div>
<p><label><input type="checkbox" name="task_files" value="1" {% if settings.task_files %}checked{% endif %}> Also allow task working papers and final task reports</label></p>
<h3 style="margin-top:18px">Office data and work</h3>
<p><label><input type="checkbox" name="allow_data" value="1" {% if settings.allow_data %}checked{% endif %}> Claude may read office data – client master with contacts, tasks, compliance, bills, receipts, outstanding</label></p>
<p><label><input type="checkbox" name="allow_sql" value="1" {% if settings.allow_sql %}checked{% endif %}> Claude may run read-only reports on the MCB database (passwords, keys, vault and chats are always refused)</label></p>
<p><label><input type="checkbox" name="allow_changes" value="1" {% if settings.allow_changes %}checked{% endif %}> <b>Allow Claude to create bills, record fee receipts and create / update tasks</b></label></p>
<p><label><input type="checkbox" name="allow_email" value="1" {% if settings.allow_email %}checked{% endif %}> <b>Allow Claude to send emails to clients</b> (payment reminders, invoices)</label></p>
<p class="cc-muted">Claude always shows you a preview first and saves or sends only after you say yes. Nothing can ever be deleted through Claude. Each change appears in the Audit Log as "(by Claude connector)".</p>
<p><button class="cc-btn">Save</button></p></form></div>

<div class="cc-card"><h3>Recent access by Claude</h3>
<table class="cc-table"><tr><th>When</th><th>Key</th><th>Action</th><th>Detail</th></tr>
{% for a in access %}<tr><td>{{a.created_at}}</td><td>{{a.key_name or '—'}}</td><td>{{a.tool}}</td><td>{{a.detail}}</td></tr>{% else %}<tr><td colspan="4" class="cc-muted">Nothing yet.</td></tr>{% endfor %}</table></div>
{% endblock %}"""


def register_mcb_claude_connector(app, ns):
    if app.extensions.get('mcb_claude_connector'):
        return
    DBP = ns['DB']
    BASE = Path(ns['BASE'])
    UP = BASE / 'uploads'
    CATS = list(ns.get('DOCUMENT_CATEGORIES') or [])
    lock = threading.Lock()
    fails = {}

    def db():
        c = sqlite3.connect(DBP, timeout=30)
        c.row_factory = sqlite3.Row
        return c

    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS mcb_claude_keys(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, name TEXT,
            key_hash TEXT NOT NULL UNIQUE, prefix TEXT, active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, last_used_at TEXT);
        CREATE TABLE IF NOT EXISTS mcb_claude_settings(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS mcb_claude_oauth_clients(client_id TEXT PRIMARY KEY, name TEXT, redirect_uris TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS mcb_claude_oauth_codes(code_hash TEXT PRIMARY KEY, client_id TEXT, redirect_uri TEXT, challenge TEXT,
            user_id INTEGER, expires REAL, used INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS mcb_claude_access(id INTEGER PRIMARY KEY AUTOINCREMENT, key_id INTEGER, user_id INTEGER,
            tool TEXT, client_id INTEGER, document_ref TEXT, detail TEXT, ip TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

    with db() as c:                                          # 1.1 columns for signed-in (OAuth) access
        have = {r['name'] for r in c.execute('PRAGMA table_info(mcb_claude_keys)')}
        for col, typ in (('kind', "TEXT DEFAULT 'key'"), ('expires_at', 'REAL'), ('refresh_hash', 'TEXT'), ('refresh_expires', 'REAL'), ('client_id', 'TEXT')):
            if col not in have:
                c.execute('ALTER TABLE mcb_claude_keys ADD COLUMN %s %s' % (col, typ))

    # ------------------------------------------------------------------ settings
    def settings():
        with db() as c:
            r = c.execute("SELECT v FROM mcb_claude_settings WHERE k='main'").fetchone()
        s = json.loads(r['v']) if r else {}
        s.setdefault('enabled', True)
        s.setdefault('blocked_categories', [])
        s.setdefault('blocked_clients', [])
        s.setdefault('task_files', True)
        s.setdefault('allow_data', True)
        s.setdefault('allow_sql', True)
        s.setdefault('allow_changes', False)
        s.setdefault('allow_email', False)
        return s

    def save_settings(s):
        with db() as c:
            c.execute("INSERT INTO mcb_claude_settings(k,v) VALUES('main',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (json.dumps(s),))

    def categories():
        out = list(CATS)
        try:
            with db() as c:
                for r in c.execute("SELECT name FROM mcb_custom_document_categories ORDER BY name"):
                    if r['name'] not in out:
                        out.append(r['name'])
                for r in c.execute("SELECT DISTINCT category FROM client_documents WHERE COALESCE(category,'')<>'' ORDER BY category"):
                    if r['category'] not in out:
                        out.append(r['category'])
        except sqlite3.Error:
            pass
        return out

    def hkey(k):
        return hashlib.sha256(('mcb-claude-v1:' + k).encode()).hexdigest()

    def client_ip():
        return (request.headers.get('CF-Connecting-IP') or request.headers.get('X-Forwarded-For', '').split(',')[0]
                or request.remote_addr or '').strip()[:60]

    def note(key, tool, detail, client_id=None, ref=None):
        try:
            with db() as c:
                c.execute("INSERT INTO mcb_claude_access(key_id,user_id,tool,client_id,document_ref,detail,ip) VALUES(?,?,?,?,?,?,?)",
                          (key['id'] if key else None, key['user_id'] if key else None, tool, client_id, ref, detail[:500], client_ip()))
                c.execute("INSERT INTO audit_log(user_id,action,detail) VALUES(?,?,?)",
                          (key['user_id'] if key else None, 'Claude connector: ' + tool, detail[:500]))
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------------ Partner page
    bp = Blueprint('mcb_claude_connector', __name__)

    def partner():
        uid = session.get('uid')
        if not uid:
            return False
        with db() as c:
            r = c.execute('SELECT role,active FROM users WHERE id=?', (uid,)).fetchone()
        return bool(r and r['active'] and r['role'] == 'Partner')

    def base_url():
        try:
            return ns['app_base_url']().rstrip('/')
        except Exception:
            return request.host_url.rstrip('/')

    @bp.route('/claude-connector', methods=['GET', 'POST'])
    def manage():
        if not session.get('uid'):
            return redirect(url_for('login'))
        if not partner():
            flash('Only a Partner can manage the Claude connector.', 'danger')
            return redirect(url_for('dashboard'))
        new_key = None
        s = settings()
        if request.method == 'POST':
            tok = session.get('mcb_cc_csrf')
            if not tok or not secrets.compare_digest(tok, request.form.get('csrf', '')):
                abort(400)
            act = request.form.get('action')
            kid = request.form.get('key_id', type=int)
            with db() as c:
                if act == 'create':
                    new_key = 'mcbk_' + secrets.token_urlsafe(32)
                    name = (request.form.get('name') or '').strip()[:80] or ('Claude – ' + (session.get('name') or ''))
                    c.execute('INSERT INTO mcb_claude_keys(user_id,name,key_hash,prefix) VALUES(?,?,?,?)',
                              (session['uid'], name, hkey(new_key), new_key[:10]))
                    c.execute("INSERT INTO audit_log(user_id,action,detail) VALUES(?,?,?)", (session['uid'], 'Claude connector key created', name))
                elif act in ('disable', 'enable') and kid:
                    c.execute('UPDATE mcb_claude_keys SET active=? WHERE id=?', (1 if act == 'enable' else 0, kid))
                    c.execute("INSERT INTO audit_log(user_id,action,detail) VALUES(?,?,?)", (session['uid'], 'Claude connector key ' + act + 'd', 'Key ID %d' % kid))
                elif act == 'delete' and kid:
                    c.execute('DELETE FROM mcb_claude_keys WHERE id=? AND active=0', (kid,))
                    c.execute("INSERT INTO audit_log(user_id,action,detail) VALUES(?,?,?)", (session['uid'], 'Claude connector key deleted', 'Key ID %d' % kid))
                elif act == 'settings':
                    s = dict(enabled=bool(request.form.get('enabled')),
                             blocked_categories=request.form.getlist('blocked'),
                             blocked_clients=[int(x) for x in request.form.getlist('blocked_client') if x.isdigit()],
                             task_files=bool(request.form.get('task_files')),
                             allow_data=bool(request.form.get('allow_data')), allow_sql=bool(request.form.get('allow_sql')),
                             allow_changes=bool(request.form.get('allow_changes')), allow_email=bool(request.form.get('allow_email')))
                    save_settings(s)
                    c.execute("INSERT INTO audit_log(user_id,action,detail) VALUES(?,?,?)", (session['uid'], 'Claude connector settings saved',
                              'On' if s['enabled'] else 'Off'))
                    flash('Claude connector settings saved.', 'success')
        session['mcb_cc_csrf'] = session.get('mcb_cc_csrf') or secrets.token_urlsafe(24)
        with db() as c:
            keys = c.execute('SELECT k.*,u.full_name FROM mcb_claude_keys k LEFT JOIN users u ON u.id=k.user_id ORDER BY k.id DESC').fetchall()
            access = c.execute('SELECT a.*,k.name key_name FROM mcb_claude_access a LEFT JOIN mcb_claude_keys k ON k.id=a.key_id ORDER BY a.id DESC LIMIT 60').fetchall()
            clients = c.execute("SELECT id,COALESCE(NULLIF(business_name,''),name) name FROM clients ORDER BY name").fetchall()
        return render_template_string(PAGE, keys=keys, access=access, clients=clients, settings=s, categories=categories(),
                                      new_key=new_key, csrf=session['mcb_cc_csrf'], mcp_url=base_url() + '/mcp')

    # ------------------------------------------------------------------ time-limited original file link
    try:
        from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
        signer = URLSafeTimedSerializer(app.secret_key, salt='mcb-claude-file-v1')
    except Exception:                                    # pragma: no cover
        signer = None

    @bp.route('/claude-file/<token>')
    def file_link(token):
        if not signer:
            abort(404)
        try:
            ref = signer.loads(token, max_age=LINK_MINUTES * 60)
        except (BadSignature, SignatureExpired):
            return 'This link has expired. Ask Claude to open the document again.', 410
        with db() as c:
            k = c.execute('SELECT * FROM mcb_claude_keys WHERE id=? AND active=1', (ref.get('k'),)).fetchone()
        if not k or not settings()['enabled']:
            abort(403)
        row, path = load(ref['d'], settings())
        if not row or not path:
            abort(404)
        note(k, 'download link opened', '%s · %s' % (ref['d'], row['original_filename']), row.get('client_id'), ref['d'])
        return send_file(path, mimetype=row.get('mime_type') or None, as_attachment=False,
                         download_name=row['original_filename'], conditional=True)

    # ------------------------------------------------------------------ data helpers
    def cname(r):
        return (r['business_name'] or '').strip() or r['name']

    def resolve_client(c, s, value):
        v = str(value or '').strip()
        if not v:
            raise ValueError('Give a client name, PAN, GSTIN or client ID.')
        rows = []
        if v.isdigit():
            rows = c.execute('SELECT * FROM clients WHERE id=?', (int(v),)).fetchall()
        if not rows:
            up = v.upper()
            rows = c.execute('SELECT * FROM clients WHERE UPPER(pan)=? OR UPPER(gstin)=?', (up, up)).fetchall()
        if not rows:
            like = '%' + v + '%'
            rows = c.execute('SELECT * FROM clients WHERE name LIKE ? OR business_name LIKE ? ORDER BY name LIMIT 20', (like, like)).fetchall()
        rows = [r for r in rows if r['id'] not in s['blocked_clients']]
        if not rows:
            raise ValueError('No client found for "%s". Use find_clients to search.' % v)
        exact = [r for r in rows if v.casefold() in (r['name'].casefold(), (r['business_name'] or '').casefold())]
        if len(rows) > 1 and len(exact) != 1:
            return None, rows
        return (exact or rows)[0], rows

    def allowed_row(row, s):
        if row.get('client_id') in s['blocked_clients']:
            return False
        if row.get('category') and row['category'] in s['blocked_categories']:
            return False
        return True

    def safe_path(folder, sub, stored):
        base = (UP / folder).resolve()
        p = (base / str(sub) / stored).resolve()
        if base not in p.parents:
            return None
        return p if p.is_file() else None

    def load(ref, s):
        """ref 'D12' client document, 'T7' task working paper, 'R3' final task report."""
        m = re.fullmatch(r'([DTR]?)(\d+)', str(ref or '').strip().upper())
        if not m:
            raise ValueError('Document reference must look like D12 (from list_documents).')
        kind, i = m.group(1) or 'D', int(m.group(2))
        with db() as c:
            if kind == 'D':
                r = c.execute('SELECT * FROM client_documents WHERE id=?', (i,)).fetchone()
                row = dict(r) if r else None
                path = safe_path('client_documents', row['client_id'], row['stored_filename']) if row else None
            else:
                if not s['task_files']:
                    raise ValueError('Task files are not allowed for Claude (Claude Connector settings).')
                t = 'task_documents' if kind == 'T' else 'task_final_reports'
                r = c.execute('SELECT f.*,t.client_id tclient,t.title task_title FROM %s f LEFT JOIN tasks t ON t.id=f.task_id WHERE f.id=?' % t, (i,)).fetchone()
                row = dict(r) if r else None
                if row:
                    row['client_id'] = row.get('client_id') or row.get('tclient')
                    row['title'] = ('Working paper' if kind == 'T' else 'Final report') + ' – ' + (row.get('task_title') or '')
                    row['category'] = 'Task file'
                path = safe_path('task_documents' if kind == 'T' else 'task_reports', row['task_id'], row['stored_filename']) if row else None
        if not row:
            raise ValueError('Document %s not found.' % ref)
        if not allowed_row(row, s):
            raise ValueError('Document %s is blocked for Claude by the Partner.' % ref)
        if not path:
            raise ValueError('The file of document %s is missing from storage.' % ref)
        row['ref'] = kind + str(i)
        return row, path

    def size_txt(n):
        n = int(n or 0)
        return '%.1f MB' % (n / 1048576) if n >= 1048576 else '%d KB' % max(1, n // 1024)

    # ------------------------------------------------------------------ text extraction
    def pdf_password(stored):
        try:
            import mcb_document_passwords as mdp
            with db() as c:
                r = c.execute('SELECT cipher FROM mcb_document_passwords WHERE stored_filename=?', (stored,)).fetchone()
            if r:
                return mdp.protect(bytes(r['cipher']), mdp.ENTROPY, True).decode()
        except Exception:
            return None
        return None

    def read_pdf(path, row, out):
        try:
            from pypdf import PdfReader
        except Exception:
            out.append('(PDF text reader not installed on the server – use the download link.)')
            return []
        imgs = []
        try:
            rd = PdfReader(str(path))
            if rd.is_encrypted:
                pw = pdf_password(row.get('stored_filename'))
                if not pw or not rd.decrypt(pw):
                    out.append('(This PDF is password protected and no saved password works – use the download link.)')
                    return []
            out.append('Pages: %d' % len(rd.pages))
            text, total = [], 0
            for n, pg in enumerate(rd.pages, 1):
                t = (pg.extract_text() or '').strip()
                if t:
                    text.append('--- page %d ---\n%s' % (n, t))
                    total += len(t)
                if total > MAX_TEXT:
                    text.append('… (text cut; open the original for the rest)')
                    break
            if total < 40 * max(1, min(len(rd.pages), 3)):      # scanned PDF: send page pictures instead
                for pg in rd.pages[:MAX_IMAGES]:
                    try:
                        for im in pg.images[:1]:
                            imgs.append(im.data)
                    except Exception:
                        pass
                out.append('(Scanned PDF – little text inside; page pictures are attached.)' if imgs else '(Scanned PDF – no readable text.)')
            out.append('\n'.join(text))
        except Exception as e:
            out.append('(Could not read the PDF: %s)' % str(e)[:120])
        return imgs

    def read_xlsx(path, out):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
            total = 0
            for ws in wb.worksheets[:8]:
                out.append('--- sheet %s ---' % ws.title)
                for row in ws.iter_rows(values_only=True):
                    vals = ['' if v is None else str(v) for v in row]
                    if any(vals):
                        line = ' | '.join(vals).rstrip(' |')
                        out.append(line)
                        total += len(line)
                    if total > MAX_TEXT:
                        out.append('… (cut)')
                        return
        except Exception as e:
            out.append('(Could not read the Excel file: %s)' % str(e)[:120])

    def read_docx(path, out):
        try:
            with zipfile.ZipFile(str(path)) as z:
                xml = z.read('word/document.xml').decode('utf8', 'ignore')
            xml = re.sub(r'</w:p>', '\n', xml)
            out.append(re.sub(r'<[^>]+>', '', xml)[:MAX_TEXT])
        except Exception as e:
            out.append('(Could not read the Word file: %s)' % str(e)[:120])

    def shrink(data):
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            im.thumbnail((1800, 1800))
            if im.mode not in ('RGB', 'L'):
                im = im.convert('RGB')
            b = io.BytesIO()
            im.save(b, 'JPEG', quality=82)
            return b.getvalue(), 'image/jpeg'
        except Exception:
            return (data, 'image/jpeg') if len(data) <= MAX_IMAGE else (None, None)

    # ------------------------------------------------------------------ tools
    TOOLS = [
        dict(name='find_clients', title='Find clients in MCB',
             description='Search M C B & Co. clients by name, business name, PAN, GSTIN or client ID. Returns client ID, name, PAN, GSTIN and number of documents.',
             inputSchema={'type': 'object', 'properties': {'query': {'type': 'string', 'description': 'Name, part of the name, PAN, GSTIN or client ID'}}, 'required': ['query']},
             annotations={'readOnlyHint': True, 'openWorldHint': False}),
        dict(name='list_documents', title='List a client\'s documents',
             description='List documents stored in MCB for one client (newest first). Optional filters: category (e.g. Income Tax, GST, TDS, Audit, Financial Statements, Notice), financial_year (e.g. 2025-26), assessment_year, text search. Each document has a reference like D12 for get_document.',
             inputSchema={'type': 'object', 'properties': {
                 'client': {'type': 'string', 'description': 'Client name, PAN, GSTIN or client ID'},
                 'category': {'type': 'string'}, 'financial_year': {'type': 'string'}, 'assessment_year': {'type': 'string'},
                 'search': {'type': 'string', 'description': 'Words in the title, file name or description'},
                 'include_task_files': {'type': 'boolean', 'description': 'Also list task working papers and final reports'},
                 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}, 'required': ['client']},
             annotations={'readOnlyHint': True, 'openWorldHint': False}),
        dict(name='get_document', title='Open a document from MCB',
             description='Open one MCB document by its reference (D12, T7 or R3 from list_documents). Returns the details, the readable text (PDF, Excel, Word, text), page pictures for images or scanned PDFs, and a 15-minute link to the original file.',
             inputSchema={'type': 'object', 'properties': {'document': {'type': 'string', 'description': 'Reference such as D12'}}, 'required': ['document']},
             annotations={'readOnlyHint': True, 'openWorldHint': False}),
    ]

    def t_find(key, s, a):
        q = str(a.get('query') or '').strip()
        if not q:
            raise ValueError('Give a name, PAN, GSTIN or client ID.')
        like = '%' + q + '%'
        with db() as c:
            rows = c.execute("""SELECT c.*,(SELECT COUNT(*) FROM client_documents d WHERE d.client_id=c.id) docs FROM clients c
                WHERE c.name LIKE ? OR c.business_name LIKE ? OR UPPER(c.pan)=UPPER(?) OR UPPER(c.gstin)=UPPER(?) OR c.id=?
                ORDER BY c.name LIMIT 30""", (like, like, q, q, int(q) if q.isdigit() else -1)).fetchall()
        rows = [r for r in rows if r['id'] not in s['blocked_clients']]
        note(key, 'find_clients', 'Search "%s" – %d found' % (q, len(rows)))
        if not rows:
            return 'No client found for "%s".' % q
        lines = ['%d client(s) found:' % len(rows)]
        for r in rows:
            lines.append('• ID %d · %s%s · %s · PAN %s%s · %d document(s) · %s' % (
                r['id'], cname(r), (' (' + r['name'] + ')') if (r['business_name'] or '').strip() and r['business_name'].strip() != r['name'] else '',
                r['entity'] or '-', r['pan'] or '-', (' · GSTIN ' + r['gstin']) if r['gstin'] else '', r['docs'], r['status']))
        return '\n'.join(lines)

    def t_list(key, s, a):
        with db() as c:
            cl, many = resolve_client(c, s, a.get('client'))
            if cl is None:
                note(key, 'list_documents', 'Client "%s" ambiguous' % a.get('client'))
                return 'More than one client matches "%s" – say which one (use the ID):\n' % a.get('client') + '\n'.join(
                    '• ID %d · %s · PAN %s' % (r['id'], cname(r), r['pan'] or '-') for r in many[:20])
            sql = 'SELECT * FROM client_documents WHERE client_id=?'
            args = [cl['id']]
            for f, col in (('category', 'category'), ('financial_year', 'financial_year'), ('assessment_year', 'assessment_year')):
                v = str(a.get(f) or '').strip()
                if v:
                    sql += ' AND REPLACE(LOWER(%s),\' \',\'\') LIKE ?' % col
                    args.append('%' + v.lower().replace(' ', '') + '%')
            v = str(a.get('search') or '').strip()
            if v:
                sql += ' AND (title LIKE ? OR original_filename LIKE ? OR description LIKE ?)'
                args += ['%' + v + '%'] * 3
            lim = max(1, min(int(a.get('limit') or 60), 200))
            rows = [dict(r) for r in c.execute(sql + ' ORDER BY COALESCE(document_date,uploaded_at) DESC,id DESC', args).fetchall()]
            hidden = len([r for r in rows if not allowed_row(r, s)])
            rows = [r for r in rows if allowed_row(r, s)]
            task_rows = []
            if a.get('include_task_files') and s['task_files']:
                for t, k in (('task_documents', 'T'), ('task_final_reports', 'R')):
                    try:
                        for r in c.execute('SELECT f.*,t.title task_title FROM %s f JOIN tasks t ON t.id=f.task_id WHERE t.client_id=? ORDER BY f.uploaded_at DESC' % t, (cl['id'],)):
                            r = dict(r)
                            if v and v.lower() not in (r['original_filename'] + ' ' + (r.get('task_title') or '')).lower():
                                continue
                            r['ref'] = k + str(r['id'])
                            task_rows.append(r)
                    except sqlite3.Error:
                        pass
        note(key, 'list_documents', '%s – %d listed' % (cname(cl), len(rows) + len(task_rows)), cl['id'])
        out = ['Client: %s (ID %d, PAN %s) – %d document(s)%s' % (cname(cl), cl['id'], cl['pan'] or '-', len(rows),
               ('; %d hidden by Partner settings' % hidden) if hidden else '')]
        for r in rows[:lim]:
            out.append('• D%d · %s · %s%s%s · %s · %s · %s' % (
                r['id'], r['title'], r['category'], (' · FY ' + r['financial_year']) if r['financial_year'] else '',
                (' · AY ' + r['assessment_year']) if r['assessment_year'] else '',
                r['document_date'] or (r['uploaded_at'] or '')[:10], r['original_filename'], size_txt(r['file_size'])))
        if len(rows) > lim:
            out.append('… %d more; narrow with category, financial_year or search.' % (len(rows) - lim))
        if task_rows:
            out.append('Task files:')
            for r in task_rows[:lim]:
                out.append('• %s · %s · task "%s" · %s · %s' % (r['ref'], r['original_filename'], r.get('task_title') or '',
                           (r['uploaded_at'] or '')[:10], size_txt(r['file_size'])))
        return '\n'.join(out)

    def t_get(key, s, a):
        row, path = load(a.get('document'), s)
        with db() as c:
            cl = c.execute('SELECT * FROM clients WHERE id=?', (row.get('client_id'),)).fetchone()
        ext = (row.get('file_ext') or Path(row['original_filename']).suffix or '').lower().lstrip('.')
        head = ['Document %s: %s' % (row['ref'], row.get('title') or row['original_filename']),
                'Client: %s' % (cname(cl) if cl else '-'),
                'Category: %s%s%s' % (row.get('category') or '-', (' · FY ' + row['financial_year']) if row.get('financial_year') else '',
                                      (' · AY ' + row['assessment_year']) if row.get('assessment_year') else ''),
                'File: %s (%s) · uploaded %s' % (row['original_filename'], size_txt(row.get('file_size')), (row.get('uploaded_at') or '')[:16])]
        if row.get('description'):
            head.append('Description: ' + row['description'])
        if signer:
            head.append('Original file (link valid %d minutes): %s/claude-file/%s' % (
                LINK_MINUTES, base_url(), signer.dumps({'d': row['ref'], 'k': key['id']})))
        body, imgs = [], []
        if ext == 'pdf':
            imgs = read_pdf(path, row, body)
        elif ext in ('xlsx', 'xlsm'):
            read_xlsx(path, body)
        elif ext == 'docx':
            read_docx(path, body)
        elif ext in ('txt', 'csv', 'json', 'xml', 'html', 'htm'):
            body.append(path.read_bytes()[:MAX_TEXT * 2].decode('utf8', 'ignore')[:MAX_TEXT])
        elif ext in ('jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tif', 'tiff'):
            imgs = [path.read_bytes()]
        else:
            body.append('(This file type cannot be read here – use the download link.)')
        note(key, 'get_document', '%s · %s' % (row['ref'], row['original_filename']), row.get('client_id'), row['ref'])
        content = [{'type': 'text', 'text': '\n'.join(head) + ('\n\n' + '\n'.join(body) if body else '')}]
        for data in imgs[:MAX_IMAGES]:
            d, mt = shrink(data)
            if d:
                content.append({'type': 'image', 'data': base64.b64encode(d).decode(), 'mimeType': mt})
        return content

    # ================================================================== 1.2: all MCB data + office work
    from contextlib import contextmanager
    from datetime import date as _date, datetime as _dt
    from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

    DENY_TABLE = re.compile(r'(token|secret|passw|vault|chat|push|oauth|claude_keys|ext_portal|saved_client_links|prefill|'
                            r'import_batch|meeting|call_rings|call_answers|docpass|session|otp)', re.I)
    DENY_COL = re.compile(r'(passw|secret|token|hash$|cipher|private_key|api_key|^otp|subscription|^endpoint$)', re.I)
    MODES = ('Cash', 'UPI', 'Bank Transfer', 'Cheque', 'Other')
    STATUSES = ('Pending', 'In Progress', 'Pending clarification from client', 'Completed')

    def money(v):
        try:
            d = Decimal(str(v if v not in (None, '') else 0))
            if not d.is_finite():
                raise InvalidOperation
            return d.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError):
            raise ValueError('"%s" is not a valid amount.' % v)

    def rs(v):
        v = money(v)
        neg = v < 0
        v = abs(v)
        whole, paise = divmod(int(v * 100), 100)
        s = str(whole)
        if len(s) > 3:                                   # Indian grouping 12,34,567
            head, tail = s[:-3], s[-3:]
            parts = []
            while len(head) > 2:
                parts.insert(0, head[-2:])
                head = head[:-2]
            if head:
                parts.insert(0, head)
            s = ','.join(parts) + ',' + tail
        return ('-' if neg else '') + 'Rs. ' + s + '.%02d' % paise

    def day(v, field='date', default_today=True, allow_future=True):
        v = str(v or '').strip()
        if not v:
            if default_today:
                return _date.today()
            return None
        for f in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%d.%m.%Y'):
            try:
                d = _dt.strptime(v, f).date()
                break
            except ValueError:
                d = None
        if not d:
            raise ValueError('Give %s as YYYY-MM-DD or DD-MM-YYYY (got "%s").' % (field, v))
        if not allow_future and d > _date.today():
            raise ValueError('%s cannot be in the future.' % field.capitalize())
        return d

    def need(s, what):
        if what == 'data' and not s.get('allow_data', True):
            raise ValueError('Reading MCB office data (clients, tasks, billing) is switched off on the Claude Connector page.')
        if what == 'changes' and not s.get('allow_changes'):
            raise ValueError('Claude is not allowed to make changes in MCB. A Partner can switch on "Allow Claude to create bills, '
                             'record receipts and create / update tasks" on the Claude Connector page.')
        if what == 'email' and not s.get('allow_email'):
            raise ValueError('Claude is not allowed to send emails from MCB. A Partner can switch on "Allow Claude to send emails '
                             'to clients" on the Claude Connector page.')

    def one_client(c, s, value):
        cl, many = resolve_client(c, s, value)
        if cl is None:
            raise ValueError('More than one client matches "%s" – say which one (use the ID):\n' % value + '\n'.join(
                '• ID %d · %s · PAN %s' % (r['id'], cname(r), r['pan'] or '-') for r in many[:20]))
        return cl

    def find_user(c, value, default_uid=None):
        v = str(value or '').strip()
        if not v:
            if default_uid is None:
                return None
            return c.execute('SELECT * FROM users WHERE id=?', (default_uid,)).fetchone()
        rows = []
        if v.isdigit():
            rows = c.execute('SELECT * FROM users WHERE id=? AND active=1', (int(v),)).fetchall()
        if not rows:
            rows = c.execute('SELECT * FROM users WHERE active=1 AND (LOWER(full_name)=LOWER(?) OR LOWER(username)=LOWER(?))', (v, v)).fetchall()
        if not rows:
            rows = c.execute('SELECT * FROM users WHERE active=1 AND full_name LIKE ?', ('%' + v + '%',)).fetchall()
        if len(rows) != 1:
            alls = c.execute('SELECT id,full_name,role FROM users WHERE active=1 ORDER BY full_name').fetchall()
            raise ValueError(('No' if not rows else 'More than one') + ' active user matches "%s". Users: ' % v +
                             '; '.join('%s (ID %d, %s)' % (u['full_name'], u['id'], u['role']) for u in alls))
        return rows[0]

    def bill_rows(c, s, client_id=None, outstanding=False, frm=None, to=None, bill_ids=None):
        sql = ('SELECT b.*,c.name client_name,c.business_name,c.email cemail,d.tax_type,d.gross_value,d.cgst_amount,d.sgst_amount,'
               'd.igst_amount FROM billing b JOIN clients c ON c.id=b.client_id LEFT JOIN invoice_details d ON d.billing_id=b.id WHERE 1=1')
        a = []
        if client_id:
            sql += ' AND b.client_id=?'
            a.append(client_id)
        if frm:
            sql += ' AND b.bill_date>=?'
            a.append(frm.isoformat())
        if to:
            sql += ' AND b.bill_date<=?'
            a.append(to.isoformat())
        if bill_ids:
            sql += ' AND b.id IN (%s)' % ','.join('?' * len(bill_ids))
            a += list(bill_ids)
        rows = [dict(r) for r in c.execute(sql + ' ORDER BY b.bill_date,b.id', a)]
        rows = [r for r in rows if r['client_id'] not in s['blocked_clients']]
        for r in rows:
            r['amt'], r['rec'] = money(r['amount']), money(r['received'])
            r['bal'] = r['amt'] - r['rec']
            try:
                r['age'] = (_date.today() - _date.fromisoformat(r['bill_date'])).days
            except Exception:
                r['age'] = None
        if outstanding:
            rows = [r for r in rows if r['bal'] > 0]
        return rows

    def find_bill(c, s, value):
        v = str(value or '').strip()
        if not v:
            raise ValueError('Give the bill number (e.g. G/2526/012) or bill ID.')
        r = c.execute('SELECT * FROM billing WHERE UPPER(invoice_no)=UPPER(?)', (v,)).fetchone()
        if not r and v.isdigit():
            r = c.execute('SELECT * FROM billing WHERE id=?', (int(v),)).fetchone()
        if not r:
            r2 = c.execute('SELECT * FROM billing WHERE invoice_no LIKE ?', ('%' + v,)).fetchall()
            if len(r2) == 1:
                r = r2[0]
            elif len(r2) > 1:
                raise ValueError('More than one bill ends with "%s": %s' % (v, ', '.join(x['invoice_no'] or str(x['id']) for x in r2[:15])))
        if not r or r['client_id'] in s['blocked_clients']:
            raise ValueError('Bill "%s" not found.' % v)
        return r

    @contextmanager
    def as_partner(key):
        """Run MCB's own functions as the Partner who connected Claude (fresh, throw-away request context)."""
        with db() as c:
            u = c.execute('SELECT id,full_name,role,username,active FROM users WHERE id=?', (key['user_id'],)).fetchone()
        if not u or not u['active'] or u['role'] != 'Partner':
            raise ValueError('The Partner account behind this connection is no longer active.')
        with app.test_request_context('/', base_url=base_url() + '/'):
            session['uid'], session['role'], session['name'], session['username'] = u['id'], u['role'], u['full_name'], u['username']
            yield u

    def fingerprint(tool, a):
        clean = {k: v for k, v in a.items() if k != 'confirm'}
        return hashlib.sha256((tool + json.dumps(clean, sort_keys=True, default=str)).encode()).hexdigest()

    def done_before(tool, a):
        with db() as c:
            c.execute('CREATE TABLE IF NOT EXISTS mcb_claude_actions(fp TEXT, tool TEXT, result TEXT, created REAL)')
            r = c.execute('SELECT result FROM mcb_claude_actions WHERE fp=? AND created>? ORDER BY created DESC',
                          (fingerprint(tool, a), time.time() - 900)).fetchone()
        return r['result'] if r else None

    def remember(tool, a, result):
        with db() as c:
            c.execute('CREATE TABLE IF NOT EXISTS mcb_claude_actions(fp TEXT, tool TEXT, result TEXT, created REAL)')
            c.execute('INSERT INTO mcb_claude_actions VALUES(?,?,?,?)', (fingerprint(tool, a), tool, result[:4000], time.time()))

    def preview(tool, lines):
        return ('PREVIEW ONLY – nothing has been saved or sent yet.\n' + '\n'.join(lines) +
                '\n\nShow this to the user. Only if they clearly agree, call %s again with exactly the same details plus confirm=true.' % tool)

    def confirmed(a):
        return a.get('confirm') is True or str(a.get('confirm')).lower() == 'true'

    # ------------------------------------------------------------------ read tools
    def t_profile(key, s, a):
        need(s, 'data')
        with db() as c:
            cl = one_client(c, s, a.get('client'))
            out = ['Client ID %d: %s' % (cl['id'], cname(cl))]
            for label, col in (('Name', 'name'), ('Business name', 'business_name'), ('Entity', 'entity'), ('PAN', 'pan'),
                               ('GSTIN', 'gstin'), ('TAN', 'tan'), ('Date of birth / incorporation', 'date_of_birth'),
                               ('Mobile', 'mobile'), ('Email', 'email'), ('Address', 'address'), ('Services', 'services'),
                               ('Status', 'status'), ('Notes', 'notes'), ('Client since', 'created_at')):
                try:
                    if cl[col]:
                        out.append('%s: %s' % (label, cl[col]))
                except (IndexError, KeyError):
                    pass
            try:
                if cl['mcb_cost_center_id']:
                    cc = c.execute('SELECT name FROM mcb_cost_centres WHERE id=?', (cl['mcb_cost_center_id'],)).fetchone()
                    if cc:
                        out.append('Cost centre: ' + cc['name'])
            except (IndexError, KeyError, sqlite3.Error):
                pass
            try:
                p = c.execute('SELECT profile_json FROM mcb_client_personal_profile WHERE client_id=?', (cl['id'],)).fetchone()
                if p:
                    extra = json.loads(p['profile_json'] or '{}')
                    items = ['%s: %s' % (k.replace('_', ' ').capitalize(), v) for k, v in extra.items()
                             if v not in (None, '', [], {}) and not DENY_COL.search(k)]
                    if items:
                        out.append('Other profile details: ' + ' · '.join(items))
            except (sqlite3.Error, ValueError):
                pass
            bills = bill_rows(c, s, cl['id'])
            billed = sum((b['amt'] for b in bills), Decimal(0))
            rec = sum((b['rec'] for b in bills), Decimal(0))
            out.append('Billing: %d bill(s), billed %s, received %s, outstanding %s' % (len(bills), rs(billed), rs(rec), rs(billed - rec)))
            t = c.execute("SELECT SUM(LOWER(TRIM(COALESCE(status,'')))<>'completed') open,COUNT(*) n FROM tasks WHERE client_id=?", (cl['id'],)).fetchone()
            co = c.execute("SELECT SUM(LOWER(TRIM(COALESCE(status,'')))<>'completed' AND LOWER(TRIM(COALESCE(status,'')))<>'filed') open,COUNT(*) n FROM compliance WHERE client_id=?", (cl['id'],)).fetchone()
            d = c.execute('SELECT COUNT(*) n FROM client_documents WHERE client_id=?', (cl['id'],)).fetchone()
            out.append('Tasks: %d open of %d · Compliance: %d open of %d · Documents: %d' % (t['open'] or 0, t['n'], co['open'] or 0, co['n'], d['n']))
        note(key, 'client_profile', cname(cl), cl['id'])
        return '\n'.join(out)

    def t_bills(key, s, a):
        need(s, 'data')
        with db() as c:
            cl = one_client(c, s, a.get('client')) if str(a.get('client') or '').strip() else None
            rows = bill_rows(c, s, cl['id'] if cl else None, bool(a.get('outstanding_only')),
                             day(a.get('from_date'), 'from_date', False), day(a.get('to_date'), 'to_date', False))
            rc = {}
            if rows:
                ids = [r['id'] for r in rows]
                for i in range(0, len(ids), 500):
                    part = ids[i:i + 500]
                    for x in c.execute('SELECT * FROM mcb_fee_receipts WHERE voided=0 AND billing_id IN (%s) ORDER BY receipt_date,id' % ','.join('?' * len(part)), part):
                        rc.setdefault(x['billing_id'], []).append(x)
        lim = max(1, min(int(a.get('limit') or 100), 500))
        tot = [sum((r[k] for r in rows), Decimal(0)) for k in ('amt', 'rec', 'bal')]
        out = ['%s – %d bill(s)%s: billed %s, received %s, balance %s' % (
            cname(cl) if cl else 'All clients', len(rows), ' with balance due' if a.get('outstanding_only') else '', rs(tot[0]), rs(tot[1]), rs(tot[2]))]
        for r in rows[-lim:][::-1]:
            line = '• %s · %s · %s · %s · amount %s · received %s · balance %s%s' % (
                r['invoice_no'] or 'Bill #%d' % r['id'], r['bill_date'] or '-', '' if cl else cname(r), r['service'] or '',
                rs(r['amt']), rs(r['rec']), rs(r['bal']), (' · %d days old' % r['age']) if r['bal'] > 0 and r['age'] is not None else '')
            line = line.replace(' ·  · ', ' · ')
            for x in rc.get(r['id'], []):
                line += '\n    receipt %s · %s · %s · %s %s' % (x['number'], x['receipt_date'], rs(x['amount']), x['mode'] or '', x['reference'] or '')
            out.append(line)
        if len(rows) > lim:
            out.append('… %d older bill(s) not shown; use from_date / to_date or limit.' % (len(rows) - lim))
        note(key, 'list_bills', '%s – %d bills' % (cname(cl) if cl else 'all', len(rows)), cl['id'] if cl else None)
        return '\n'.join(out)

    def t_outstanding(key, s, a):
        need(s, 'data')
        with db() as c:
            rows = bill_rows(c, s, None, True)
            cls = {r['id']: r for r in c.execute('SELECT id,name,business_name,email,mobile FROM clients')}
        g = {}
        for r in rows:
            x = g.setdefault(r['client_id'], dict(bal=Decimal(0), b=[Decimal(0)] * 4, n=0, oldest=r['bill_date']))
            x['bal'] += r['bal']
            x['n'] += 1
            age = r['age'] or 0
            x['b'][0 if age <= 30 else 1 if age <= 60 else 2 if age <= 90 else 3] += r['bal']
        mn = money(a.get('min_balance') or 0)
        items = sorted(((cid, x) for cid, x in g.items() if x['bal'] >= mn), key=lambda t: -t[1]['bal'])
        tot = sum((x['bal'] for _, x in items), Decimal(0))
        aging = [sum((x['b'][i] for _, x in items), Decimal(0)) for i in range(4)]
        out = ['Outstanding fees: %s from %d client(s). Ageing: 0-30 days %s · 31-60 %s · 61-90 %s · over 90 %s' % (
            rs(tot), len(items), rs(aging[0]), rs(aging[1]), rs(aging[2]), rs(aging[3]))]
        lim = max(1, min(int(a.get('limit') or 100), 500))
        for cid, x in items[:lim]:
            cl = cls.get(cid)
            out.append('• ID %d · %s · %s due on %d bill(s) · oldest %s · over 90 days %s · email %s · mobile %s' % (
                cid, cname(cl) if cl else '#%d' % cid, rs(x['bal']), x['n'], x['oldest'] or '-', rs(x['b'][3]),
                (cl['email'] if cl else '') or '—', (cl['mobile'] if cl else '') or '—'))
        note(key, 'outstanding', '%d clients, %s' % (len(items), rs(tot)))
        return '\n'.join(out)

    def t_tasks(key, s, a):
        need(s, 'data')
        sql = ('SELECT t.*,c.name client_name,c.business_name,u.full_name assignee,f.full_name assigner FROM tasks t '
               'LEFT JOIN clients c ON c.id=t.client_id LEFT JOIN users u ON u.id=t.assigned_to LEFT JOIN users f ON f.id=t.assigned_from WHERE 1=1')
        args = []
        with db() as c:
            cl = None
            if str(a.get('client') or '').strip():
                cl = one_client(c, s, a.get('client'))
                sql += ' AND t.client_id=?'
                args.append(cl['id'])
            if str(a.get('assigned_to') or '').strip():
                u = find_user(c, a.get('assigned_to'))
                sql += ' AND t.assigned_to=?'
                args.append(u['id'])
            st = str(a.get('status') or 'open').strip()
            if st.lower() in ('open', 'active', 'pending all'):
                sql += " AND LOWER(TRIM(COALESCE(t.status,'')))<>'completed'"
            elif st.lower() == 'completed':
                sql += " AND LOWER(TRIM(COALESCE(t.status,'')))='completed'"
            elif st.lower() != 'all':
                sql += ' AND LOWER(TRIM(t.status))=LOWER(?)'
                args.append(st)
            if a.get('overdue_only'):
                sql += " AND t.due_date<? AND LOWER(TRIM(COALESCE(t.status,'')))<>'completed'"
                args.append(_date.today().isoformat())
            if str(a.get('search') or '').strip():
                sql += ' AND (t.title LIKE ? OR t.remarks LIKE ? OR t.category LIKE ?)'
                args += ['%' + a['search'].strip() + '%'] * 3
            rows = [r for r in c.execute(sql + " ORDER BY COALESCE(t.due_date,'9999-12-31'),t.id DESC", args)
                    if r['client_id'] not in s['blocked_clients']]
        lim = max(1, min(int(a.get('limit') or 100), 500))
        today = _date.today().isoformat()
        out = ['%d task(s)%s (status: %s):' % (len(rows), (' for ' + cname(cl)) if cl else '', st)]
        for r in rows[:lim]:
            od = r['due_date'] and r['due_date'] < today and (r['status'] or '').lower() != 'completed'
            out.append('• T#%d · %s · %s · %s · to %s (from %s) · due %s%s · %s priority · %s%s%s' % (
                r['id'], r['title'], (r['business_name'] or r['client_name'] or 'Office / General'), r['category'] or '-',
                r['assignee'] or '-', r['assigner'] or '-', r['due_date'] or '-', ' (OVERDUE)' if od else '', r['priority'] or '-',
                r['status'] or '-', (' · completed ' + r['completion_date']) if r['completion_date'] else '',
                (' · remarks: ' + r['remarks']) if r['remarks'] else ''))
        if len(rows) > lim:
            out.append('… %d more.' % (len(rows) - lim))
        note(key, 'list_tasks', '%d tasks' % len(rows), cl['id'] if cl else None)
        return '\n'.join(out)

    def t_compliance(key, s, a):
        need(s, 'data')
        sql = 'SELECT co.*,c.name client_name,c.business_name FROM compliance co JOIN clients c ON c.id=co.client_id WHERE 1=1'
        args = []
        with db() as c:
            cl = None
            if str(a.get('client') or '').strip():
                cl = one_client(c, s, a.get('client'))
                sql += ' AND co.client_id=?'
                args.append(cl['id'])
            st = str(a.get('status') or 'open').strip()
            if st.lower() in ('open', 'pending all'):
                sql += " AND LOWER(TRIM(COALESCE(co.status,''))) NOT IN ('completed','filed','done')"
            elif st.lower() != 'all':
                sql += ' AND LOWER(TRIM(co.status))=LOWER(?)'
                args.append(st)
            if a.get('due_within_days') not in (None, ''):
                sql += " AND co.due_date<=date('now','+%d day')" % max(0, min(int(a['due_within_days']), 3660))
            if str(a.get('search') or '').strip():
                sql += ' AND (co.compliance_type LIKE ? OR co.category LIKE ? OR co.period LIKE ?)'
                args += ['%' + a['search'].strip() + '%'] * 3
            rows = [r for r in c.execute(sql + " ORDER BY COALESCE(co.due_date,'9999-12-31')", args) if r['client_id'] not in s['blocked_clients']]
        lim = max(1, min(int(a.get('limit') or 100), 500))
        out = ['%d compliance item(s)%s (status: %s):' % (len(rows), (' for ' + cname(cl)) if cl else '', st)]
        for r in rows[:lim]:
            out.append('• C#%d · %s · %s · %s · period %s · due %s · %s%s' % (
                r['id'], r['business_name'] or r['client_name'], r['category'] or '-', r['compliance_type'], r['period'] or '-',
                r['due_date'] or '-', r['status'] or '-', (' · ' + r['remarks']) if r['remarks'] else ''))
        if len(rows) > lim:
            out.append('… %d more.' % (len(rows) - lim))
        note(key, 'list_compliance', '%d items' % len(rows), cl['id'] if cl else None)
        return '\n'.join(out)

    def t_users(key, s, a):
        need(s, 'data')
        with db() as c:
            rows = c.execute('SELECT u.id,u.full_name,u.role,u.email,u.mobile,u.active,'
                             "(SELECT COUNT(*) FROM tasks t WHERE t.assigned_to=u.id AND LOWER(TRIM(COALESCE(t.status,'')))<>'completed') open "
                             'FROM users u ORDER BY u.active DESC,u.full_name').fetchall()
        note(key, 'list_users', '%d users' % len(rows))
        return '\n'.join(['MCB users (staff):'] + ['• ID %d · %s · %s · %s · %s · %d open task(s)%s' % (
            r['id'], r['full_name'], r['role'], r['email'] or 'no email', r['mobile'] or 'no mobile', r['open'],
            '' if r['active'] else ' · INACTIVE') for r in rows])

    # ------------------------------------------------------------------ read-only SQL over the whole office database
    def ro_db(s):
        c = sqlite3.connect('file:%s?mode=ro' % Path(DBP).as_posix(), uri=True, timeout=30)
        c.row_factory = sqlite3.Row
        bc = [int(x) for x in s['blocked_clients']]
        bcat = [str(x) for x in s['blocked_categories']]
        scoped = set()
        if bc or bcat:
            ids = ','.join(str(x) for x in bc) or '-1'
            tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for t in tables:
                if DENY_TABLE.search(t):
                    continue
                cols = {r[1] for r in c.execute('PRAGMA table_info("%s")' % t.replace('"', ''))}
                conds = []
                if t == 'clients':
                    conds.append('id NOT IN (%s)' % ids)
                elif 'client_id' in cols:
                    conds.append('(client_id IS NULL OR client_id NOT IN (%s))' % ids)
                elif 'billing_id' in cols:
                    conds.append('billing_id NOT IN (SELECT id FROM main.billing WHERE client_id IN (%s))' % ids)
                elif 'task_id' in cols:
                    conds.append('task_id NOT IN (SELECT id FROM main.tasks WHERE client_id IN (%s))' % ids)
                if t == 'client_documents' and bcat:
                    conds.append('COALESCE(category,\'\') NOT IN (%s)' % ','.join("'" + x.replace("'", "''") + "'" for x in bcat))
                if conds:
                    c.execute('CREATE TEMP VIEW "%s" AS SELECT * FROM main."%s" WHERE %s' % (t, t, ' AND '.join(conds)))
                    scoped.add(t.lower())
        ok, deny, ignore = sqlite3.SQLITE_OK, sqlite3.SQLITE_DENY, sqlite3.SQLITE_IGNORE

        def authz(action, a1, a2, dbname, src):
            if action == sqlite3.SQLITE_SELECT:
                return ok
            if action == sqlite3.SQLITE_READ:
                t = (a1 or '')
                if DENY_TABLE.search(t):
                    return deny
                if a2 and DENY_COL.search(a2):
                    return ignore
                if t.lower() in scoped and dbname == 'main' and not src:
                    return deny                                      # blocked clients: only through the filtered view
                return ok
            if action == sqlite3.SQLITE_FUNCTION:
                return deny if (a2 or '').lower() in ('load_extension', 'readfile', 'writefile', 'edit', 'fts3_tokenizer') else ok
            if action == getattr(sqlite3, 'SQLITE_RECURSIVE', 33):
                return ok
            return deny
        c.set_authorizer(authz)
        return c

    def t_tables(key, s, a):
        need(s, 'data')
        if not s.get('allow_sql', True):
            raise ValueError('Reports by query are switched off on the Claude Connector page.')
        out = ['MCB database tables you can query with query_mcb (SQLite). Password / key / vault / chat tables are not available.']
        with db() as c:
            for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
                if DENY_TABLE.search(t):
                    continue
                cols = [r[1] for r in c.execute('PRAGMA table_info("%s")' % t.replace('"', '')) if not DENY_COL.search(r[1])]
                n = c.execute('SELECT COUNT(*) FROM "%s"' % t.replace('"', '')).fetchone()[0]
                out.append('• %s (%d rows): %s' % (t, n, ', '.join(cols)))
        out.append('Key links: billing.client_id→clients.id; invoice_items/invoice_details/mcb_fee_receipts.billing_id→billing.id; '
                   'tasks.client_id→clients.id, tasks.assigned_to/assigned_from→users.id; compliance.client_id→clients.id. '
                   'Amounts in mcb_fee_receipts.amount are text – use CAST(amount AS REAL). Receipts with voided=1 are cancelled.')
        note(key, 'list_tables', 'schema')
        return '\n'.join(out)

    def t_query(key, s, a):
        need(s, 'data')
        if not s.get('allow_sql', True):
            raise ValueError('Reports by query are switched off on the Claude Connector page.')
        q = str(a.get('sql') or '').strip().rstrip(';').strip()
        if not q or not re.match(r'(?is)^\s*(select|with)\b', q) or ';' in q:
            raise ValueError('Give one SELECT statement (read-only). Use list_tables to see tables and columns.')
        lim = max(1, min(int(a.get('limit') or 200), 1000))
        c = ro_db(s)
        start = time.time()
        c.set_progress_handler(lambda: 1 if time.time() - start > 10 else 0, 20000)
        try:
            cur = c.execute(q)
            cols = [d[0] for d in cur.description or []]
            rows = cur.fetchmany(lim + 1)
        except sqlite3.DatabaseError as e:
            msg = str(e)
            if 'not authorized' in msg or 'prohibited' in msg:
                msg = 'not allowed – this touches a protected table (passwords, keys, vault, chat) or a write. Only SELECT on office data.'
            elif 'interrupted' in msg:
                msg = 'the query ran longer than 10 seconds – narrow it down.'
            note(key, 'query_mcb', 'Refused/failed: ' + q[:300])
            raise ValueError('Query failed: ' + msg)
        finally:
            c.close()

        def cell(v):
            if v is None:
                return ''
            if isinstance(v, bytes):
                return '(binary)'
            v = str(v).replace('\n', ' ').replace('|', '/')
            return v if len(v) <= 300 else v[:300] + '…'
        out = ['%d row(s)%s' % (min(len(rows), lim), ' (more rows exist – first %d shown; add filters or LIMIT)' % lim if len(rows) > lim else ''),
               ' | '.join(cols)]
        out += [' | '.join(cell(v) for v in r) for r in rows[:lim]]
        note(key, 'query_mcb', q[:450])
        return '\n'.join(out)

    # ------------------------------------------------------------------ office work (needs Partner switch + user's OK)
    def gst_mode(c, cl, a):
        g = str(a.get('gst') or '').strip().upper().replace(' ', '_').replace('+', '_')
        if g in ('NONE', 'NO', 'NO_GST', 'NOGST', 'FALSE', 'WITHOUT_GST', 'NON_GST'):
            return 'NONE'
        if g in ('IGST',):
            return 'IGST'
        if g in ('CGST_SGST', 'CGST__SGST', 'CGST&SGST', 'CGST', 'SGST'):
            return 'CGST_SGST'
        if g in ('GST', 'YES', 'TRUE', 'WITH_GST'):
            firm = c.execute('SELECT state_code FROM firm_settings WHERE id=1').fetchone()
            home = ((firm['state_code'] if firm else '') or '21').strip()[:2]
            gstin = (cl['gstin'] or '').strip()
            return 'IGST' if gstin[:2].isdigit() and gstin[:2] != home else 'CGST_SGST'
        raise ValueError('Say whether the bill is with GST or without GST (gst = "GST", "No GST", "CGST_SGST" or "IGST"). '
                         'GST and non-GST bills have separate number series.')

    def t_create_bill(key, s, a):
        need(s, 'changes')
        from werkzeug.datastructures import MultiDict
        items = a.get('items') or []
        if isinstance(items, dict):
            items = [items]
        if not items and a.get('description'):
            items = [dict(description=a.get('description'), rate=a.get('amount'), sac=a.get('sac'))]
        if not items:
            raise ValueError('Give at least one line: items=[{description, amount or quantity+rate, sac}].')
        with db() as c:
            cl = one_client(c, s, a.get('client'))
            tax = gst_mode(c, cl, a)
        if (cl['status'] or 'Active') != 'Active':
            raise ValueError('%s is marked %s in MCB. Make the client Active first.' % (cname(cl), cl['status']))
        bd = day(a.get('bill_date'), 'bill_date')
        f = MultiDict()
        for it in items:
            if not isinstance(it, dict) or not str(it.get('description') or '').strip():
                raise ValueError('Every line needs a description.')
            qty = money(it.get('quantity') or 1)
            rate = money(it.get('rate') if it.get('rate') not in (None, '') else it.get('amount'))
            if it.get('rate') in (None, '') and it.get('amount') not in (None, '') and qty != 1:
                rate = money(money(it['amount']) / qty)
            if rate <= 0 or qty <= 0:
                raise ValueError('Line "%s": amount must be more than zero.' % it.get('description'))
            f.add('description', str(it['description']).strip()[:500])
            f.add('hsn_code', str(it.get('sac') or it.get('hsn') or it.get('hsn_code') or '998221').strip()[:20])
            f.add('unit', str(it.get('unit') or '').strip()[:20])
            f.add('quantity', str(qty))
            f.add('rate', str(rate))
        rate = money(a.get('gst_rate') if a.get('gst_rate') not in (None, '') else 18)
        f.update(dict(client_id=str(cl['id']), tax_mode=tax, gst_rate=str(rate), bill_date=bd.isoformat(),
                      buyer_name=cname(cl), buyer_address=cl['address'] or '', buyer_gstin=(cl['gstin'] or '').upper(),
                      remarks=str(a.get('remarks') or '').strip()[:500], payment_ref='', invoice_no=''))
        with as_partner(key):
            its, calc = ns['invoice_calculation'](f)
        lines = ['Tax invoice for %s (ID %d)%s' % (cname(cl), cl['id'], (' · GSTIN ' + cl['gstin']) if cl['gstin'] else ''),
                 'Bill date: %s · Series: %s (number given by MCB when saved)' % (bd.strftime('%d-%m-%Y'), 'GST' if tax != 'NONE' else 'Non-GST')]
        for x in its:
            lines.append('  %d. %s · SAC %s · %s x %s = %s' % (x['line_no'], x['description'], x['hsn_code'] or '-', x['quantity'], rs(x['rate']), rs(x['amount'])))
        lines.append('Taxable value %s' % rs(calc['gross_value']))
        if tax == 'CGST_SGST':
            lines.append('CGST %s%% %s + SGST %s%% %s' % (calc['gst_rate'] / 2, rs(calc['cgst_amount']), calc['gst_rate'] / 2, rs(calc['sgst_amount'])))
        elif tax == 'IGST':
            lines.append('IGST %s%% %s' % (calc['gst_rate'], rs(calc['igst_amount'])))
        lines.append('Invoice total %s (%s)' % (rs(calc['total_invoice_value']), calc['amount_words']))
        if a.get('send_email'):
            lines.append('After saving, the invoice PDF will be emailed to %s' % (cl['email'] or 'NO EMAIL ON FILE – cannot send'))
        if not confirmed(a):
            note(key, 'create_bill (preview)', '%s · %s' % (cname(cl), rs(calc['total_invoice_value'])), cl['id'])
            return preview('create_bill', lines)
        prev = done_before('create_bill', a)
        if prev:
            return 'This bill was already created a moment ago – not created again.\n' + prev
        if a.get('send_email'):
            need(s, 'email')
        with as_partner(key):
            bid = ns['save_invoice'](f)
            ns['log']('Create tax invoice', 'Billing ID %d (by Claude connector)' % bid)
        with db() as c:
            b = c.execute('SELECT invoice_no,amount FROM billing WHERE id=?', (bid,)).fetchone()
        res = ['SAVED: bill %s for %s, total %s.' % (b['invoice_no'], cname(cl), rs(b['amount'])),
               'Open in MCB: %s/billing/invoice/%d · PDF: %s/billing/invoice/%d/pdf' % (base_url(), bid, base_url(), bid)]
        if a.get('send_email'):
            res.append(send_invoice(key, bid))
        msg = '\n'.join(res)
        remember('create_bill', a, msg)
        note(key, 'create_bill', '%s · %s · %s' % (b['invoice_no'], cname(cl), rs(b['amount'])), cl['id'], b['invoice_no'])
        return msg

    def send_invoice(key, bid):
        with as_partner(key):
            res = ns['transmit_invoice'](bid, channels=('email',))
            ns['log']('Invoice emailed', 'Billing ID %d (by Claude connector)' % bid)
        if not res:
            return 'Invoice NOT emailed: the client has no email address in MCB.'
        return '\n'.join(('Emailed: ' if ok else 'Email FAILED: ') + '%s – %s' % (ch, info) for ch, ok, info in res)

    def t_send_invoice(key, s, a):
        need(s, 'email')
        with db() as c:
            b = find_bill(c, s, a.get('bill'))
            cl = c.execute('SELECT * FROM clients WHERE id=?', (b['client_id'],)).fetchone()
        lines = ['Email invoice %s (%s) to %s at %s with the PDF attached and a view link.' % (
            b['invoice_no'], rs(b['amount']), cname(cl), cl['email'] or 'NO EMAIL ON FILE')]
        if not cl['email']:
            raise ValueError(lines[0] + '\nAdd the email in the client master first.')
        if not confirmed(a):
            return preview('send_invoice_email', lines)
        prev = done_before('send_invoice_email', a)
        if prev:
            return 'Already sent a moment ago – not sent again.\n' + prev
        msg = send_invoice(key, b['id'])
        remember('send_invoice_email', a, msg)
        note(key, 'send_invoice_email', '%s → %s' % (b['invoice_no'], cl['email']), cl['id'], b['invoice_no'])
        return msg

    def t_receipt(key, s, a):
        need(s, 'changes')
        amount = money(a.get('amount'))
        if amount <= 0:
            raise ValueError('Amount received must be more than zero.')
        dt = day(a.get('receipt_date'), 'receipt_date', True, allow_future=False)
        mode = str(a.get('mode') or '').strip()
        mm = {m.lower(): m for m in MODES}
        mm.update({'neft': 'Bank Transfer', 'rtgs': 'Bank Transfer', 'imps': 'Bank Transfer', 'bank': 'Bank Transfer', 'online': 'Bank Transfer', 'gpay': 'UPI', 'phonepe': 'UPI', 'paytm': 'UPI'})
        if mode.lower() not in mm:
            raise ValueError('Say how it was received: mode = Cash, UPI, Bank Transfer, Cheque or Other.')
        mode = mm[mode.lower()]
        ref = str(a.get('reference') or '').strip()[:250]
        with db() as c:
            if str(a.get('bill') or '').strip():
                b = find_bill(c, s, a.get('bill'))
                cl = c.execute('SELECT * FROM clients WHERE id=?', (b['client_id'],)).fetchone()
                open_bills = [r for r in bill_rows(c, s, cl['id'], bill_ids=[b['id']])]
            else:
                cl = one_client(c, s, a.get('client'))
                open_bills = bill_rows(c, s, cl['id'], True)            # oldest first
        due = sum((r['bal'] for r in open_bills), Decimal(0))
        if not open_bills or due <= 0:
            raise ValueError('No balance is due from %s%s.' % (cname(cl), (' on bill ' + open_bills[0]['invoice_no']) if open_bills else ''))
        if amount > due:
            raise ValueError('%s is more than the balance due (%s). Record only up to the balance; advances are not taken here.' % (rs(amount), rs(due)))
        plan, left = [], amount
        for r in open_bills:
            if left <= 0:
                break
            take = min(left, r['bal'])
            if take > 0:
                plan.append((r, take))
                left -= take
        lines = ['Fee receipt from %s · %s · %s%s · date %s' % (cname(cl), rs(amount), mode, (' · ref ' + ref) if ref else '', dt.strftime('%d-%m-%Y'))]
        for r, take in plan:
            lines.append('  against %s (%s): %s → balance after %s' % (r['invoice_no'] or r['id'], r['bill_date'], rs(take), rs(r['bal'] - take)))
        lines.append('Total still due from client after this: %s' % rs(due - amount))
        if not confirmed(a):
            note(key, 'record_receipt (preview)', '%s · %s' % (cname(cl), rs(amount)), cl['id'])
            return preview('record_receipt', lines)
        prev = done_before('record_receipt', a)
        if prev:
            return 'This receipt was already recorded a moment ago – not recorded again.\n' + prev
        done = []
        fp = fingerprint('record_receipt', a)[:24]
        c = sqlite3.connect(DBP, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            c.execute('BEGIN IMMEDIATE')
            firm = c.execute('SELECT * FROM firm_settings WHERE id=1').fetchone()
            for n, (r, take) in enumerate(plan):
                b = c.execute('SELECT * FROM billing WHERE id=?', (r['id'],)).fetchone()
                total, rec = money(b['amount']), money(b['received'])
                if take > total - rec:
                    raise ValueError('Bill %s changed meanwhile (balance now %s). Nothing was saved – ask again.' % (b['invoice_no'], rs(total - rec)))
                snap = {'invoice': b['invoice_no'], 'client': cname(cl), 'firm': dict(firm) if firm else {}, 'total': str(total),
                        'received_after': str(rec + take), 'outstanding_after': str(total - rec - take)}
                rid = c.execute('INSERT INTO mcb_fee_receipts(billing_id,amount,receipt_date,mode,reference,snapshot,created_by,nonce) VALUES(?,?,?,?,?,?,?,?)',
                                (b['id'], str(take), dt.isoformat(), mode, ref, json.dumps(snap), key['user_id'], 'claude-%s-%d' % (fp, n))).lastrowid
                fy = dt.year if dt.month >= 4 else dt.year - 1
                num = 'RCPT/%s-%s/%06d' % (fy, str(fy + 1)[-2:], rid)
                c.execute('UPDATE mcb_fee_receipts SET number=? WHERE id=?', (num, rid))
                net = total - rec - take
                c.execute('UPDATE billing SET received=? WHERE id=?', (float(rec + take), b['id']))
                c.execute('UPDATE invoice_details SET advance_received=?,net_payable=?,amount_words=? WHERE billing_id=?',
                          (float(rec + take), float(net), ns['number_to_words_indian'](float(net)), b['id']))
                c.execute('INSERT INTO audit_log(user_id,action,detail) VALUES(?,?,?)',
                          (key['user_id'], 'Fee receipt', '%s %s against %s (by Claude connector)' % (num, take, b['invoice_no'])))
                done.append((num, rid, b['invoice_no'], take, net))
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()
        msg = '\n'.join(['SAVED: %s · %s against %s · balance on that bill now %s · receipt %s/fee-receipts/%d' % (
            num, rs(take), inv, rs(net), base_url(), rid) for num, rid, inv, take, net in done] +
            ['Total still due from %s: %s' % (cname(cl), rs(due - amount))])
        remember('record_receipt', a, msg)
        note(key, 'record_receipt', '%s · %s · %s' % (cname(cl), rs(amount), ', '.join(d[0] for d in done)), cl['id'])
        return msg

    def t_reminder(key, s, a):
        need(s, 'email')
        with db() as c:
            cl = one_client(c, s, a.get('client'))
            ids = None
            if a.get('bills'):
                ids = [find_bill(c, s, x)['id'] for x in (a['bills'] if isinstance(a['bills'], list) else [a['bills']])]
            rows = bill_rows(c, s, cl['id'], True, bill_ids=ids)
            firm = c.execute('SELECT * FROM firm_settings WHERE id=1').fetchone()
            try:
                bank = c.execute('SELECT * FROM invoice_bank_accounts WHERE active=1 ORDER BY is_default DESC,id LIMIT 1').fetchone()
            except sqlite3.Error:
                bank = None
        if not rows:
            raise ValueError('Nothing is outstanding from %s – no reminder needed.' % cname(cl))
        to = str(a.get('to_email') or cl['email'] or '').strip()
        if not to or '@' not in to or any(ch in to for ch in ' ,;\r\n'):
            raise ValueError('%s has no valid email in MCB. Give to_email, or add it in the client master.' % cname(cl))
        total = sum((r['bal'] for r in rows), Decimal(0))
        fname = ((firm['firm_name'] if firm else '') or 'M C B & Co.').strip()
        subject = str(a.get('subject') or '').strip() or 'Payment reminder – professional fees outstanding %s' % rs(total)
        body = ['Dear %s,' % cname(cl), '',
                str(a.get('message') or '').strip() or ('This is a gentle reminder that the following professional fee bill(s) '
                                                         'are pending for payment:'), '']
        for r in rows:
            body.append('  %s dated %s – bill amount %s, received %s, balance %s' % (
                r['invoice_no'] or r['id'], day(r['bill_date']).strftime('%d-%m-%Y') if r['bill_date'] else '-', rs(r['amt']), rs(r['rec']), rs(r['bal'])))
        body += ['', 'Total amount due: %s' % rs(total), '']
        b = bank or firm
        if b and b['account_no']:
            body += ['You may pay by bank transfer to:',
                     '  %s, A/c No. %s, IFSC %s%s' % (b['bank_name'] or '', b['account_no'], b['ifsc_code'] or '',
                                                     (', UPI ' + b['upi_id']) if bank and bank['upi_id'] else ''), '']
        body += ['If you have already paid, kindly share the payment details so that we can update our records. Please ignore this mail in that case.', '',
                 'Regards,', fname] + ([firm['mobile']] if firm and firm['mobile'] else [])
        body = '\n'.join(body)
        attach = len(rows) == 1 and a.get('attach_invoice', True) not in (False, 'false')
        lines = ['To: %s' % to, 'Subject: %s' % subject, ('Attachment: invoice %s PDF' % rows[0]['invoice_no']) if attach else 'Attachment: none', '', body]
        if not confirmed(a):
            note(key, 'payment_reminder (preview)', '%s · %s' % (cname(cl), rs(total)), cl['id'])
            return preview('send_payment_reminder', lines)
        prev = done_before('send_payment_reminder', a)
        if prev:
            return 'This reminder was already sent a moment ago – not sent again.\n' + prev
        with as_partner(key):
            pdf = name = None
            if attach:
                try:
                    pdf, _ = ns['invoice_pdf_bytes'](rows[0]['id'])
                    name = re.sub(r'[^A-Za-z0-9._-]+', '_', rows[0]['invoice_no'] or 'Invoice').strip('_') + '.pdf'
                except Exception:
                    pdf = name = None
            ok, info = ns['send_email_message'](to, subject, body, pdf, name, 'Payment Reminder', rows[-1]['id'])
            ns['log']('Payment reminder email', '%s → %s · %s · %s (by Claude connector)' % (cname(cl), to, rs(total), 'sent' if ok else 'failed'))
        msg = ('SENT: payment reminder to %s (%s) for %s. %s' if ok else 'NOT SENT – reminder to %s (%s) for %s failed: %s') % (cname(cl), to, rs(total), info)
        if ok:
            remember('send_payment_reminder', a, msg)
        note(key, 'send_payment_reminder', '%s → %s · %s · %s' % (cname(cl), to, rs(total), 'sent' if ok else 'failed'), cl['id'])
        return msg

    def t_create_task(key, s, a):
        need(s, 'changes')
        title = str(a.get('title') or '').strip()
        if not title:
            raise ValueError('Give the task title.')
        with db() as c:
            cl = one_client(c, s, a.get('client')) if str(a.get('client') or '').strip() else None
            to = find_user(c, a.get('assigned_to'), key['user_id'])
            me = c.execute('SELECT full_name FROM users WHERE id=?', (key['user_id'],)).fetchone()
        due = day(a.get('due_date'), 'due_date', False)
        pr = str(a.get('priority') or 'Medium').strip().capitalize()
        if pr not in ('High', 'Medium', 'Low'):
            raise ValueError('Priority must be High, Medium or Low.')
        st = str(a.get('status') or 'Pending').strip()
        st = next((x for x in STATUSES if x.lower() == st.lower()), None)
        if not st:
            raise ValueError('Status must be one of: ' + ', '.join(STATUSES))
        cat = str(a.get('category') or '').strip()[:60]
        rem = str(a.get('remarks') or '').strip()[:2000]
        lines = ['New task: %s' % title, 'Client: %s' % (cname(cl) if cl else 'Office / General'),
                 'Category: %s · Priority: %s · Status: %s' % (cat or '-', pr, st),
                 'Assigned to: %s · Assigned by: %s · Due: %s' % (to['full_name'], me['full_name'] if me else '-', due.strftime('%d-%m-%Y') if due else '-')]
        if rem:
            lines.append('Remarks: ' + rem)
        lines.append('MCB will notify the assignee as usual (email / WhatsApp as set up).')
        if not confirmed(a):
            return preview('create_task', lines)
        prev = done_before('create_task', a)
        if prev:
            return 'This task was already created a moment ago – not created again.\n' + prev
        with as_partner(key):
            tid = ns['execute']("""INSERT INTO tasks(title,client_id,category,assigned_from,assigned_to,due_date,completion_date,priority,status,remarks,created_by)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (title, cl['id'] if cl else None, cat, key['user_id'], to['id'], due.isoformat() if due else None,
                                                      _date.today().isoformat() if st == 'Completed' else None, pr, st, rem, key['user_id']))
            ns['log']('Add task', title + ' (by Claude connector)')
            try:
                ns['notify_task_assignment'](tid)
                if st == 'Completed':
                    ns['notify_task_completed'](tid)
            except Exception as e:
                ns['log']('Notification warning', 'Task %d: %s' % (tid, e))
        msg = 'SAVED: task T#%d "%s" assigned to %s%s. Open: %s/tasks/%d/edit' % (
            tid, title, to['full_name'], (' due ' + due.strftime('%d-%m-%Y')) if due else '', base_url(), tid)
        remember('create_task', a, msg)
        note(key, 'create_task', 'T#%d %s → %s' % (tid, title, to['full_name']), cl['id'] if cl else None)
        return msg

    def t_update_task(key, s, a):
        need(s, 'changes')
        tid = str(a.get('task') or '').strip().upper().lstrip('T#').lstrip('#')
        if not tid.isdigit():
            raise ValueError('Give the task number, e.g. T#25 (from list_tasks).')
        with db() as c:
            t = c.execute('SELECT t.*,u.full_name assignee FROM tasks t LEFT JOIN users u ON u.id=t.assigned_to WHERE t.id=?', (int(tid),)).fetchone()
            if not t or t['client_id'] in s['blocked_clients']:
                raise ValueError('Task T#%s not found.' % tid)
            new_to = find_user(c, a.get('assigned_to')) if str(a.get('assigned_to') or '').strip() else None
        ch, sets, args = [], [], []
        if str(a.get('status') or '').strip():
            st = next((x for x in STATUSES if x.lower() == str(a['status']).strip().lower()), None)
            if not st:
                raise ValueError('Status must be one of: ' + ', '.join(STATUSES))
            if st != t['status']:
                comp = day(a.get('completion_date'), 'completion_date', True) if st == 'Completed' else None
                sets += ['status=?', 'completion_date=?']
                args += [st, comp.isoformat() if comp else None]
                ch.append('Status: %s → %s%s' % (t['status'], st, (' (completed %s)' % comp.strftime('%d-%m-%Y')) if comp else ''))
        if new_to and new_to['id'] != t['assigned_to']:
            sets.append('assigned_to=?')
            args.append(new_to['id'])
            ch.append('Assigned to: %s → %s' % (t['assignee'] or '-', new_to['full_name']))
        if str(a.get('due_date') or '').strip():
            d = day(a.get('due_date'), 'due_date')
            sets.append('due_date=?')
            args.append(d.isoformat())
            ch.append('Due date: %s → %s' % (t['due_date'] or '-', d.strftime('%d-%m-%Y')))
        if str(a.get('priority') or '').strip():
            pr = str(a['priority']).strip().capitalize()
            if pr not in ('High', 'Medium', 'Low'):
                raise ValueError('Priority must be High, Medium or Low.')
            sets.append('priority=?')
            args.append(pr)
            ch.append('Priority: %s → %s' % (t['priority'] or '-', pr))
        if str(a.get('add_remark') or '').strip():
            stamp = _date.today().strftime('%d-%m-%Y')
            newr = ((t['remarks'] or '').rstrip() + '\n' if t['remarks'] else '') + '[%s] %s' % (stamp, str(a['add_remark']).strip()[:1000])
            sets.append('remarks=?')
            args.append(newr)
            ch.append('Add remark: ' + str(a['add_remark']).strip()[:1000])
        if not ch:
            raise ValueError('Nothing to change. Give status, assigned_to, due_date, priority or add_remark.')
        lines = ['Task T#%d "%s"' % (t['id'], t['title'])] + ch
        if not confirmed(a):
            return preview('update_task', lines)
        prev = done_before('update_task', a)
        if prev:
            return 'Already updated a moment ago – not changed again.\n' + prev
        with as_partner(key):
            ns['execute']('UPDATE tasks SET %s WHERE id=?' % ','.join(sets), tuple(args) + (t['id'],))
            ns['log']('Task updated', 'T#%d: %s (by Claude connector)' % (t['id'], '; '.join(ch)))
            try:
                if 'status=?' in sets and args[sets.index('status=?')] == 'Completed':
                    ns['notify_task_completed'](t['id'])
                elif new_to and new_to['id'] != t['assigned_to']:
                    ns['notify_task_assignment'](t['id'])
            except Exception as e:
                ns['log']('Notification warning', 'Task %d: %s' % (t['id'], e))
        msg = 'SAVED: task T#%d – %s' % (t['id'], '; '.join(ch))
        remember('update_task', a, msg)
        note(key, 'update_task', msg[:400], t['client_id'])
        return msg

    def t_client_email(key, s, a):
        need(s, 'email')
        subject = str(a.get('subject') or '').strip()[:250]
        message = str(a.get('message') or '').strip()
        if not subject or not message:
            raise ValueError('Give subject and message for the email.')
        if len(message) > 20000:
            raise ValueError('Message is too long.')
        with db() as c:
            cl = one_client(c, s, a.get('client'))
        to = str(a.get('to_email') or cl['email'] or '').strip()
        if not to or '@' not in to or any(ch in to for ch in ' ,;\r\n'):
            raise ValueError('%s has no valid email in MCB. Give to_email, or add the email in the client master.' % cname(cl))
        lines = ['From: MCB email settings (as in Notification Settings)', 'To: %s (%s)' % (to, cname(cl)), 'Subject: %s' % subject, '', message]
        if not confirmed(a):
            note(key, 'send_client_email (preview)', '%s · %s' % (cname(cl), subject), cl['id'])
            return preview('send_client_email', lines)
        prev = done_before('send_client_email', a)
        if prev:
            return 'This email was already sent a moment ago – not sent again.\n' + prev
        with as_partner(key) as u:
            ok, info = ns['send_email_message'](to, subject, message, None, None, 'Client Email', cl['id'])
            try:
                with db() as c:
                    c.execute("""INSERT INTO email_center_messages(sender_user_id,sender_name,recipient_type,recipient_ref_id,to_email,cc_emails,
                                 bcc_emails,subject,body,status,error_text,reference_type,reference_id,sent_at)
                                 VALUES(?,?,?,?,?,'','',?,?,?,?,?,?,CASE WHEN ? THEN CURRENT_TIMESTAMP END)""",
                              (u['id'], u['full_name'], 'Client', cl['id'], to, subject, message, 'Sent' if ok else 'Failed',
                               None if ok else str(info)[:1000], 'Claude connector', None, 1 if ok else 0))
            except sqlite3.Error:
                pass
            ns['log']('Client email', '%s → %s · %s · %s (by Claude connector)' % (cname(cl), to, subject, 'sent' if ok else 'failed'))
        msg = ('SENT: email "%s" to %s (%s). %s' if ok else 'NOT SENT – email "%s" to %s (%s) failed: %s') % (subject, cname(cl), to, info)
        if ok:
            remember('send_client_email', a, msg)
        note(key, 'send_client_email', '%s → %s · %s · %s' % (cname(cl), to, subject, 'sent' if ok else 'failed'), cl['id'])
        return msg

    RO = {'readOnlyHint': True, 'openWorldHint': False}
    RW = {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': False}
    MAIL = {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': False, 'openWorldHint': True}
    CONFIRM = {'type': 'boolean', 'description': 'Leave out first: you get a preview. Set true only after the user has seen the preview and said yes.'}
    TOOLS += [
        dict(name='client_profile', title='Client profile and contact details',
             description='Full client master from MCB for one client: name, business name, entity, PAN, GSTIN, TAN, date of birth, mobile, email, address, services, notes, status, cost centre, extra profile, plus totals of billing / outstanding, open tasks, compliance and documents.',
             inputSchema={'type': 'object', 'properties': {'client': {'type': 'string', 'description': 'Client name, PAN, GSTIN or client ID'}}, 'required': ['client']}, annotations=RO),
        dict(name='list_bills', title='Bills, receipts and balance',
             description='Fee bills (tax invoices) from MCB with amount, received, balance and the fee receipts against each. Optional: client, outstanding_only, from_date, to_date (YYYY-MM-DD).',
             inputSchema={'type': 'object', 'properties': {'client': {'type': 'string'}, 'outstanding_only': {'type': 'boolean'},
                          'from_date': {'type': 'string'}, 'to_date': {'type': 'string'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500}}}, annotations=RO),
        dict(name='outstanding', title='Outstanding fees by client',
             description='Client-wise outstanding professional fees with ageing (0-30, 31-60, 61-90, over 90 days), number of bills, oldest bill, client email and mobile. Use for collection follow-up.',
             inputSchema={'type': 'object', 'properties': {'min_balance': {'type': 'number'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500}}}, annotations=RO),
        dict(name='list_tasks', title='Tasks / jobs',
             description='Tasks (jobs) in MCB. status: open (default), completed, all, Pending, In Progress, Pending clarification from client. Optional client, assigned_to (staff name), overdue_only, search.',
             inputSchema={'type': 'object', 'properties': {'client': {'type': 'string'}, 'status': {'type': 'string'}, 'assigned_to': {'type': 'string'},
                          'overdue_only': {'type': 'boolean'}, 'search': {'type': 'string'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500}}}, annotations=RO),
        dict(name='list_compliance', title='Compliance calendar',
             description='Compliance items (returns, filings) in MCB with period, due date and status. status: open (default), all or an exact status. Optional client, due_within_days, search.',
             inputSchema={'type': 'object', 'properties': {'client': {'type': 'string'}, 'status': {'type': 'string'}, 'due_within_days': {'type': 'integer'},
                          'search': {'type': 'string'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500}}}, annotations=RO),
        dict(name='list_users', title='Staff list', description='MCB users (Partners, Managers, Staff) with role, email, mobile and open task count – for assigning tasks.',
             inputSchema={'type': 'object', 'properties': {}}, annotations=RO),
        dict(name='list_tables', title='MCB data tables', description='Tables and columns of the MCB office database that query_mcb can read (passwords, keys, vault and chats excluded).',
             inputSchema={'type': 'object', 'properties': {}}, annotations=RO),
        dict(name='query_mcb', title='Report from MCB data (read-only SQL)',
             description='Run ONE read-only SQLite SELECT on the MCB office database for any report the other tools do not give (e.g. billing by month, services billed, ITR/GSTR records, notification log). Call list_tables first. Protected tables are refused.',
             inputSchema={'type': 'object', 'properties': {'sql': {'type': 'string'}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 1000}}, 'required': ['sql']}, annotations=RO),
        dict(name='create_bill', title='Create a fee bill (tax invoice)',
             description='Create a tax invoice in MCB exactly as the Billing screen does (same GST / non-GST number series, client GSTIN and address). First call returns a PREVIEW; call again with confirm=true only after the user agrees. gst: "GST" (CGST+SGST or IGST chosen from client GSTIN), "No GST", "CGST_SGST" or "IGST". Optional send_email to email the PDF to the client.',
             inputSchema={'type': 'object', 'properties': {
                 'client': {'type': 'string'}, 'gst': {'type': 'string'}, 'gst_rate': {'type': 'number', 'description': 'Default 18'},
                 'items': {'type': 'array', 'items': {'type': 'object', 'properties': {'description': {'type': 'string'}, 'amount': {'type': 'number'},
                           'quantity': {'type': 'number'}, 'rate': {'type': 'number'}, 'sac': {'type': 'string', 'description': 'SAC code, default 998221'}}, 'required': ['description']}},
                 'bill_date': {'type': 'string'}, 'remarks': {'type': 'string'}, 'send_email': {'type': 'boolean'}, 'confirm': CONFIRM},
                 'required': ['client', 'gst', 'items']}, annotations=RW),
        dict(name='record_receipt', title='Record a fee collection',
             description='Record money received from a client as a fee receipt (same as the Receipts screen; updates bill balance). Give bill (bill number) or just client – then it is adjusted against the oldest outstanding bills first. mode: Cash, UPI, Bank Transfer, Cheque, Other. First call is a PREVIEW; then confirm=true after the user agrees.',
             inputSchema={'type': 'object', 'properties': {'client': {'type': 'string'}, 'bill': {'type': 'string'}, 'amount': {'type': 'number'},
                          'receipt_date': {'type': 'string'}, 'mode': {'type': 'string'}, 'reference': {'type': 'string', 'description': 'UTR / cheque no.'}, 'confirm': CONFIRM},
                          'required': ['amount', 'mode']}, annotations=RW),
        dict(name='send_payment_reminder', title='Email a payment reminder',
             description='Email a client a reminder of their outstanding bills (list of bills, total due, firm bank details; invoice PDF attached when one bill). Uses MCB email settings and is logged. First call shows the full email as PREVIEW; send with confirm=true after the user agrees. Optional bills, message (own wording), subject, to_email.',
             inputSchema={'type': 'object', 'properties': {'client': {'type': 'string'}, 'bills': {'type': 'array', 'items': {'type': 'string'}},
                          'message': {'type': 'string'}, 'subject': {'type': 'string'}, 'to_email': {'type': 'string'},
                          'attach_invoice': {'type': 'boolean'}, 'confirm': CONFIRM}, 'required': ['client']}, annotations=MAIL),
        dict(name='send_client_email', title='Send an email to a client from MCB',
             description='Send any email to a client from MCB using the firm email settings - e.g. asking for GST / ITR / audit documents, intimations, due-date alerts. The email goes to the client email in MCB (or to_email). Write a complete, polite subject and message signed as the firm (M C B & Co., Chartered Accountants). First call shows a PREVIEW; send with confirm=true only after the user agrees. Logged in Email Center and Audit Log.',
             inputSchema={'type': 'object', 'properties': {'client': {'type': 'string'}, 'subject': {'type': 'string'}, 'message': {'type': 'string'},
                          'to_email': {'type': 'string'}, 'confirm': CONFIRM}, 'required': ['client', 'subject', 'message']}, annotations=MAIL),
        dict(name='send_invoice_email', title='Email an invoice to the client',
             description='Email an existing bill (PDF + view link) to the client email in MCB. PREVIEW first, then confirm=true.',
             inputSchema={'type': 'object', 'properties': {'bill': {'type': 'string'}, 'confirm': CONFIRM}, 'required': ['bill']}, annotations=MAIL),
        dict(name='create_task', title='Create a task / job',
             description='Create a task in MCB and assign it to a staff member (default: the connected Partner). MCB sends its usual assignment notification. PREVIEW first, then confirm=true.',
             inputSchema={'type': 'object', 'properties': {'title': {'type': 'string'}, 'client': {'type': 'string', 'description': 'Leave out for Office / General'},
                          'assigned_to': {'type': 'string', 'description': 'Staff name or user ID'}, 'due_date': {'type': 'string'},
                          'priority': {'type': 'string', 'enum': ['High', 'Medium', 'Low']},
                          'category': {'type': 'string', 'description': 'e.g. Income Tax, GST, TDS, Audit, Accounting, MCA, Office, Other'},
                          'status': {'type': 'string'}, 'remarks': {'type': 'string'}, 'confirm': CONFIRM}, 'required': ['title']}, annotations=RW),
        dict(name='update_task', title='Update a task',
             description='Change a task\'s status, assignee, due date or priority, or add a remark. PREVIEW first, then confirm=true.',
             inputSchema={'type': 'object', 'properties': {'task': {'type': 'string', 'description': 'e.g. T#25'}, 'status': {'type': 'string'},
                          'assigned_to': {'type': 'string'}, 'due_date': {'type': 'string'}, 'priority': {'type': 'string'},
                          'completion_date': {'type': 'string'}, 'add_remark': {'type': 'string'}, 'confirm': CONFIRM}, 'required': ['task']}, annotations=RW),
    ]

    CALLS = {'find_clients': t_find, 'list_documents': t_list, 'get_document': t_get,
             'client_profile': t_profile, 'list_bills': t_bills, 'outstanding': t_outstanding, 'list_tasks': t_tasks,
             'list_compliance': t_compliance, 'list_users': t_users, 'list_tables': t_tables, 'query_mcb': t_query,
             'create_bill': t_create_bill, 'record_receipt': t_receipt, 'send_payment_reminder': t_reminder,
             'send_invoice_email': t_send_invoice, 'send_client_email': t_client_email, 'create_task': t_create_task, 'update_task': t_update_task}

    # ------------------------------------------------------------------ MCP endpoint (Streamable HTTP, JSON replies)
    def auth():
        h = request.headers
        k = h.get('x-api-key') or h.get('x-auth-token') or ''
        if not k and h.get('Authorization', '').lower().startswith('bearer '):
            k = h['Authorization'][7:]
        k = k.strip()
        ip = client_ip()
        with lock:
            f = fails.get(ip, [0, 0])
            if f[0] >= 10 and time.time() - f[1] < 900:
                return None, 'Too many wrong keys from this address. Try again after 15 minutes.'
        if not (k.startswith('mcbk_') or k.startswith('mcbt_')):
            row = None
        else:
            with db() as c:
                row = c.execute("""SELECT k.*,u.role,u.active uactive FROM mcb_claude_keys k JOIN users u ON u.id=k.user_id
                                   WHERE k.key_hash=? AND k.active=1""", (hkey(k),)).fetchone()
        if row and row['expires_at'] and float(row['expires_at']) < time.time():
            row = None
        if not row or not hmac.compare_digest(row['key_hash'], hkey(k)) or not row['uactive'] or row['role'] != 'Partner':
            with lock:
                f = fails.get(ip, [0, 0])
                fails[ip] = [f[0] + 1, time.time()]
            time.sleep(0.5)
            return None, 'Missing or wrong MCB connector key.'
        with lock:
            fails.pop(ip, None)
        with db() as c:
            c.execute("UPDATE mcb_claude_keys SET last_used_at=datetime('now','localtime') WHERE id=?", (row['id'],))
        return row, None

    def rpc_error(i, code, msg, status=200):
        return jsonify(jsonrpc='2.0', id=i, error=dict(code=code, message=msg)), status

    @bp.route('/mcp', methods=['GET', 'POST', 'DELETE', 'OPTIONS'])
    def mcp():
        if request.method == 'OPTIONS':
            return '', 204
        if request.method != 'POST':
            return jsonify(error='Use POST (MCP Streamable HTTP).'), 405
        key, err = auth()
        if not key:
            r = jsonify(jsonrpc='2.0', id=None, error=dict(code=-32001, message=err))
            r.headers['WWW-Authenticate'] = 'Bearer resource_metadata="%s/.well-known/oauth-protected-resource"' % base_url()
            return r, 401
        s = settings()
        msg = request.get_json(silent=True)
        if msg is None:
            return rpc_error(None, -32700, 'Parse error', 400)
        batch = isinstance(msg, list)
        out = []
        for m in (msg if batch else [msg]):
            if not isinstance(m, dict) or m.get('jsonrpc') != '2.0' or 'method' not in m:
                if isinstance(m, dict) and ('result' in m or 'error' in m):
                    continue                                    # a client response: nothing to do
                out.append(dict(jsonrpc='2.0', id=None, error=dict(code=-32600, message='Invalid request')))
                continue
            i, meth, p = m.get('id'), m['method'], m.get('params') or {}
            if i is None:                                        # notification
                continue
            try:
                if meth == 'initialize':
                    want = p.get('protocolVersion')
                    res = dict(protocolVersion=want if want in PROTOCOLS else PROTOCOLS[1],
                               capabilities=dict(tools=dict(listChanged=False)),
                               serverInfo=dict(name='mcb-office', title='MCB Office', version=VERSION),
                               instructions='Office data of M C B & Co. (Chartered Accountants). Documents: find_clients, list_documents, '
                                            'get_document (always give the original-file link). Office data: client_profile (contacts), list_bills, '
                                            'outstanding, list_tasks, list_compliance, list_users; any other report: list_tables then query_mcb. '
                                            'Work: create_bill, record_receipt, send_payment_reminder, send_invoice_email, send_client_email (any email to a client), create_task, update_task - '
                                            'call first WITHOUT confirm to get a preview, show it to the user, and call again with confirm=true '
                                            'only after the user clearly agrees. Never confirm on your own. Amounts are Indian rupees.')
                elif meth == 'ping':
                    res = {}
                elif meth == 'tools/list':
                    res = dict(tools=TOOLS)
                elif meth == 'tools/call':
                    if not s['enabled']:
                        raise ValueError('The MCB Claude connector is switched off by the Partner.')
                    fn = CALLS.get(p.get('name'))
                    if not fn:
                        out.append(dict(jsonrpc='2.0', id=i, error=dict(code=-32602, message='Unknown tool: %s' % p.get('name'))))
                        continue
                    try:
                        r = fn(key, s, p.get('arguments') or {})
                        res = dict(content=r if isinstance(r, list) else [dict(type='text', text=r)], isError=False)
                    except ValueError as e:
                        res = dict(content=[dict(type='text', text=str(e))], isError=True)
                elif meth in ('resources/list', 'prompts/list'):
                    res = {meth.split('/')[0]: []}
                else:
                    out.append(dict(jsonrpc='2.0', id=i, error=dict(code=-32601, message='Method not found: %s' % meth)))
                    continue
                out.append(dict(jsonrpc='2.0', id=i, result=res))
            except ValueError as e:
                out.append(dict(jsonrpc='2.0', id=i, result=dict(content=[dict(type='text', text=str(e))], isError=True)))
            except Exception as e:                               # never leak internals
                app.logger.exception('Claude connector error')
                out.append(dict(jsonrpc='2.0', id=i, error=dict(code=-32603, message='Server error: %s' % type(e).__name__)))
        if not out:
            return '', 202
        return jsonify(out if batch else out[0])

    # ------------------------------------------------------------------ "Sign in with MCB" (OAuth 2.1, PKCE S256)
    def allowed_redirect(uri):
        try:
            from urllib.parse import urlparse
            u = urlparse(uri)
        except Exception:
            return False
        if u.scheme == 'https' and (u.hostname in ('claude.ai', 'claude.com') or (u.hostname or '').endswith('.claude.ai') or (u.hostname or '').endswith('.claude.com')):
            return True
        return u.scheme == 'http' and u.hostname in ('localhost', '127.0.0.1')      # Claude Desktop / Claude Code loopback

    def cors(r):
        r.headers['Access-Control-Allow-Origin'] = '*'
        r.headers['Access-Control-Allow-Headers'] = 'Authorization, Content-Type, mcp-protocol-version'
        r.headers['Cache-Control'] = 'no-store'
        return r

    @bp.route('/.well-known/oauth-protected-resource', methods=['GET', 'OPTIONS'])
    @bp.route('/.well-known/oauth-protected-resource/mcp', methods=['GET', 'OPTIONS'])
    def oauth_resource():
        b = base_url()
        return cors(jsonify(resource=b + '/mcp', authorization_servers=[b], bearer_methods_supported=['header'],
                            resource_name='MCB Office documents', scopes_supported=['documents.read']))

    @bp.route('/.well-known/oauth-authorization-server', methods=['GET', 'OPTIONS'])
    @bp.route('/.well-known/oauth-authorization-server/mcp', methods=['GET', 'OPTIONS'])
    @bp.route('/.well-known/openid-configuration', methods=['GET', 'OPTIONS'])
    def oauth_meta():
        b = base_url()
        return cors(jsonify(issuer=b, authorization_endpoint=b + '/oauth/authorize', token_endpoint=b + '/oauth/token',
                            registration_endpoint=b + '/oauth/register', revocation_endpoint=b + '/oauth/revoke',
                            response_types_supported=['code'], grant_types_supported=['authorization_code', 'refresh_token'],
                            code_challenge_methods_supported=['S256'], scopes_supported=['documents.read'],
                            token_endpoint_auth_methods_supported=['none', 'client_secret_post', 'client_secret_basic'],
                            client_id_metadata_document_supported=True))

    @bp.route('/oauth/register', methods=['POST', 'OPTIONS'])
    def oauth_register():
        if request.method == 'OPTIONS':
            return cors(app.response_class('', 204))
        d = request.get_json(silent=True) or {}
        uris = [u for u in (d.get('redirect_uris') or []) if isinstance(u, str)]
        if not uris or not all(allowed_redirect(u) for u in uris):
            return cors(jsonify(error='invalid_redirect_uri', error_description='Only Claude (claude.ai / claude.com) may register.')), 400
        cid = 'mcbc_' + secrets.token_urlsafe(18)
        with db() as c:
            c.execute('INSERT INTO mcb_claude_oauth_clients(client_id,name,redirect_uris) VALUES(?,?,?)',
                      (cid, str(d.get('client_name') or 'Claude')[:80], json.dumps(uris)))
        return cors(jsonify(client_id=cid, client_name=d.get('client_name') or 'Claude', redirect_uris=uris,
                            grant_types=['authorization_code', 'refresh_token'], response_types=['code'],
                            token_endpoint_auth_method='none', client_id_issued_at=int(time.time()))), 201

    def client_ok(cid, redirect_uri):
        if not cid or not allowed_redirect(redirect_uri):
            return False
        if cid.startswith('https://'):                     # Claude's published client identity (metadata URL)
            from urllib.parse import urlparse
            h = urlparse(cid).hostname or ''
            return h in ('claude.ai', 'claude.com') or h.endswith('.claude.ai') or h.endswith('.claude.com')
        with db() as c:
            r = c.execute('SELECT redirect_uris FROM mcb_claude_oauth_clients WHERE client_id=?', (cid,)).fetchone()
        return bool(r and redirect_uri in json.loads(r['redirect_uris']))

    AUTH_PAGE = r"""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign in · MCB Office</title>
<style>body{font-family:system-ui,Segoe UI,Arial;background:#f1f5f9;margin:0;display:flex;min-height:100vh;align-items:center;justify-content:center}
.b{background:#fff;border-radius:16px;box-shadow:0 10px 30px #0001;padding:28px;width:min(420px,92vw)}h2{margin:0 0 6px}p{color:#475569;font-size:14px;line-height:1.5}
input{width:100%;box-sizing:border-box;padding:10px;margin:6px 0 12px;border:1px solid #cbd5e1;border-radius:8px;font-size:15px}
button{width:100%;padding:11px;border:0;border-radius:8px;background:#0f766e;color:#fff;font-size:15px;font-weight:600;cursor:pointer}
.c{background:#fff;color:#475569;border:1px solid #cbd5e1;margin-top:8px}.e{background:#fef2f2;color:#991b1b;padding:8px 10px;border-radius:8px;font-size:14px}
ul{color:#334155;font-size:14px;padding-left:18px}</style></head><body><div class="b">
<h2>Connect Claude to MCB Office</h2><p>Claude is asking to work with M C B &amp; Co. office data on your behalf.</p>
<ul><li>Read clients, documents, tasks, compliance and billing</li><li>Bills, receipts, tasks and emails only if switched on by a Partner on the Claude Connector page – always with a preview and your OK</li><li>Nothing can be deleted</li><li>Blocked categories / clients stay hidden</li><li>Every access is logged; switch it off any time on the Claude Connector page</li></ul>
{% if error %}<div class="e">{{error}}</div>{% endif %}
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}">
{% if user %}<p>Signed in as <b>{{user}}</b> (Partner).</p>{% else %}
<label>MCB username<input name="username" autocomplete="username" required></label>
<label>Password<input name="password" type="password" autocomplete="current-password" required></label>{% endif %}
<button name="decision" value="allow">Allow Claude</button><button class="c" name="decision" value="deny" formnovalidate>Cancel</button></form>
<p style="font-size:12px">Only Partners can connect Claude.</p></div></body></html>"""

    @bp.route('/oauth/authorize', methods=['GET', 'POST'])
    def oauth_authorize():
        from urllib.parse import urlencode
        from werkzeug.security import check_password_hash
        a = request.values
        cid, ruri, state = a.get('client_id', ''), a.get('redirect_uri', ''), a.get('state', '')
        if not client_ok(cid, ruri):
            return 'This sign-in request is not from Claude (unknown client or return address).', 400

        def back(**q):
            if state:
                q['state'] = state
            return redirect(ruri + ('&' if '?' in ruri else '?') + urlencode(q))
        if a.get('response_type') != 'code':
            return back(error='unsupported_response_type')
        if a.get('code_challenge_method', 'S256') != 'S256' or not a.get('code_challenge'):
            return back(error='invalid_request', error_description='PKCE S256 required')
        if not settings()['enabled']:
            return back(error='access_denied', error_description='MCB Claude connector is switched off')
        uid = session.get('uid')
        with db() as c:
            u = c.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone() if uid else None
        if u and not (u['active'] and u['role'] == 'Partner'):
            u = None
        error = None
        if request.method == 'POST':
            tok = session.get('mcb_cc_oauth_csrf')
            if not tok or not secrets.compare_digest(tok, a.get('csrf', '')):
                abort(400)
            if a.get('decision') != 'allow':
                return back(error='access_denied')
            if not u:
                ip = client_ip()
                with lock:
                    f = fails.get('login:' + ip, [0, 0])
                if f[0] >= 6 and time.time() - f[1] < 900:
                    error = 'Too many wrong passwords. Try again after 15 minutes.'
                else:
                    with db() as c:
                        cand = c.execute('SELECT * FROM users WHERE username=?', ((a.get('username') or '').strip(),)).fetchone()
                    if cand and cand['active'] and check_password_hash(cand['password_hash'], a.get('password') or ''):
                        if cand['role'] != 'Partner':
                            error = 'Only a Partner can connect Claude to MCB.'
                        else:
                            u = cand
                            with lock:
                                fails.pop('login:' + ip, None)
                    else:
                        with lock:
                            fails['login:' + ip] = [f[0] + 1, time.time()]
                        time.sleep(0.7)
                        error = 'Wrong username or password.'
            if u and not error:
                code = secrets.token_urlsafe(32)
                with db() as c:
                    c.execute('INSERT INTO mcb_claude_oauth_codes(code_hash,client_id,redirect_uri,challenge,user_id,expires) VALUES(?,?,?,?,?,?)',
                              (hkey(code), cid, ruri, a.get('code_challenge'), u['id'], time.time() + 300))
                    c.execute("INSERT INTO audit_log(user_id,action,detail) VALUES(?,?,?)", (u['id'], 'Claude connector sign-in approved', ruri[:120]))
                return back(code=code)
        session['mcb_cc_oauth_csrf'] = session.get('mcb_cc_oauth_csrf') or secrets.token_urlsafe(24)
        return render_template_string(AUTH_PAGE, csrf=session['mcb_cc_oauth_csrf'], error=error,
                                      user=(u['full_name'] if u else None))

    def issue(c, user_id, cid, name):
        at, rt = 'mcbt_' + secrets.token_urlsafe(32), 'mcbr_' + secrets.token_urlsafe(32)
        c.execute("""INSERT INTO mcb_claude_keys(user_id,name,key_hash,prefix,kind,expires_at,refresh_hash,refresh_expires,client_id)
                     VALUES(?,?,?,?,'oauth',?,?,?,?)""", (user_id, name, hkey(at), at[:10], time.time() + ACCESS_HOURS * 3600,
                                                           hkey(rt), time.time() + REFRESH_DAYS * 86400, cid))
        return dict(access_token=at, token_type='Bearer', expires_in=ACCESS_HOURS * 3600, refresh_token=rt, scope='documents.read')

    @bp.route('/oauth/token', methods=['POST', 'OPTIONS'])
    def oauth_token():
        if request.method == 'OPTIONS':
            return cors(app.response_class('', 204))
        a = request.form if request.form else (request.get_json(silent=True) or {})
        cid = a.get('client_id') or (request.authorization.username if request.authorization else '')

        def bad(e, d='', st=400):
            return cors(jsonify(error=e, error_description=d)), st
        gt = a.get('grant_type')
        with db() as c:
            if gt == 'authorization_code':
                r = c.execute('SELECT * FROM mcb_claude_oauth_codes WHERE code_hash=?', (hkey(a.get('code') or ''),)).fetchone()
                if not r or r['used'] or r['expires'] < time.time():
                    return bad('invalid_grant', 'Code expired or already used')
                c.execute('UPDATE mcb_claude_oauth_codes SET used=1 WHERE code_hash=?', (r['code_hash'],))
                if (cid and cid != r['client_id']) or (a.get('redirect_uri') and a.get('redirect_uri') != r['redirect_uri']):
                    return bad('invalid_grant', 'Client or return address does not match')
                ver = a.get('code_verifier') or ''
                calc = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).decode().rstrip('=')
                if not ver or not hmac.compare_digest(calc, r['challenge']):
                    return bad('invalid_grant', 'PKCE check failed')
                u = c.execute('SELECT * FROM users WHERE id=?', (r['user_id'],)).fetchone()
                if not u or not u['active'] or u['role'] != 'Partner':
                    return bad('invalid_grant', 'User not allowed')
                c.execute('DELETE FROM mcb_claude_oauth_codes WHERE expires<?', (time.time() - 3600,))
                out = issue(c, u['id'], r['client_id'], 'Claude sign-in ' + time.strftime('%d-%m-%Y %H:%M'))
                return cors(jsonify(out))
            if gt == 'refresh_token':
                rt = a.get('refresh_token') or ''
                k = c.execute("SELECT k.*,u.active uactive,u.role FROM mcb_claude_keys k JOIN users u ON u.id=k.user_id WHERE k.refresh_hash=? AND k.kind='oauth'",
                              (hkey(rt),)).fetchone()
                if not k or not k['active'] or (k['refresh_expires'] or 0) < time.time() or not k['uactive'] or k['role'] != 'Partner':
                    return bad('invalid_grant', 'Sign in again')
                at, nrt = 'mcbt_' + secrets.token_urlsafe(32), 'mcbr_' + secrets.token_urlsafe(32)
                c.execute('UPDATE mcb_claude_keys SET key_hash=?,prefix=?,expires_at=?,refresh_hash=?,refresh_expires=? WHERE id=?',
                          (hkey(at), at[:10], time.time() + ACCESS_HOURS * 3600, hkey(nrt), time.time() + REFRESH_DAYS * 86400, k['id']))
                return cors(jsonify(access_token=at, token_type='Bearer', expires_in=ACCESS_HOURS * 3600, refresh_token=nrt, scope='documents.read'))
        return bad('unsupported_grant_type')

    @bp.route('/oauth/revoke', methods=['POST'])
    def oauth_revoke():
        t = (request.form.get('token') or '')
        with db() as c:
            c.execute("UPDATE mcb_claude_keys SET active=0 WHERE kind='oauth' AND (key_hash=? OR refresh_hash=?)", (hkey(t), hkey(t)))
        return cors(app.response_class('', 200))

    app.register_blueprint(bp)

    @app.context_processor
    def cc_ctx():
        return {'mcb_claude_partner': session.get('role') == 'Partner'}

    app.extensions['mcb_claude_connector'] = VERSION
