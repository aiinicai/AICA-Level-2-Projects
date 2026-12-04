import {
  forwardRef,
  useEffect,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
} from "react";
import { cn } from "@/lib/utils";

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: "primary" | "secondary" | "ghost" | "danger" | "accent" | "add";
    size?: "sm" | "md" | "lg";
  }
>(function Button({ className, variant = "primary", size = "md", ...props }, ref) {
  return (
    <button
      ref={ref}
      className={cn(
        "inline-flex items-center justify-center gap-1 border font-semibold transition-all duration-150 disabled:opacity-50 disabled:pointer-events-none active:translate-y-px",
        size === "sm" && "h-7 px-2.5 text-[11px] rounded-md",
        size === "md" && "h-8 px-3.5 text-xs rounded-md",
        size === "lg" && "h-9 px-4 text-sm rounded-lg",
        variant === "primary" &&
          "border-[#0a2827] bg-[#0f3534] text-white shadow-sm hover:bg-[#1a5a56]",
        variant === "secondary" &&
          "border-[#9bbab5] bg-[#e8f4f2] text-[#122826] hover:bg-[#d7ebe8]",
        variant === "ghost" &&
          "border-transparent bg-transparent text-[#122826] hover:bg-[#d7ebe8]",
        variant === "danger" && "border-[#6b1a1a] bg-[#9b2c2c] text-white hover:bg-[#b13535]",
        variant === "accent" &&
          "border-[#0a2827] bg-[#175652] text-white hover:bg-[#1f6b66]",
        variant === "add" &&
          "h-8 px-3.5 text-[12px] font-bold rounded-md border border-[#0a2827] bg-[#d4a017] text-[#1a2e24] shadow-sm hover:bg-[#e0b028]",
        className
      )}
      {...props}
    />
  );
});

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className, ...props }, ref) {
    return (
      <input
        ref={ref}
        className={cn(
          "h-8 w-full rounded-md border border-[#9bbab5] bg-white px-2 text-xs outline-none transition-colors focus:bg-[#fff6d8] focus:border-[#d4a017]",
          className
        )}
        {...props}
      />
    );
  }
);

export function Label({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <label className={cn("mb-0.5 block text-[11px] font-semibold text-[var(--ink-soft)]", className)}>
      {children}
    </label>
  );
}

export function Select({
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "h-8 w-full rounded-md border border-[#9bbab5] bg-white px-2 text-xs outline-none focus:bg-[#fff6d8] focus:border-[#d4a017]",
        className
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export function Panel({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("busy-win", className)}>
      <div className="busy-win-body">{children}</div>
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "ok" | "warn" | "danger" | "brand";
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-1.5 py-0.5 text-[10px] font-semibold",
        tone === "neutral" && "border-[#9bbab5] bg-[#e8f4f2] text-[#122826]",
        tone === "ok" && "border-[#1a6b45] bg-[#d8f0e4] text-[#1a6b45]",
        tone === "warn" && "border-[#9a6b10] bg-[#f6ebcf] text-[#6b4a08]",
        tone === "danger" && "border-[#9b2c2c] bg-[#f8dede] text-[#9b2c2c]",
        tone === "brand" && "border-[#0f3534] bg-[#d5ece9] text-[#0f3534]"
      )}
    >
      {children}
    </span>
  );
}

type ToastItem = { id: string; msg: string; type: "ok" | "err" };
const listeners = new Set<(items: ToastItem[]) => void>();
let toastItems: ToastItem[] = [];

function emit() {
  listeners.forEach((l) => l([...toastItems]));
}

export function toast(msg: string, type: "ok" | "err" = "ok") {
  const id = Math.random().toString(36).slice(2);
  toastItems = [...toastItems, { id, msg, type }];
  emit();
  setTimeout(() => {
    toastItems = toastItems.filter((t) => t.id !== id);
    emit();
  }, 3500);
}

export function ToastHost() {
  const [items, setItems] = useState<ToastItem[]>([]);
  useEffect(() => {
    listeners.add(setItems);
    setItems([...toastItems]);
    return () => {
      listeners.delete(setItems);
    };
  }, []);
  return (
    <div className="fixed bottom-14 md:bottom-8 right-3 z-[100] flex flex-col gap-2 max-w-xs">
      {items.map((t) => (
        <div
          key={t.id}
          className={cn(
            "rounded-lg border px-3.5 py-2 text-xs text-white shadow-lg",
            "animate-[toast-in_0.25s_ease-out]",
            t.type === "ok" ? "border-[#0a2827] bg-[#0f3534]" : "border-[#5c1515] bg-[#9b2c2c]"
          )}
        >
          {t.msg}
        </div>
      ))}
    </div>
  );
}
