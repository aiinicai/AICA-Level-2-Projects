import { useMutation } from "@tanstack/react-query";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { KeyRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { DayChips } from "@/components/app/DayChips";
import { ThemeButton } from "@/components/app/ThemePicker";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { enterCode } from "@/lib/guest.functions";
import { KEYS, useLocal, writeLocal } from "@/lib/local-store";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/gate")({
  head: () => pageHead("Welcome", "Enter the wedding code to open the guest guide."),
  component: Gate,
});

function Gate() {
  const navigate = useNavigate();
  const token = useLocal(KEYS.token);
  const check = useServerFn(enterCode);
  const [code, setCode] = useState("");
  const [wrong, setWrong] = useState(false);

  useEffect(() => {
    if (token) void navigate({ to: "/", replace: true });
  }, [token, navigate]);

  const submit = useMutation({
    mutationFn: (value: string) => check({ data: { code: value } }),
    onSuccess: (result) => {
      if (result.ok) writeLocal(KEYS.token, result.token);
      else setWrong(true);
    },
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setWrong(false);
    if (code.trim()) submit.mutate(code);
  };

  return (
    <main className="relative isolate flex min-h-dvh flex-col justify-end overflow-hidden bg-[#0c1d5a] px-4 pb-6 pt-[max(37dvh,15.5rem)] text-white">
      <div className="absolute inset-x-0 top-0 -z-10 h-[62dvh] min-h-[26rem]">
        <img
          src="/couple/couple-1-960.jpg"
          alt=""
          aria-hidden
          fetchPriority="high"
          className="h-full w-full object-cover object-[50%_18%]"
        />
        <div className="absolute inset-0 bg-gradient-to-b from-[#0c1d5a]/45 via-transparent via-30% to-[#0c1d5a]" />
      </div>
      <div className="absolute right-4 top-[max(1rem,env(safe-area-inset-top))] text-foreground">
        <ThemeButton />
      </div>
      <div className="page-in mx-auto w-full max-w-md text-center">
        <p className="text-xs font-semibold uppercase tracking-[0.3em] text-white/85">The wedding of</p>
        <h1 className="mt-1 text-5xl font-semibold leading-tight drop-shadow-lg">Sean &amp; Karen</h1>
        <p className="mb-4 mt-1 text-lg text-white/90">Monday 21 December 2026</p>
        <DayChips onPhoto className="justify-center" />
        <form
          onSubmit={onSubmit}
          className="panel mt-5 space-y-3 p-5 text-left text-card-foreground backdrop-blur-xl"
          style={{ backgroundColor: "color-mix(in oklab, var(--card) 93%, transparent)" }}
        >
          <label className="block space-y-2">
            <span className="block font-display text-xl font-semibold">Wedding code</span>
            <span className="block text-muted-foreground">
              Type the code the family shared with you. You only need to do this once.
            </span>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              autoCapitalize="characters"
              autoComplete="off"
              autoCorrect="off"
              spellCheck={false}
              placeholder="Wedding code"
              aria-invalid={wrong}
              className="h-14 text-center text-xl tracking-widest"
            />
          </label>
          {wrong ? (
            <p role="alert" className="font-semibold text-destructive">
              That code is not right. Please check it and try again.
            </p>
          ) : null}
          {submit.isError ? (
            <p role="alert" className="font-semibold text-destructive">
              We could not check the code. Check your signal and try again.
            </p>
          ) : null}
          <Button type="submit" size="lg" className="w-full" disabled={submit.isPending || !code.trim()}>
            <KeyRound aria-hidden />
            {submit.isPending ? "Checking" : "Enter"}
          </Button>
        </form>
      </div>
    </main>
  );
}