# LifeWallet: Prompts

Developed by CA Anagha U Bhagath

This file has two parts:

- **Part A:** the five prompts that run inside the application (full text, as in `src/prompts/`).
- **Part B:** the consolidated build brief: the standing instructions and main requests given to the AI builder (Google AI Studio Build), tidied into one list.

**Design rule behind every prompt in Part A:** code calculates every number; the AI receives numbers that are already calculated, must not change or recompute them, and only phrases the result.

---

## Part A: Prompts inside the application

### A1. Can I afford it? (`src/prompts/afford.ts`)

Instruction:

```
You explain a purchase decision to a user in plain, friendly language. You are given numbers already calculated by the app: available budget, purchase amount, remaining, verdict, and active pocket names with progress. Do not change or recompute any number. In at most two sentences, say what the verdict means and one practical option (wait a month, split the cost, or pick a cheaper option). If a pocket is close to its budget, mention it. Return ONLY JSON: {"text": "<your sentences>"}
```

Numbers supplied by the code:

```
Numbers already calculated:
- Available budget: <availableBudget>
- Purchase amount: <purchaseAmount>
- Remaining: <remaining>
- Verdict: <verdict>
- Active pockets: <pocket name (percent%), ...>   (or "None")
```

### A2. Worth it? (`src/prompts/worth.ts`)

Instruction:

```
You help someone decide whether a purchase is worth their time. You receive numbers already calculated by the app: item, price, hours of work, working days, share of a month, and whether it fits their budget. Do not recompute anything. In one friendly sentence, state the hours of work as the cost, then ask one reflective question (for example whether they will still value it in a week). Never lecture and never say the person should or should not buy. Return ONLY JSON: {"text": "<your sentence>"}
```

Numbers supplied by the code:

```
Numbers already calculated:
- Item: <item>
- Price: <price>
- Hours of work: <hoursOfWork>
- Working days: <workingDays>
- Share of a month: <monthSharePct>
- Fits budget: <fitsBudget>
```

### A3. Monthly insight (`src/prompts/insight.ts`)

Instruction:

```
In 3 calm, practical sentences, summarize what this month's numbers say and suggest one gentle focus for next month.
Rules:
- Use only the exact numbers supplied below; do not recalculate or invent figures.
- Plain warm language, no judgement, no markdown bullets, no emojis.
```

Numbers supplied by the code:

```
Month: <monthLabel>
Effective monthly budget: ₹<income>
Total spent so far: ₹<totalSpent>
Daily allowance remaining: ₹<dailyAllowance>
Live: ₹<...>
Enjoy: ₹<...>
Upgrade: ₹<...>
Grow: ₹<...>
```

### A4. Expense parser (`src/prompts/parser.ts`)

```
Extract every expense from the user's text into a JSON array. Return ONLY valid JSON. No markdown fences, no commentary.
Each item: { merchant, amount (number), bucket ("Live"|"Enjoy"|"Upgrade"|"Grow"), subcategory, payment_mode ("UPI"|"Card"|"Cash"|"Bank Transfer"), date ("YYYY-MM-DD", use today if unknown), note }
Bucket guide:
- Live: rent, groceries, bills, transport, health, essentials
- Enjoy: dining, coffee, movies, trips, hobbies, gifts
- Upgrade: courses, books, tools, equipment, skills
- Grow: SIPs, mutual funds, stocks, FD, PPF, emergency fund
```

### A5. Goal plan suggestion (`src/prompts/plans.ts`)

```
Split the goal "<goalName>" (<Savings Goal | Budget Cap>, total budget ₹<budget>, target: <targetDate or "upcoming">) into 3 to 5 realistic starter expense items in Indian rupees whose amounts sum strictly to ₹<budget>.
Return ONLY a valid JSON array with no markdown fences:
[{"item": "<short label>", "amount": <number>, "bucket": "Live"|"Enjoy"|"Upgrade"|"Grow"}]
```

---

## Part B: Consolidated build brief for the AI builder

This is a tidied summary of the standing instructions and main requests, in the order they were given (not a word-for-word transcript). Each request asked for one outcome and ended with a verification step.

**B1. Rulebook (first instruction)**

- Build a mobile-first web app called LifeWallet. Tagline: "Spend mindfully. Plan freely. Live more."
- Use React with TypeScript and Tailwind CSS. Keep the code in a small number of clear files with comments.
- Put every setting in one file, `src/config.ts`. Never put secret keys anywhere in the code.
- Add a README that explains what the app does and how to run it.
- Calm, friendly look: lots of white space, rounded cards, bottom navigation on mobile with four tabs: Home, Pockets, Ask AI, Insights.
- **Code does all calculations. AI only phrases explanations of numbers the code has already produced.**

**B2. Home**

- Show "Left to spend" for the month and a "Daily allowance" (left to spend divided by days left).
- Show four spending buckets (Live, Enjoy, Upgrade, Grow) with a configurable percentage split.
- Quick entry for expenses and income in plain words.

**B3. Pockets**

- Goal pockets of two types: Savings Goal (target and date; show progress, ETA and the monthly amount needed) and Budget Cap.
- A 7-day pause wishlist for purchases the user wants to cool off on.

**B4. Ask AI ("Ask Before You Buy")**

- "Can I afford it?" and "Worth it?" (price converted into hours of work). Code computes the verdicts; optional AI writes a short note. Limit to 15 AI notes a day; the user supplies their own Gemini key, stored only in the browser.

**B5. Insights and Settings**

- Monthly summary by bucket and a month-over-month comparison.
- Settings for income, bucket splits, theme (Light, Dark, System), Export CSV and Reset sample data.

**B6. Simplify for a self-contained build**

- Store data in browser localStorage, seeded with realistic sample data; no sign-in and no server.
- Move all financial arithmetic into a single file, `src/calc.ts`, and all AI prompts into `src/prompts/`.
- Remove everything not needed for that. Run the build and type check and list the files changed.

**B7. Quality fixes (one request each)**

- Fix dark mode contrast on inputs and sliders.
- Add a typed number box beside each slider, kept in sync.
- Add Privacy page content in plain language.
- End each request with: "Run the build and type check, list the files changed, and state the exact formulas used."
