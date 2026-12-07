// deno-lint-ignore-file no-explicit-any
// Test helper: an in-memory fake of the supabase-js surface the functions use.
// Not imported by any deployed function.

export interface Call {
  kind: "rpc" | "from";
  name: string;
  args?: Record<string, unknown>;
  ops?: Array<[string, unknown[]]>;
}

type RpcImpl = (args: Record<string, unknown>) => unknown | { error: { message: string; code?: string } };

export function fakeClient(opts: {
  rpc?: Record<string, RpcImpl>;
  tables?: Record<string, Record<string, unknown>[]>;
}) {
  const calls: Call[] = [];
  const client = {
    calls,
    rpc(name: string, args: Record<string, unknown> = {}) {
      calls.push({ kind: "rpc", name, args });
      const impl = opts.rpc?.[name];
      if (!impl) return Promise.resolve({ data: null, error: { message: `function ${name} not faked` } });
      const out = impl(args) as any;
      if (out && typeof out === "object" && "error" in out && out.error) return Promise.resolve({ data: null, error: out.error });
      return Promise.resolve({ data: out, error: null });
    },
    from(table: string) {
      const call: Call = { kind: "from", name: table, ops: [] };
      calls.push(call);
      let rows = [...(opts.tables?.[table] ?? [])];
      let single = false;
      let head = false;
      let limitN: number | undefined;
      const b: any = {
        select(_cols?: string, o?: { count?: string; head?: boolean }) {
          call.ops!.push(["select", [_cols, o]]);
          head = !!o?.head;
          return b;
        },
        eq(c: string, v: unknown) { call.ops!.push(["eq", [c, v]]); rows = rows.filter((r) => r[c] === v); return b; },
        neq(c: string, v: unknown) { call.ops!.push(["neq", [c, v]]); rows = rows.filter((r) => r[c] !== v); return b; },
        gt(c: string, v: any) { call.ops!.push(["gt", [c, v]]); rows = rows.filter((r) => (r[c] as any) > v); return b; },
        gte(c: string, v: any) { call.ops!.push(["gte", [c, v]]); rows = rows.filter((r) => (r[c] as any) >= v); return b; },
        lte(c: string, v: any) { call.ops!.push(["lte", [c, v]]); rows = rows.filter((r) => (r[c] as any) <= v); return b; },
        in(c: string, v: unknown[]) { call.ops!.push(["in", [c, v]]); rows = rows.filter((r) => v.includes(r[c])); return b; },
        is(c: string, v: unknown) { call.ops!.push(["is", [c, v]]); rows = rows.filter((r) => (r[c] ?? null) === v); return b; },
        or(expr: string) { call.ops!.push(["or", [expr]]); return b; },
        contains(c: string, v: unknown) { call.ops!.push(["contains", [c, v]]); return b; },
        order(c: string, o?: unknown) { call.ops!.push(["order", [c, o]]); return b; },
        limit(n: number) { call.ops!.push(["limit", [n]]); limitN = n; return b; },
        update(v: unknown) { call.ops!.push(["update", [v]]); return b; },
        maybeSingle() { single = true; return b; },
        then(res: (v: unknown) => unknown, rej?: (e: unknown) => unknown) {
          const data = limitN !== undefined ? rows.slice(0, limitN) : rows;
          const out = single
            ? { data: data[0] ?? null, error: null }
            : { data: head ? null : data, error: null, count: rows.length };
          return Promise.resolve(out).then(res, rej);
        },
      };
      return b;
    },
  };
  return client;
}
