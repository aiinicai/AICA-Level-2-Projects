import js from "@eslint/js";
import eslintPluginPrettier from "eslint-plugin-prettier/recommended";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", ".output", ".vinxi", ".oj-cache", "tools/oxlint"] },
  // Companion apps, editor views and agent tooling folders are not app source.
  {
    ignores: [
      "expo",
      "mobile",
      "desktop",
      ".lovable",
      ".agent",
      ".agents",
      ".claude",
      ".claude-plugin",
      ".codex",
      ".continue",
      ".cursor",
      ".gemini",
      ".opencode",
      ".pi",
      ".roo",
      ".windsurf",
      ".workspace",
    ],
  },
  // Lovable Emails writes and rewrites these files.
  {
    ignores: [
      "src/routes/lovable/email",
      "src/routes/email/unsubscribe.ts",
      "src/lib/email-templates",
    ],
  },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2020,
      globals: globals.browser,
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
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
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      "@typescript-eslint/no-unused-vars": "off",
    },
  },
  eslintPluginPrettier,
  // A warning, so that formatting alone never fails the lint script.
  { rules: { "prettier/prettier": "warn" } },
);
