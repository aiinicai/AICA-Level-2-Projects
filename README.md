# GST Calculator

Add GST to a price, or find the GST already included in it. Built with Next.js.

## Features

- Add or remove GST at every current rate, or a custom rate
- Bill with many items, firm name and GSTIN typed straight onto the receipt
- CGST + SGST or IGST, and the total in words
- Download the bill as a PDF, print it, or copy it as text
- The bill is saved in your browser

## Install as an app (PWA)

Installing and offline use work in the built app, not in `npm run dev`:

    npm run build
    npm start

Open http://localhost:3000 in Chrome or Edge and press **Install app**. To install on a phone,
put the app online first (see below), because phones need an `https` address.

## Run it on your computer

    npm install
    npm run dev

Then open http://localhost:3000

`npm test` checks the maths. `npm run build` checks that it is ready to deploy.

## Files

| File | What it does |
|---|---|
| `app/layout.js` | The outer HTML and page title |
| `app/page.js` | The home page |
| `app/Calculator.js` | The calculator (React component) |
| `app/Receipt.js` | The paper receipt |
| `app/globals.css` | How it looks |
| `lib/calc.js` | The GST maths |
| `lib/bill.js` | Bill totals and amount in words |
| `app/manifest.js`, `public/` | Makes it installable and work offline |
| `app/InstallApp.js` | The Install button |
| `lib/pdf.js` | Makes the PDF file |
| `test.js` | Checks the maths |

## Formulas

- Add GST: `GST = amount × rate / 100`
- Remove GST: `base = total × 100 / (100 + rate)`, `GST = total − base`
- Same state: GST is split equally into CGST and SGST. Other state: it is all IGST.

## Put it online with Vercel

1. Push the project to GitHub.
2. On vercel.com, import the repository.
3. Deploy.

> If Windows shows "An Application Control policy has blocked this file", that warning is expected:
> the app uses the WebAssembly compiler instead (set up by `scripts/setup-wasm.js`).
