import type { DummyRuleMap, OxlintConfig } from "oxlint";

import strict from "./tools/oxlint/strict.ts";

/** The strict rules that React and TanStack Router code cannot meet. */
const FRAMEWORK: DummyRuleMap = {
  // Props, events and DOM nodes are mutable types this project does not own.
  "typescript/prefer-readonly-parameter-types": "off",
  // A route throws the values TanStack Router's redirect() and notFound() return.
  "typescript/only-throw-error": [
    "error",
    {
      allow: [
        { from: "package", name: ["NotFoundError", "Redirect"], package: "@tanstack/router-core" },
      ],
    },
  ],
};

/** The strict rules shadcn/ui components break as `shadcn add` writes them. */
const SHADCN_UI_NOT_CLEAN = [
  "anti-slop/no-runtime-typeof",
  "anti-slop/no-unknown-parameters",
  "curly",
  "import/consistent-type-specifier-style",
  "import/no-namespace",
  "no-negated-condition",
  "no-param-reassign",
  "no-shadow",
  "object-shorthand",
  "require-unicode-regexp",
  "typescript/consistent-return",
  "typescript/consistent-type-assertions",
  "typescript/consistent-type-imports",
  "typescript/explicit-module-boundary-types",
  "typescript/no-confusing-void-expression",
  "typescript/no-deprecated",
  "typescript/no-import-type-side-effects",
  "typescript/no-unnecessary-template-expression",
  "typescript/no-unnecessary-type-assertion",
  "typescript/no-unnecessary-type-conversion",
  "typescript/no-unsafe-argument",
  "typescript/no-unsafe-assignment",
  "typescript/no-unsafe-member-access",
  "typescript/no-unsafe-type-assertion",
  "typescript/prefer-nullish-coalescing",
  "typescript/restrict-template-expressions",
  "typescript/strict-boolean-expressions",
  "unicorn/explicit-length-check",
  "unicorn/no-negated-condition",
  "unicorn/no-useless-undefined",
  "unicorn/prefer-string-replace-all",
];

/** The strict rules each starter file breaks as shipped. Delete a rule from a file's list once the file is clean of it. */
const STARTER_NOT_CLEAN = {
  "eslint.config.js": ["typescript/no-deprecated"],
  "src/hooks/use-mobile.tsx": [
    "import/no-namespace",
    "typescript/explicit-module-boundary-types",
    "typescript/no-confusing-void-expression",
    "typescript/strict-boolean-expressions",
    "unicorn/no-useless-undefined",
  ],
  "src/lib/error-capture.ts": [
    "anti-slop/no-runtime-typeof",
    "anti-slop/no-unknown-parameters",
    "curly",
    "eqeqeq",
    "no-console",
    "quality/no-unknown-returns",
    "typescript/array-type",
    "typescript/consistent-type-assertions",
    "typescript/no-confusing-void-expression",
    "typescript/no-unnecessary-type-assertion",
    "typescript/no-unsafe-type-assertion",
    "unicorn/numeric-separators-style",
  ],
  "src/lib/lovable-error-reporting.ts": [
    "@nkzw/no-instanceof",
    "anti-slop/no-runtime-typeof",
    "anti-slop/no-unknown-parameters",
    "curly",
    "no-underscore-dangle",
    "quality/no-unsafe-dictionary-type",
    "typescript/consistent-type-assertions",
    "typescript/explicit-module-boundary-types",
  ],
  "src/lib/utils.ts": [
    "import/consistent-type-specifier-style",
    "typescript/array-type",
    "typescript/explicit-module-boundary-types",
  ],
  "src/router.tsx": ["typescript/explicit-module-boundary-types"],
  "src/routes/__root.tsx": [
    "import/consistent-type-specifier-style",
    "no-console",
    "typescript/consistent-type-imports",
    "typescript/no-floating-promises",
    "unicorn/text-encoding-identifier-case",
  ],
  "src/server.ts": [
    "anti-slop/no-unknown-parameters",
    "curly",
    "import/no-duplicates",
    "import/no-unassigned-import",
    "no-console",
    "require-await",
    "typescript/consistent-type-assertions",
    "typescript/explicit-module-boundary-types",
    "typescript/no-unsafe-type-assertion",
    "typescript/prefer-nullish-coalescing",
  ],
  "src/start.ts": ["anti-slop/no-runtime-typeof", "eqeqeq", "no-console"],
  "src/test/setup.ts": ["import/no-unassigned-import"],
};

/** The strict rules the files break that Lovable Cloud and Lovable Auth add once and the project then owns. */
const SCAFFOLD_NOT_CLEAN = {
  "src/integrations/auth/**": [
    "curly",
    "import/consistent-type-specifier-style",
    "typescript/no-non-null-assertion",
    "typescript/prefer-nullish-coalescing",
    "typescript/strict-boolean-expressions",
  ],
  "src/routes/_authenticated/route.tsx": ["typescript/strict-boolean-expressions"],
};

function off(rules: ReadonlyArray<string>): DummyRuleMap {
  return Object.fromEntries(rules.map((rule) => [rule, "off"]));
}

export default {
  options: { typeAware: true },
  plugins: strict.plugins,
  jsPlugins: strict.jsPlugins,
  ignorePatterns: [
    "dist/**",
    ".output/**",
    ".vinxi/**",
    ".oj-cache/**",
    "src/routeTree.gen.ts",
    // Agent tooling folders and the lint setup are not app source.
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
    "tools/oxlint/**",
    // Lovable Cloud, Lovable Auth and Lovable Emails write and rewrite these files, so a finding has no fix.
    "src/integrations/supabase/**",
    "src/integrations/lovable/**",
    "src/integrations/lovable-client.ts",
    "src/integrations/lovable.server.ts",
    "src/routes/lovable/email/**",
    "src/routes/email/unsubscribe.ts",
    "src/lib/email-templates/**",
    // Companion apps and editor views are separate packages.
    "expo/**",
    "mobile/**",
    "desktop/**",
    ".lovable/**",
  ],
  rules: { ...strict.rules, ...FRAMEWORK },
  overrides: [
    { files: ["src/components/ui/**"], rules: off(SHADCN_UI_NOT_CLEAN) },
    ...Object.entries({ ...STARTER_NOT_CLEAN, ...SCAFFOLD_NOT_CLEAN }).map(([file, rules]) => ({
      files: [file],
      rules: off(rules),
    })),
  ],
} satisfies OxlintConfig;
