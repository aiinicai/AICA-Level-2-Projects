# LifeWallet: Test Notes

Developed by CA Anagha U Bhagath

Testing was done by the author on the running application and in preview sessions. It was not a formal automated test suite.

| Area | What was checked | Result |
|---|---|---|
| Build and types | Production build and TypeScript type check (`tsc --noEmit`) after every change | Passed with zero errors |
| Clean install | Source package installed on a fresh machine with `npm install --legacy-peer-deps`, then type check, production build and local dev server | All passed; dev server served the app |
| Left to spend | Hand calculation against the screen (1,32,500 − 43,730 = 88,770) | Matches |
| Daily allowance | 88,770 ÷ 22 = 4,035 (rounded) | Matches |
| Bucket totals | 27,950 + 780 + 0 + 15,000 = 43,730 | Matches total spent |
| Dark mode | Input and slider contrast on the settings screen | Fixed after a screenshot showed unreadable text |
| Month comparison | Percent change and insight wording agree | Edge cases corrected |
| Sliders | Exact percentages can be set by typing | Typed box added beside each slider |
| Privacy | Opening page, Settings and Privacy page wording consistent | Checked |

## Known limitations

- Data is per browser and per device, with no sync.
- Every entry is typed; there is no bank connection or SMS reading.
- AI wording can sound off even when the numbers it quotes are right.
- A plain `npm install` fails on a peer-dependency conflict between two build tools; use `npm install --legacy-peer-deps`.
