import os
import shutil
import subprocess

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_voice_parser_cases():
    here = os.path.dirname(__file__)
    r = subprocess.run(["node", os.path.join(here, "voice_run.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_voice_parser_never_crashes():
    code = """
const VP=require(process.argv[1]); const m=[{id:1,name:'Dad',role:'Father'}];
const junk=['', '   ', '🎤🎤', 'a'.repeat(5000), '७ बजे '.repeat(40), 'at 99 pm every 0 days', '<script>alert(1)</script>', 'every 999 months at 25:99', null, undefined];
for (const j of junk) { const r=VP.parse(j,m,1,new Date()); if (r.title.length>120) throw new Error('title too long'); if (!['morning','afternoon','evening'].includes(r.session)) throw new Error('bad session'); }
"""
    p = os.path.abspath(os.path.join(os.path.dirname(__file__), "../app/static/voice.js"))
    r = subprocess.run(["node", "-e", code, p], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_whatsapp_message_text():
    here = os.path.dirname(__file__)
    r = subprocess.run(["node", os.path.join(here, "msg_run.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
