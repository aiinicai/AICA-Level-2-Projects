"""Design system for the app screens: colours and typography come from config/ui_theme.json; spacing and components here."""
import json
from pathlib import Path

from nicegui import ui

_T = json.loads((Path(__file__).resolve().parent.parent / "config" / "ui_theme.json").read_text(encoding="utf-8"))
C = _T["themes"][_T["default_theme"]]


def current():
    """(colours, text size px) chosen in Settings → Appearance."""
    try:
        from .state import STATE
        name = STATE.settings.get("app_theme") or _T["default_theme"]
        size = _T["text_sizes"].get(STATE.settings.get("app_text_size") or _T["default_text_size"], 14)
    except Exception:  # noqa: BLE001
        name, size = _T["default_theme"], 14
    return _T["themes"].get(name, _T["themes"][_T["default_theme"]]), size


def build_css(C, size):
    return f"""
<style>
:root {{ --p:{C['primary']}; --navy:{C['navy']}; --muted:{C['muted']}; --line:{C['line']}; }}
body, .q-body {{ background:{C['bg']}; color:{C['text']};
  font-family:{_T['font_family']}; font-size:{size}px; }}
.app-header {{ background:{C['card']} !important; color:{C['text']} !important; border-bottom:1px solid {C['line']}; height:56px; }}
.brand {{ font-weight:700; font-size:15px; color:{C['navy']}; letter-spacing:.2px; white-space:nowrap }}
.brand small {{ font-weight:500; color:{C['muted']}; font-size:11px; display:block; margin-top:-2px }}
.app-nav {{ background:{C['card']} !important; border-right:1px solid {C['line']}; }}
.app-nav, .app-nav > .q-drawer__content, .app-nav .nicegui-column {{ gap:0 !important; }}
.app-nav .q-drawer__content {{ padding:6px 0 20px !important; }}
.nav-phase {{ font-size:10.5px; font-weight:700; letter-spacing:.8px; text-transform:uppercase; color:{C['muted2']}; margin:14px 14px 4px; }}
.nav-item {{ display:flex; align-items:center; gap:10px; padding:7px 12px; margin:1px 8px; width:calc(100% - 16px); box-sizing:border-box; border-radius:8px; cursor:pointer; color:{C['text2']};
  font-size:13.5px; text-decoration:none; }}
.nav-item:hover {{ background:{C['hover']}; }}
.nav-item.active {{ background:{C['tint']}; color:{C['primary_dark']}; font-weight:600; }}
.nav-item .q-icon {{ font-size:19px; color:{C['muted']} }}
.nav-item.active .q-icon {{ color:{C['primary']} }}
.dot {{ width:8px; height:8px; border-radius:50%; margin-left:auto; flex:none }}
.dot.done {{ background:{C['ok']} }} .dot.wip {{ background:{C['warn']} }} .dot.todo {{ background:#CBD5E1 }} .dot.na {{ background:transparent }}
.page {{ max-width:1520px; margin:0 auto; padding:18px 26px 40px; gap:14px }}
.page-title {{ font-size:21px; font-weight:650; color:{C['navy']}; line-height:1.2 }}
.page-sub {{ font-size:13px; color:{C['muted']} }}
.card {{ background:{C['card']}; border:1px solid {C['line']}; border-radius:12px; box-shadow:0 1px 2px rgba(15,23,42,.04); padding:16px 18px; }}
.card-title {{ font-weight:650; font-size:14.5px; color:{C['navy']}; }}
.card-sub {{ font-size:12.5px; color:{C['muted']} }}
.kpi {{ background:{C['card']}; border:1px solid {C['line']}; border-radius:12px; padding:12px 14px; min-width:150px; flex:1 }}
.kpi .k-l {{ font-size:11.5px; color:{C['muted']}; text-transform:uppercase; letter-spacing:.5px; font-weight:600 }}
.kpi .k-v {{ font-size:22px; font-weight:650; color:{C['navy']}; margin-top:2px; font-variant-numeric:tabular-nums }}
.kpi.ok {{ border-left:4px solid {C['ok']} }} .kpi.warn {{ border-left:4px solid {C['warn']} }} .kpi.err {{ border-left:4px solid {C['err']} }}
.kpi.info {{ border-left:4px solid {C['primary']} }}
.pill {{ display:inline-flex; align-items:center; gap:4px; font-size:11.5px; padding:2px 9px; border-radius:999px; font-weight:600 }}
.pill.ok {{ background:#DCFCE7; color:#166534 }} .pill.warn {{ background:#FEF3C7; color:#92400E }} .pill.err {{ background:#FEE2E2; color:#991B1B }}
.pill.mute {{ background:{C['hover']}; color:{C['muted']} }}
.empty {{ text-align:center; padding:40px 20px; color:{C['muted']} }}
.empty .q-icon {{ font-size:46px; color:#CBD5E1 }}
.hint {{ font-size:12.5px; color:{C['muted']} }}
.help-md h2 {{ font-size:17px; font-weight:650; color:{C['navy']}; margin:6px 0 }}
.help-md h3 {{ font-size:14.5px; font-weight:650; color:{C['primary_dark']}; margin:14px 0 4px }}
.help-md p, .help-md li {{ font-size:13.5px; line-height:1.55 }}
.help-md table {{ border-collapse:collapse; font-size:12.5px; margin:6px 0 }} .help-md td, .help-md th {{ border:1px solid {C['line']}; padding:4px 6px }}
.launch-hero {{ background:linear-gradient(135deg,{C['navy']} 0%,{C['primary']} 100%); color:#fff; border-radius:16px; padding:30px 34px }}
.action-tile {{ background:{C['card']}; border:1px solid {C['line']}; border-radius:14px; padding:20px; cursor:pointer; transition:all .15s; min-height:132px }}
.action-tile:hover {{ border-color:{C['primary']}; box-shadow:0 6px 18px rgba(15,23,42,.12); transform:translateY(-1px) }}
.action-tile .q-icon {{ font-size:30px; color:{C['primary']} }}
.action-tile .t {{ font-weight:650; font-size:15px; margin-top:8px; color:{C['navy']} }}
.action-tile .d {{ font-size:12.5px; color:{C['muted']}; margin-top:2px }}
.todo-row {{ display:flex; align-items:center; gap:10px; padding:9px 4px; border-bottom:1px solid {C['hover']} }}
.outline-item {{ padding:6px 10px; border-radius:8px; cursor:pointer; font-size:13px; display:flex; align-items:center; gap:8px; border:1px solid transparent }}
.outline-item:hover {{ background:{C['soft']} }}
.outline-item.sel {{ background:{C['tint']}; border-color:{C['tint_line']}; color:{C['primary_dark']}; font-weight:600 }}
.drag {{ cursor:grab; color:{C['muted2']} }}
.ag-theme-quartz, .nicegui-aggrid {{ --ag-font-family:inherit; --ag-font-size:13px; --ag-header-background-color:{C['soft']}; --ag-background-color:{C['card']}; --ag-foreground-color:{C['text']};
  --ag-row-height:32px; --ag-header-height:36px; --ag-active-color:{C['primary']}; --ag-borders:solid 1px; --ag-border-color:{C['line']} }}
.ag-cell-ro {{ background:{C['soft']}; color:{C['text2']} }}
.ag-cell-bad {{ background:#FEE2E2 !important }}
.ag-cell-warn {{ background:#FEF3C7 !important }}
.q-tab {{ text-transform:none !important; font-weight:600 }}
.q-btn {{ text-transform:none !important; font-weight:600; letter-spacing:.1px }}
.q-field--outlined .q-field__control {{ border-radius:8px }}
.q-uploader {{ border:2px dashed {C['tint_line']} !important; box-shadow:none !important; border-radius:12px !important; background:{C['card']} !important; width:100% }}
.q-uploader .q-uploader__header {{ background:{C['tint']} !important; color:{C['primary_dark']} !important }}
.q-uploader .q-uploader__header .q-btn {{ color:{C['primary_dark']} !important }}
.hdr-co .q-btn__content .block {{ max-width:clamp(140px, 22vw, 320px); overflow:hidden; white-space:nowrap; text-overflow:ellipsis }}
.q-uploader__list {{ min-height:44px !important; padding:6px 12px !important }}
.q-uploader__subtitle {{ display:none }}
.chg-before {{ background:#FEE2E2; text-decoration:line-through; color:#7F1D1D }} .chg-after {{ background:#DCFCE7; color:#14532D; font-weight:600 }}
.sit-card {{ border:1.5px solid {C['line']}; box-shadow:none }} .sit-card:hover {{ border-color:{C['primary']} }}
.sit-on {{ border:2px solid {C['primary']} !important; background:{C['tint']} !important }}
.fld {{ background:#E0F2FE; color:#075985; border-radius:6px; padding:0 6px; margin:0 1px; font-weight:600; white-space:nowrap; cursor:default }}
.fld.bad {{ background:#FEE2E2; color:#991B1B }}
.lock-banner {{ background:#FFF7ED; border:1px solid #FDBA74; color:#9A3412; border-radius:10px; padding:6px 12px; gap:10px }}
.sticky-actions {{ position:sticky; bottom:0; background:{C['bg']}; backdrop-filter:blur(4px); padding:10px 0; border-top:1px solid {C['line']}; z-index:5 }}
</style>
<script>
window.fmtIN = (v, d) => {{
  d = (d === undefined) ? 2 : d;
  if (v === null || v === undefined || v === '') return '';
  const n = Number(v); if (isNaN(n)) return v;
  if (Math.abs(n) < 0.005) return '-';
  const s = Math.abs(n).toLocaleString('en-IN', {{minimumFractionDigits: d, maximumFractionDigits: d}});
  return n < 0 ? '(' + s + ')' : s;
}};
window.parseNum = (v) => {{
  if (v === null || v === undefined) return 0;
  let s = String(v).replace(/,/g, '').replace(/₹/g, '').trim(); let neg = false;
  if (/^\\(.*\\)$/.test(s)) {{ neg = true; s = s.slice(1, -1); }}
  if (/-$/.test(s)) {{ neg = true; s = s.slice(0, -1); }}
  if (/cr$/i.test(s)) {{ neg = true; s = s.replace(/cr$/i, ''); }}
  s = s.replace(/dr$/i, '').trim();
  const n = parseFloat(s); return isNaN(n) ? 0 : (neg ? -Math.abs(n) : n);
}};
</script>
"""


def apply():
    C, size = current()
    ui.add_head_html(build_css(C, size))
    ui.colors(primary=C["primary"], secondary=C["navy"], accent=C["accent"], positive=C["ok"], negative=C["err"], warning=C["warn"], info=C["info"])
    ui.dark_mode(bool(C.get("dark")))
