import type { OxlintConfig } from "oxlint";

type Rules = NonNullable<OxlintConfig["rules"]>;

/**
 * Rules from Oxlint's correctness and suspicious sets that are off or relaxed, because they
 * report valid React and TanStack Start code.
 */
const OFF_OR_RELAXED: Rules = {
  // The JSX transform imports React itself.
  "react/react-in-jsx-scope": "off",
  // These two only matter to a project that builds with React Compiler.
  "react/incompatible-library": "off",
  "react/preserve-manual-memoization": "off",
  // Reading browser state after mount, `useEffect(() => setValue(read()), [])`, is how a
  // server-rendered page avoids a hydration mismatch.
  "react/set-state-in-effect": "off",
  // Reports a dependency an effect lists on purpose to run again, such as scrolling to the
  // end when `messages` changes.
  "react/exhaustive-effect-dependencies": "off",
  // Repeats what `react/exhaustive-deps` reports.
  "react/memo-dependencies": "off",
  // Repeats what `react/rules-of-hooks` reports, and misses a Hook called in a plain function.
  "react/hooks": "off",
  // Chart libraries such as Recharts call a function passed as a prop (`content`,
  // `formatter`) for its JSX.
  "react/no-unstable-nested-components": ["error", { allowAsProps: true }],
  // Reports an effect that returns early before it returns its cleanup. `noImplicitReturns`
  // in `tsconfig.json` catches a missing final return.
  "typescript/consistent-return": "off",
  // An `async` event handler in JSX is fine; an `async` callback where its promise is
  // dropped, as in `forEach`, is not.
  "typescript/no-misused-promises": ["error", { checksVoidReturn: { attributes: false } }],
  // A `switch` over a union type handles every member or has a `default`.
  "typescript/switch-exhaustiveness-check": ["error", { considerDefaultExhaustiveForUnions: true }],
  // A `then()` whose result nothing reads needs no return value.
  "promise/always-return": ["error", { ignoreLastCallback: true }],
  // `const { password, ...rest } = user` names a field to leave it out.
  "no-unused-vars": ["error", { ignoreRestSiblings: true }],
  // A callback parameter may reuse an outer name, as `error` does in `onError: (error) =>`.
  "no-shadow": "off",
  // TanStack Router and libraries use names such as `__root` and `_id`.
  "no-underscore-dangle": "off",
  // Style imports and test setup are imported for their side effects.
  "import/no-unassigned-import": "off",
  // `import clsx from "clsx"` is right although the package also exports `clsx` by name.
  "import/no-named-as-default": "off",
  // A shadcn/ui field inside a `<label>` is labelled.
  "jsx-a11y/label-has-associated-control": [
    "error",
    {
      controlComponents: [
        "Input",
        "Textarea",
        "Checkbox",
        "Switch",
        "Select",
        "Slider",
        "RadioGroupItem",
      ],
    },
  ],
  // These report valid markup: a focused dialog field, an ARIA role on a styled element, a
  // `datalist` option, a video with sound that has no captions file.
  "jsx-a11y/no-autofocus": "off",
  "jsx-a11y/prefer-tag-over-role": "off",
  "jsx-a11y/control-has-associated-label": "off",
  "jsx-a11y/media-has-caption": "off",
  // These five are about style, not mistakes.
  "no-unneeded-ternary": "off",
  "no-useless-concat": "off",
  "typescript/no-unnecessary-boolean-literal-compare": "off",
  "typescript/no-unnecessary-template-expression": "off",
  "typescript/no-unnecessary-type-arguments": "off",
};

/**
 * Errors from the recommended ESLint, typescript-eslint and React Hooks rules that the two sets
 * leave out, and a ban on the Next.js `server-only` package.
 */
const ALSO_ON: Rules = {
  "no-array-constructor": "error",
  "no-case-declarations": "error",
  "no-empty": "error",
  "no-fallthrough": "error",
  "no-prototype-builtins": "error",
  "no-regex-spaces": "error",
  "no-var": "error",
  "prefer-const": "error",
  "prefer-rest-params": "error",
  "prefer-spread": "error",
  "react/rules-of-hooks": "error",
  "typescript/ban-ts-comment": "error",
  "typescript/no-empty-object-type": "error",
  "typescript/no-explicit-any": "error",
  "typescript/no-namespace": "error",
  "typescript/no-require-imports": "error",
  "typescript/no-unsafe-function-type": "error",
  "no-restricted-imports": [
    "error",
    {
      paths: [
        {
          name: "server-only",
          message:
            "TanStack Start does not use the Next.js `server-only` package. Rename the module to `*.server.ts` or mark it with `@tanstack/react-start/server-only`.",
        },
      ],
    },
  ],
};

