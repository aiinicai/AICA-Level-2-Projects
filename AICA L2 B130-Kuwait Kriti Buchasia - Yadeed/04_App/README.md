# Yadeed (يديد)

A phone app demo for recycling old clothes and books in Kuwait. "Yadeed" means "new" in Gulf dialect.

## The problem
Homes hold clothes and books nobody uses. Giving them away takes effort, and people rarely learn what happened to them.

## What the app does
**Home side:** create a profile, enter clothes by kg and books by number, book a free pickup, track it, earn points, choose vouchers or gifts, claim used books, see impact and a certificate.

**Team side:** send the driver, enter the real weight, then decide how each load is split: donated or reused, raw material for industry, or recycled.

English and Arabic, with a right-to-left layout.

## Rules used
| Item | Points |
|---|---|
| Clothes, shoes and bags | 20 per kg |
| Sheets and towels | 10 per kg |
| Books | 5 each |

- 200 points is about 1 KD in vouchers
- Smallest pickup: 3 kg, or 6 books
- First pickup bonus: 50 points
- Level bonus: 5% from 20 kg, 10% from 60 kg, 15% from 150 kg
- CO2 estimate: reused clothes only, 4 garments per kg (assumption) x 3 kg CO2 per garment (EuRIC study, Europe)

## How it is built
One page of HTML, CSS and JavaScript with no framework and no server. Data stays in the visitor's own browser. A manifest and a service worker let phones install it and open it offline.

## Limits
This is a demo. It takes no real orders, and the reward partners are samples. A live service would need a server, SMS verification, signed partners and the right Kuwait licence.

## Credits
Designed and coded with Claude, an AI assistant by Anthropic, from the project owner's idea and decisions. Icons: Lucide (ISC). Font: Alexandria (SIL OFL 1.1).
