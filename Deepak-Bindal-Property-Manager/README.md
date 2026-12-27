# Property Manager

**AICA Level 2 project by Deepak Bindal**

| | |
|---|---|
| **Name** | Deepak Bindal |
| **Batch** | 130 |
| **Membership number** | 100443 |
| **Location** | Kuwait |

A rental property management app for a landlord with several buildings. It tracks every floor and unit, the tenants, the rental agreements, monthly rent collection, dues, vacancies, inquiries and expenses, in English and Arabic.

![Overview screen](screenshots/01-overview.png)

## The problem

A landlord with four properties, each with many floors and units, needs one place to answer a few questions every day:

- How many units are rented and how many are vacant?
- What is the average rent?
- How much rent was collected this month, and how much is still due, from whom?
- Which agreements are about to end?
- Who has asked about a unit, and which vacant unit fits them?

## What the app does

| Section | What you can do |
|---|---|
| Overview | See occupancy, vacant units, average rent, this month's collection and total dues. A stacking plan draws each building floor by floor, coloured by unit status. |
| Properties & units | List every unit by floor with its tenant, rent, agreement end date and balance. Add whole floors of units in one step. |
| Tenants & agreements | Create, edit, renew or end a rental agreement. Each agreement has a statement of rent charged and payments received. |
| Rent & dues | Monthly rent roll, list of tenants who owe with days late, and the payments log. Export any of them to CSV. |
| Inquiries | Log each inquiry, see which vacant units fit it, and convert it into an agreement. |
| Expenses | Record costs per property and compare rent received, expenses and net income. |

Other features:

- English and Arabic, with a right-to-left layout in Arabic
- A numbered, bilingual receipt for every payment, ready to print
- Alerts for overdue rent and for agreements ending within 60 days
- Light and dark themes
- A backup download of all records

## How to run it

1. Download `property-manager.html`.
2. Open it in any modern browser (Chrome, Edge, Safari or Firefox).

Nothing needs to be installed and there is no server. The app opens with a sample portfolio so every screen has something to show. Press **Clear sample data** to start entering your own.

## Demo video and presentation

- Video walkthrough: https://drive.google.com/file/d/1uPaJxzPSugqzlywKkQXoJcMoSiMGSttk/view
- Slides: [`presentation/Property-manager-overview.pptx`](presentation/Property-manager-overview.pptx)

## How rent and dues are calculated

- Rent is charged once a month, on the agreement's start date and on the same day of each following month, until the tenant moves out.
- A payment settles the oldest unpaid month first.
- A tenant's balance is the rent charged to date less the payments received.
- Occupancy is the number of units with a current agreement divided by all units.
- Average rent is the mean monthly rent of the rented units.

## How it was built

The app was built with **Claude (Anthropic)** from a plain-language description of what was needed. Claude asked clarifying questions (who will use it, how rent is paid, which extras to include), then wrote and tested the app.

- Plain HTML, CSS and JavaScript. No framework and no build step.
- `src/logic.js` holds the rent, dues and occupancy calculations as pure functions.
- `src/i18n.js` holds every label in English and Arabic.
- `src/app.js` draws the screens and forms.

## Folder contents

```
Deepak-Bindal-Property-Manager/
├── README.md
├── property-manager.html      The whole app in one file. Open this one.
├── presentation/              The project slides
├── screenshots/               Screens used in this README
└── src/                       The same app as separate source files
```

`property-manager.html` is the `src` files combined into one, with the sample data included and saving switched to the browser's own storage.

## Data and privacy

- All names, phone numbers and amounts in the sample data are invented.
- The standalone file keeps its data in the browser it is opened in, on that device only. It sends nothing anywhere.
- Clearing the browser's site data erases the records, so download a backup from Preferences from time to time.

## Limitations

- Rent is monthly only. Quarterly and yearly rent cycles are not supported.
- A backup can be downloaded, but there is no button yet to load one back in.
- The standalone file is for one person on one device. It does not sync between devices.

## Screens

| | |
|---|---|
| ![Properties and units](screenshots/02-properties-and-units.png) | ![Rent and dues](screenshots/03-rent-and-dues.png) |
| ![Inquiries](screenshots/04-inquiries.png) | ![Expenses](screenshots/05-expenses.png) |
| ![Arabic view](screenshots/06-arabic-view.png) | ![Receipt](screenshots/07-receipt.png) |