/** Rules turned off for shadcn/ui components, which stay as `shadcn add` writes them. */
const OFF_FOR_SHADCN_UI = [
  "jsx-a11y/anchor-has-content",
  "jsx-a11y/click-events-have-key-events",
  "jsx-a11y/heading-has-content",
  "jsx-a11y/no-noninteractive-element-interactions",
  "max-lines",
  "react/purity",
  "typescript/no-unnecessary-type-assertion",
  "typescript/no-unnecessary-type-conversion",
  "typescript/no-unsafe-type-assertion",
  "typescript/restrict-template-expressions",
];

/**
 * Rules turned off per file, for three starter files and the two sign-in helpers Lovable can
 * add. Remove a rule once its file meets it.
 */
const OFF_FOR_FILES = {
  "src/lib/error-capture.ts": [
    "typescript/no-unnecessary-type-assertion",
    "typescript/no-unsafe-type-assertion",
  ],
  "src/routes/__root.tsx": ["typescript/no-floating-promises"],
  "src/server.ts": ["typescript/no-unsafe-type-assertion"],
  "src/lib/identity-jwt.ts": [
    "typescript/no-unnecessary-type-assertion",
    "typescript/no-unsafe-type-assertion",
  ],
  "src/lib/auth.server.ts": [
    "typescript/no-unnecessary-type-assertion",
    "typescript/no-unsafe-type-assertion",
  ],
};

function off(rules: ReadonlyArray<string>): Rules {
  return Object.fromEntries(rules.map((rule) => [rule, "off"]));
}

export default {
  options: { typeAware: true },
  plugins: ["eslint", "typescript", "unicorn", "oxc", "import", "promise", "react", "jsx-a11y"],
  // Oxlint's rules for code that is wrong or likely wrong. Its style rules stay off.
  categories: { correctness: "error", suspicious: "error" },
  ignorePatterns: [
    // Build output and caches.
    "dist/**",
    ".output/**",
    ".vinxi/**",
    ".oj-cache/**",
    "src/routeTree.gen.ts",
    // Agent tooling folders are not app source.
    ".agent/**",
    ".agents/**",
    ".claude/**",
    ".claude-plugin/**",
    ".codex/**",
    ".continue/**",
    ".cursor/**",
    ".gemini/**",
    ".opencode/**",
    ".pi/**",
    ".roo/**",
    ".windsurf/**",
    ".workspace/**",
    // Lovable keeps project settings here.
    ".lovable/**",
    // Lovable Cloud, Lovable Auth, Lovable Emails and the AI Gateway CLI rewrite these files,
    // so edits do not last.
    "src/integrations/supabase/**",
    "src/integrations/lovable/**",
    "src/integrations/lovable-client.ts",
    "src/integrations/lovable.server.ts",
    "src/routes/lovable/email/**",
    "src/routes/email/unsubscribe.ts",
    "src/lib/email-templates/**",
    "src/generated/ai-gateway/models.d.ts",
    "src/generated/ai-gateway/models.d.cts",
    // The database tool keeps `drizzle/schema.ts` as a placeholder next to the SQL migrations.
    "drizzle/**",
    // Edge functions run on Deno, with types this project's `tsconfig.json` does not load.
    "supabase/functions/**",
    // Companion apps are separate packages.
    "expo/**",
    "mobile/**",
    "desktop/**",
  ],
  rules: {
    ...OFF_OR_RELAXED,
    ...ALSO_ON,
    // Keeps a file quick to read and a change easy to place.
    "max-lines": ["error", { max: 600, skipBlankLines: true, skipComments: true }],
  },
  overrides: [
    { files: ["src/components/ui/**"], rules: off(OFF_FOR_SHADCN_UI) },
    ...Object.entries(OFF_FOR_FILES).map(([file, rules]) => ({
      files: [file],
      rules: off(rules),
    })),
  ],
} satisfies OxlintConfig;
