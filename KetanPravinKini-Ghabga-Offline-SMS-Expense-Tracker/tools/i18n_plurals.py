"""Rewrite "...${n} day${if (n == 1) "" else "s"}..." literals as trn(n, "{0} day...", "{0} days...", ...)."""
import re, sys
from pathlib import Path
ns = {}
exec(Path(__file__).with_name("i18n_wrap.py").read_text(encoding="utf-8").split("def main")[0], ns)
scan, split_template = ns["scan_literals"], ns["split_template"]
PL = re.compile(r'\$\{if \((.+?) == 1(L?)\) "([a-z]*)" else "([a-z]+)"\}')

def convert(body):
    m = PL.search(body)
    if not m or PL.search(body, m.end()): return None
    expr, long_, a, b = m.groups()
    if a == "":  # word${if (n == 1) "" else "s"}
        one_body, other_body = body[:m.start()] + body[m.end():], body[:m.start()] + b + body[m.end():]
        one_body = body[:m.start()] + body[m.end():]
        other_body = body[:m.start()] + "s" + body[m.end():] if b == "s" else body[:m.start()] + b + body[m.end():]
    else:
        one_body, other_body = body[:m.start()] + a + body[m.end():], body[:m.start()] + b + body[m.end():]
    one, other = split_template(one_body), split_template(other_body)
    if not one or not other: return None
    (t1, args), (t2, _) = one, other
    count = "(" + expr + ").toInt()" if long_ else expr
    def bare(e): return e.strip().removeprefix("{").removesuffix("}")
    k = next((i for i, x in enumerate(args) if bare(x) == expr.strip()), None)
    order = ([k] if k is not None else []) + [i for i in range(len(args)) if i != k]
    shift = 0 if k is not None else 1
    remap = {old: new + shift for new, old in enumerate(order)}
    def ren(t): return re.sub(r"\{(\d+)\}", lambda q: "{%d}" % remap[int(q.group(1))], t)
    rest = [args[i] for i in order if i != k]
    return 'trn(%s, "%s", "%s"%s)' % (count, ren(t1), ren(t2), "".join(", " + x for x in rest))

for f in sys.argv[1:]:
    p = Path(f); src = p.read_text(encoding="utf-8"); out, last, n = [], 0, 0
    for a, b, body in scan(src):
        r = convert(body)
        if r: out += [src[last:a], r]; last = b; n += 1
    if n:
        out.append(src[last:]); s = "".join(out)
        if "import com.ghabga.app.i18n.trn\n" not in s:
            mm = re.search(r"^import .*$", s, re.M); s = s[:mm.start()] + "import com.ghabga.app.i18n.trn\n" + s[mm.start():]
        p.write_text(s, encoding="utf-8")
    print(n, f)
