import argparse
import json
import sys
from datetime import date

from .excel_io import FileError, read_table
from .mapping import mapping_file_content, suggest_mapping
from .pipeline import ApprovalError, approve_run, run_payroll
from .rates import RateTable
from .store import Store


def _today(s):
    return date.fromisoformat(s) if s else None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="payroll_tool", description="India payroll: EPF / ESIC / TDS (Phase 1)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("suggest-mapping", help="suggest column mapping for an input file")
    s.add_argument("--input", required=True)
    s.add_argument("--out", required=True, help="mapping JSON to review and confirm")

    r = sub.add_parser("run", help="prepare a DRAFT payroll run (maker)")
    r.add_argument("--root", required=True)
    r.add_argument("--client", required=True)
    r.add_argument("--month", required=True, help="YYYY-MM")
    r.add_argument("--input", required=True)
    r.add_argument("--master", required=True)
    r.add_argument("--mapping")
    r.add_argument("--confirm-mapping", action="store_true", help="treat the mapping file as confirmed")
    r.add_argument("--config", help="JSON file overriding defaults")
    r.add_argument("--user", required=True)
    r.add_argument("--today", help=argparse.SUPPRESS)

    a = sub.add_parser("approve", help="approve a DRAFT run (checker, must differ from maker)")
    a.add_argument("--root", required=True)
    a.add_argument("--client", required=True)
    a.add_argument("--month", required=True)
    a.add_argument("--version", type=int)
    a.add_argument("--user", required=True)
    a.add_argument("--acknowledge-warnings", action="store_true")
    a.add_argument("--today", help=argparse.SUPPRESS)

    c = sub.add_parser("rates-confirm", help="record that a VERIFY rate item was checked against the official source")
    c.add_argument("--root", required=True)
    c.add_argument("--item", required=True)
    c.add_argument("--user", required=True)
    c.add_argument("--today", help=argparse.SUPPRESS)

    v = sub.add_parser("verify-audit", help="check the audit log hash chain")
    v.add_argument("--root", required=True)
    v.add_argument("--client", required=True)

    args = ap.parse_args(argv)
    try:
        if args.cmd == "suggest-mapping":
            headers, _ = read_table(args.input)
            sug = suggest_mapping(headers)
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(mapping_file_content(sug), f, indent=2)
            for x in sug:
                print(f"{x['header']:<28} -> {str(x['canonical']):<20} {x['confidence']:.2f} {x['status']}")
            print(f"\nWrote {args.out}. Review it, set \"confirmed\": true, then use it with `run --mapping`.")
        elif args.cmd == "run":
            cfg = None
            if args.config:
                with open(args.config, encoding="utf-8") as fh:
                    cfg = json.load(fh)
            res = run_payroll(args.root, args.client, args.month, args.input, args.master, args.user,
                              args.mapping, args.confirm_mapping, cfg, _today(args.today))
            for m in res["messages"]:
                print(f"{m.sev:<7} {m.code} {m.emp or '-':<8} {m.field}: {m.text}")
            print(f"\n{res['status']}: {res['folder']}")
            if res["status"] == "BLOCKED":
                return 2
        elif args.cmd == "approve":
            run = approve_run(args.root, args.client, args.month, args.user, args.version,
                              args.acknowledge_warnings, _today(args.today))
            print(f"APPROVED {run['run_id']} (maker {run['maker']}, checker {run['checker']})")
        elif args.cmd == "rates-confirm":
            RateTable.confirm(args.item, _today(args.today) or date.today(), Store(args.root, "_global").rates_confirm_path)
            Store(args.root, "_global").audit("RATE_CONFIRMED", args.user, item=args.item)
            print(f"Recorded check of {args.item}")
        elif args.cmd == "verify-audit":
            ok, msg = Store(args.root, args.client).verify_audit()
            print(msg)
            return 0 if ok else 3
    except (ApprovalError, FileError, ValueError, FileNotFoundError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
