"""Install MCB Office - Claude connector 1.0 (+ daily backup fix). Usage: python3 install_claude_connector.py /opt/mcb_office"""
import os, re, shutil, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = '# MCB_CLAUDE_CONNECTOR_V1'
NAV = '<!-- MCB_CLAUDE_CONNECTOR_NAV -->'

def main(root):
    root = Path(root).resolve()
    app = root / 'app.py'
    if not app.is_file():
        sys.exit('app.py not found in %s' % root)
    stamp = time.strftime('%Y%m%d_%H%M%S')
    bdir = root / 'migration_logs' / ('before_claude_connector_' + stamp)
    bdir.mkdir(parents=True, exist_ok=True)
    for f in ('app.py', 'templates/base.html', 'mcb_auto_backup.py'):
        if (root / f).exists():
            shutil.copy2(root / f, bdir / Path(f).name)
    print('Backup of changed files:', bdir)

    shutil.copy2(HERE.parent / 'src' / 'mcb_claude_connector.py', root / 'mcb_claude_connector.py')

    s = app.read_text(encoding='utf-8')
    if MARK not in s:
        block = ('\n%s\nfrom mcb_claude_connector import register_mcb_claude_connector\n'
                 'register_mcb_claude_connector(app, globals())\n' % MARK)
        m = re.search(r'\nif __name__ == ["\']__main__["\']:', s)
        s = s[:m.start()] + '\n' + block + s[m.start():] if m else s + block
        app.write_text(s, encoding='utf-8')
        print('app.py: connector registered')
    else:
        print('app.py: connector already registered')

    base = root / 'templates' / 'base.html'
    if base.exists():
        b = base.read_text(encoding='utf-8')
        if NAV not in b:
            link = (NAV + '{% if mcb_claude_partner %}<a class="{{\'active\' if request.endpoint==\'mcb_claude_connector.manage\' else \'\'}}" '
                    'href="{{url_for(\'mcb_claude_connector.manage\')}}"><span class="nav-icon">✦</span><span>Claude Connector</span></a>{% endif %}')
            anchor = "{% if mcb_pdf_partner %}"
            i = b.find(anchor)
            if i >= 0:
                j = b.find('{% endif %}', i) + len('{% endif %}')
                b = b[:j] + link + b[j:]
            else:
                i = b.find('</nav>')
                b = b[:i] + link + b[i:] if i >= 0 else b
            base.write_text(b, encoding='utf-8')
            print('Sidebar: "Claude Connector" link added (Partners only)')

    # daily backup fix: skip sockets / special files such as .gunicorn/gunicorn.ctl
    ab = root / 'mcb_auto_backup.py'
    if ab.exists():
        a = ab.read_text(encoding='utf-8')
        if 'MCB_BACKUP_SOCKET_FIX' not in a:
            a2 = a.replace('EXCLUDE_DIRS = {".venv",', 'EXCLUDE_DIRS = {".gunicorn",".venv",', 1)
            a2 = a2.replace('                if not should_skip(p, root, backup_dir):\n                    files.append(p)',
                            '                if not should_skip(p, root, backup_dir) and p.is_file():  # MCB_BACKUP_SOCKET_FIX\n                    files.append(p)', 1)
            if 'MCB_BACKUP_SOCKET_FIX' in a2:
                ab.write_text(a2, encoding='utf-8')
                print('Daily backup: fixed (skips gunicorn socket file)')
            else:
                print('Daily backup: pattern not found - not changed')

    # ownership same as app.py
    st = app.stat()
    for f in (root / 'mcb_claude_connector.py', app, base, ab):
        try:
            if f.exists():
                os.chown(f, st.st_uid, st.st_gid)
        except Exception:
            pass

    sys.path.insert(0, str(root))
    import py_compile
    for f in ('app.py', 'mcb_claude_connector.py', 'mcb_auto_backup.py'):
        py_compile.compile(str(root / f), doraise=True)
    print('Syntax check OK')

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '/opt/mcb_office')
