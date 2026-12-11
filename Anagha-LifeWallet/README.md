# LifeWallet

**ICAI AICA Level 2 Capstone Project** | CA Anagha U Bhagath | Anagha & Co., Chartered Accountants, Bengaluru

**Live application:** https://lifewallet.ai.studio (press *Begin*; no sign-up needed)

## In one line

A personal money app that tells you, every day, how much you can safely spend. Income, spending and savings goals are sorted into four buckets: Live, Enjoy, Upgrade and Grow.

## The core rule

Code does all the arithmetic. AI only phrases the result. Every figure on screen (money left, days left, daily allowance, bucket spend, pocket progress) comes from deterministic code in `calc.ts`. The optional AI notes can reword those figures but never calculate them.

## How AI was used

- **AI as developer:** the app was specified in plain language and built with AI coding agents in Google AI Studio (React + TypeScript + Tailwind).
- **AI inside the app:** five prompts (Can I afford it?, Worth it?, Insight, Entry parser, Pocket plan) with figures supplied by code. The prompts are in `02_Prompts`.
- **Privacy:** data stays in the browser (localStorage); there is no sign-in and no server-side storage.

## Folder guide

| Folder | Contents |
|---|---|
| `01_Project_Summary` | Project summary document (Word and PDF) |
| `02_Prompts` | The five in-app AI prompts and the consolidated build brief |
| `03_Examples` | Worked example with expected results, and screenshots |
| `04_Executables` | Live-app shortcut, how to run, and the complete source code (zip) |
| `05_Supporting_Documents` | Test notes |

## Run it locally

Unzip `04_Executables/LifeWallet_Source.zip`, then in that folder (Node 20+):

```
npm install --legacy-peer-deps
npm run dev
```

Details are in `04_Executables/How_to_Run.txt`.

## Declaration

Designed, specified and tested by CA Anagha U Bhagath. Code generated with AI coding agents from her requirements, as taught in AICA Level 2. All sample data is synthetic.
