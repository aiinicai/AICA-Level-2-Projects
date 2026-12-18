# Dues Desk - Proprietor Dues and Compliance Tracker

A mobile-friendly web app that lets a small-business proprietor in India keep all business and household dues in one place: GST, TDS, advance tax, PF/ESIC, insurance premiums, car and bike renewals, Raipur property tax, school fees, electricity, WiFi and other bills.

## Features
- Today screen: overdue, due in 7 days, and amount payable this month
- One-tap setup of standard GST / TDS / PF / tax dates, plus insurance, vehicle, property tax and household bills
- Mark Paid rolls repeating dues to the next date and keeps a payment history
- Upload an Excel/CSV list of dues, or bill photos (photo reading needs Claude access), review, then add
- Download a calendar file (.ics) with repeat rules and alerts for the phone calendar
- Copy a text summary for WhatsApp
- Works offline after first load. Data stays in the browser (localStorage)

## How to run
Open index.html in any browser (Chrome on Android recommended) and use Add to Home screen. No build step. Excel import loads SheetJS from a CDN, so it needs internet the first time.

## Files
- index.html - the app
- import.js - Excel and photo import
- sample-files/ - sample Excel files and fictional bill photos to try the import

## Notes
Standard statutory dates are the usual ones and can change by notification or filing scheme; confirm with your CA. The app is a reminder tool only: it does not file returns or make payments.
