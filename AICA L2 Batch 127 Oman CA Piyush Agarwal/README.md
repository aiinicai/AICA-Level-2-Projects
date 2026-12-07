# Truck Booking Notifier

**AICA Level 2 Capstone Project (Module C) · CA Piyush Agarwal · Batch 127, Oman**

A small web app that tells each salesperson, straight away, when a truck has been booked for their customer's Delivery Order (DO).

## Capstone submission details

| Item | Detail |
|---|---|
| Participant | CA Piyush Agarwal |
| Course | AI for Chartered Accountants – Level 2 (AICA-Level-2) |
| Batch | Batch 127, Oman |
| Submission | Module C – Individual Capstone Project |
| Project | Truck Booking Notifier (Stage 1: working prototype) |
| Technology | Python 3, Flask, SQLite, HTML/CSS. No external API, no API key and no paid service |
| Presentation | [docs/Capstone Presentation.pdf](docs/Capstone%20Presentation.pdf) (PowerPoint copy with speaker notes: [docs/Capstone Presentation.pptx](docs/Capstone%20Presentation.pptx)) |
| Design document | [docs/Capstone Design Document.docx](docs/Capstone%20Design%20Document.docx) |
| Demo video | *Link to be added after recording (also submitted through the ICAI Google Form)* |
| How to run | Double-click `Start App.bat` (Windows). See [Quickest start](#quickest-start-windows-double-click) |

## The problem

When logistics books a truck or trailer against a DO, the salesperson often finds out only when the truck arrives or the customer calls. That leaves no time to prepare the customer.

There is also a quieter cost. Without a route view, DOs for different routes can end up on the same truck, and the driver works out the stop order alone. That means extra kilometres, extra fuel and a slower turnaround for the truck.

## The objective and the solution

**One entry by logistics, and the right salesperson is told immediately.**

With this app, logistics enters the booking once. The app pulls the DO, invoice and customer details. It then creates a separate email for the salesperson of each DO, with the truck, driver and expected arrival details, so every customer can be prepared for the delivery.

The app also supports route-aware planning. It suggests DOs on the same route as the pickup warehouse, nearest first, warns when routes are mixed, and gives every booking a one-click Google Maps route in that stop order. Planning one route per truck means fewer kilometres and less fuel per delivery (a cost saving) and a shorter round trip, so the truck is back sooner for its next load (a turnaround saving). These benefits will be measured in a pilot before any figures are claimed.

## Features

- **Login button.** One click enters the app (no password in stage 1). The booking, history and email pages send you back to Home if you have not clicked Login.
- **Pickup warehouse.** You must choose one of three warehouses: Muscat, Sohar or Salalah.
- **Suggested DOs on the same route.** Once you choose a warehouse, the app lists open DOs in that warehouse's corridor (North, Central or South), nearest first, each with an **Add** button.
- **Several DOs per trailer.** Add DOs from the suggestions or type a DO number. Each DO is looked up and shown with its invoice, customer, city, material, quantity and salesperson.
- **DO checks:**
  - an unknown DO number shows an error;
  - a DO that is already on a saved booking is blocked, and the error names that booking (for example `TB-0002`);
  - the same DO cannot be added twice to one booking;
  - if the DOs are in more than one corridor, you see a warning but can still save the booking.
- **Transport details.** Transporter, truck number, trailer number (optional), driver name, phone and licence, and expected arrival date. Each field is checked on the server and any error appears next to it.
- **One email per DO.** Each email goes only to that DO's salesperson. Other DOs on the same trailer are listed by DO number only, so customer details are never shared between salespeople.
- **Preview mode.** Emails are saved as HTML files in the app's own data folder (see [Where the app keeps its demo data](#where-the-app-keeps-its-demo-data)) and can be opened in the app. No email is ever sent.
- **View Route.** A plain Google Maps directions link. The route starts at the warehouse city and then visits each delivery city, nearest first. There is no API key and no embedded map.
- **Confirmation page.** Shows the booking reference (`TB-0003`), the transport details, the DOs, the email status of each DO, links to the email previews, and the route.
- **Bookings History.** Lists bookings newest first, with the date and time each booking was made (*Booked on*). You can filter by customer or salesperson, open the emails and the route, and retry any email that failed.

## AICA Level 2 learnings applied

| AICA Level 2 module | How it is applied in this project |
|---|---|
| **Module 1:** AI Agents, concepts and prompt engineering | The requirements were written as a structured design document, ending in one self-contained build prompt (section 10 of the design document in `docs/`). An AI agent then built the app from that prompt. |
| **Module 2:** Claude agentic workspaces, connectors, data confidentiality and governance | The app, tests and documents were built with Claude Code, the agentic coding tool in the Claude desktop app. Only fictitious data was ever shared with the AI. Company-identifying details were removed before publishing. |
| **Module 6:** Python fundamentals | A Python 3 application with a virtual environment, `requirements.txt`, modules and functions, CSV and SQLite data handling, 59 automated `pytest` tests, and a double-click Windows launcher. |
| **Module 7:** Full-stack web app development and local hosting | An HTML/CSS front end, a Flask back end and an SQLite database, hosted locally at http://localhost:5000. |
| **Module 9:** AI-driven workflow automation | It automates the hand-off from logistics to sales: a single booking entry creates a separate notification for each DO's salesperson. |
| **Module 10:** Agentic AI | The AI agent planned the work, wrote the code, ran the tests, fixed the failures and checked the app in a browser. I reviewed every step and change. |

## How AI was used

| Stage | AI tool | My role |
|---|---|---|
| Problem and design | Claude | I defined the business problem and approved the design decisions (the duplicate rule, preview-only email, the login button, pickup warehouses, several DOs per trailer, private emails). |
| Build | Claude Code | I reviewed the app, the data model and the email wording. |
| Testing | Claude Code with `pytest` | I checked the test scenarios against the business rules. All 59 tests pass. |
| Improvements | Claude Code | I asked for, and checked, each change: 50 sample DOs, a fresh start on every launch, booking dates in history, and a double-click start. |
| Presentation | Claude Code, with screenshots of the real app | I reviewed the message and every slide. |

**Principle followed: AI drafts, I decide.** Every business rule, the wording of the emails and what is made public were checked and decided by me.

## Data confidentiality

As the AICA guidelines require, no confidential, personal, client-related or sensitive information was entered into any AI tool or included in this project.

- All DOs, customers, salespeople, drivers and phone numbers are **fictitious**.
- Emails use the reserved `example.com` domain, so nothing can reach a real person.
- The warehouse names are generic (Muscat, Sohar and Salalah Warehouse). No company site names are used.
- No passwords, API keys or tokens are stored anywhere in the project.

## Folder structure

```
AICA L2 Batch 127 Oman CA Piyush Agarwal/
├── Start App.bat              Double-click to start the app on Windows
├── bootstrap.py               One-time environment setup when started by double-click
├── app.py                     Flask app, routes and startup (routes stay thin)
├── config.py                  Secret key, database and outbox paths, warehouse list
├── database.py                SQLite connection, table creation, first-start mock data load
├── requirements.txt           Flask and pytest only
├── services/
│   ├── do_lookup.py           The only module that reads DO data (SAP swap point in stage 2)
│   ├── route_service.py       Corridors, nearest-first suggestions, Google Maps link
│   ├── booking_service.py     Validation, duplicate rule, one-transaction save, history
│   ├── email_service.py       Builds one HTML email per DO and saves it (preview mode)
│   └── formatting.py          Booking reference and date display helpers
├── templates/                 Home, booking, confirmation, history, 404, email/booking_email.html
├── static/style.css           Simple, clean, responsive styling
├── data/
│   ├── mock_delivery_orders.csv    50 fictitious DOs
│   ├── mock_corridors.csv          10 cities, corridor and illustrative distances
│   └── mock_existing_bookings.csv  TB-0001 and TB-0002 (3 DOs) for the duplicate and history demos
├── outbox/                    Holds only the committed sample email (live emails are saved outside the project)
│   └── sample/                One committed sample email for reviewers
├── tests/
│   ├── conftest.py            Temporary database and outbox for every test
│   └── test_booking.py        Automated tests
├── docs/                      Design document, design notes, capstone presentation (PDF and PPTX), architecture picture
├── .gitignore
└── LICENSE                    MIT
```

![Architecture](docs/architecture.svg)

## Quickest start (Windows): double-click

**Recommended for evaluators.** You need Windows with Python 3.10 or later installed (from python.org). Nothing else needs to be installed by hand.

Double-click **`Start App.bat`** in this project folder. Running `python app.py` from a command prompt in this folder does the same, on Windows, macOS or Linux.

- **First time:** the app creates its own environment in `C:\Users\<you>\.truck-booking-notifier\venv` and installs Flask. This needs internet access, takes under a minute, and happens only once. Because the environment is kept in that short folder, it works wherever this project folder is saved, even in a long folder path.
- **Windows security prompt:** because the file was downloaded from the internet, Windows may show *"Windows protected your PC"* the first time. Click **More info**, then **Run anyway**.
- **Every time:** a console window opens with the message *Truck Booking Notifier is running*, and your browser opens at http://localhost:5000.
- **To stop the app,** close the console window. If the app is already running, double-clicking again just opens the browser.
- **Fresh start every time:** each start wipes all bookings and preview emails, then reloads the 50 sample DOs and the two sample bookings (TB-0001 and TB-0002). So closing and reopening the app always gives the same clean demo. To keep bookings between runs instead, set the environment variable `TBN_RESET_ON_START=0`.

### Where the app keeps its demo data

The demo database (`truck_booking.db`) and the preview emails are saved **outside the project folder**, in `C:\Users\<you>\.truck-booking-notifier\demo-data` (on macOS or Linux, `~/.truck-booking-notifier/demo-data`). The app also writes no Python cache folders. So running the app never adds files to the project folder, and the folder can be shared or uploaded exactly as it is. To use another location, set the environment variable `TBN_HOME`.

## Manual setup (three commands)

Only needed if you prefer to set things up yourself instead of double-clicking. You need Python 3.10 or later. Run these from this project folder.

The environment is created in a short folder in your home directory, not inside this project folder. This avoids Windows' 260-character path limit, which can break the setup when the project sits in a deep folder (for example after extracting a GitHub ZIP).

**Windows (PowerShell)**

```powershell
python -m venv "$env:USERPROFILE\.truck-booking-notifier\venv"
& "$env:USERPROFILE\.truck-booking-notifier\venv\Scripts\python.exe" -m pip install -r requirements.txt
& "$env:USERPROFILE\.truck-booking-notifier\venv\Scripts\python.exe" app.py
```

**macOS / Linux**

```bash
python3 -m venv ~/.truck-booking-notifier/venv
~/.truck-booking-notifier/venv/bin/python -m pip install -r requirements.txt
~/.truck-booking-notifier/venv/bin/python app.py
```

Then open **http://localhost:5000** in a browser. To stop the app, press `Ctrl+C`.

**Port 5000 must be free.** On a Mac, the AirPlay Receiver uses port 5000. Turn it off under System Settings → General → AirDrop & Handoff → AirPlay Receiver before starting the app.

On every start, the app creates `truck_booking.db` in its data folder and loads the three mock CSV files. It also builds the preview emails for the two existing bookings. You never need to delete anything by hand: the next start always begins from the clean sample data.

## Running the tests

Run this from the project folder, after the app has started once (or after the manual setup above):

```powershell
& "$env:USERPROFILE\.truck-booking-notifier\venv\Scripts\python.exe" -m pytest -v
```

(On macOS or Linux, use `~/.truck-booking-notifier/venv/bin/python -m pytest -v`.)

There are 59 automated tests, and all of them pass. Each test uses its own temporary database and outbox, so your demo data is never touched. The tests cover:

- a valid booking with a single DO;
- three DOs for three salespeople (three emails, each sent to the right person);
- two DOs for one salesperson (two separate emails);
- no customer details leaking between emails;
- unknown, duplicate and repeated DOs, including DOs already in the existing bookings file;
- a missing or invalid warehouse;
- the mixed-corridor warning;
- suggestions for each warehouse (correct corridor, nearest first, booked DOs left out);
- the route link order;
- each field rule (past date, phone with letters, truck number format, required fields);
- a blank trailer number shown as a dash;
- history order and filter;
- retrying a failed email;
- login redirects, the full flow through the web pages, HTML escaping, and safe outbox file names.

## Five-minute demo walkthrough

1. Open http://localhost:5000 and click **Login**.
2. **Choose Sohar Warehouse.** The Suggested DOs panel shows the open North corridor DOs, nearest first: the Sohar DOs (15 km), then Barka, Dubai and Abu Dhabi. `DO-2026-0019` is not in the list because it is already on `TB-0002`.
3. **Add three DOs for three salespeople.** Click **Add** for `DO-2026-0001` (Salesperson A), `DO-2026-0013` (Salesperson B) and `DO-2026-0016` (Salesperson D). They appear under *DOs on this trailer* with their invoice and customer details.
4. Click **View Route**. Google Maps opens in a new tab with Sohar as the start.
5. **Fill in the transport details.** Leave the trailer number blank to see the dash in the email. Pick an arrival date of today or later. Click **Submit Booking**.
6. The confirmation page shows **TB-0003** with three *Preview* emails. **Open each email.** Each one goes to a different salesperson, shows only that DO's customer and invoice, and lists the other two DOs by number only.
7. **Try a duplicate.** Click **New booking**, choose Sohar Warehouse and type `DO-2026-0019` in *Add a DO by number*. You get an error saying it is already on booking TB-0002, and the DO is not added.
8. **Try a mixed-corridor trailer.** Add `DO-2026-0007` (Barka, North) and `DO-2026-0002` (Salalah, South). A warning says the DOs are not on the same route. You can still submit.
9. Open **Bookings History**. The bookings are listed newest first. Type `Salesperson B` in the filter to narrow the list.

## Mock data

All names, companies, phone numbers and emails are made up. Emails use the reserved `example.com` domain, so nothing can reach a real person.

| Corridor | Cities | Pickup warehouse | DOs (open at first start) |
|---|---|---|---|
| North | Barka, Sohar, Dubai, Abu Dhabi | Sohar Warehouse | 19 (18 open) |
| Central | Muscat, Nizwa, Ibri, Sur | Muscat Warehouse | 17 (15 open) |
| South | Salalah, Duqm | Salalah Warehouse | 14 (14 open) |

There are 50 DOs (`DO-2026-0001` to `DO-2026-0050`). They are shared by four salespeople, A to D, with 12 or 13 DOs each. Every corridor has a group of three open DOs belonging to three different salespeople, and a pair of open DOs belonging to the same salesperson.

**The distances in `mock_corridors.csv` are rounded, illustrative figures for the demo. They are not surveyed road distances.**

## Stage 2 roadmap

- **SAP integration.** Replace the SQL in `services/do_lookup.py` with an SAP OData or RFC call, keeping the same function names. No other module reads DO data.
- **Real authentication.** Company sign-in with roles for logistics, sales and management.
- **Real email sending.** Add an SMTP (or Microsoft 365 / Gmail) branch inside `email_service.deliver()`, configured through environment variables. Statuses become *Sent* or *Failed*.
- **Optimised routes with Google Maps.** Use the Maps API with real route optimisation in place of the plain link in `services/route_service.py`: the best stop order, and the kilometres and estimated cost of each trip compared with sending the DOs separately.
- **Trailer load capacity.** Check weight and volume before more DOs are added.
- **Amendments.** Change the truck, driver or date on an existing booking, and notify the salespeople.
- **Arrival confirmation and delay alerts.** Confirm delivery, and send an automatic update when the expected date slips.
- **Hosting.** An internal server or approved cloud, with audit logging.

## Limitations (stage 1)

- **Mock data only.** All data comes from the CSV files, not from SAP.
- **Illustrative distances.** The distances are rounded demo figures, and the suggestion list is a simple nearest-first sort, not route optimisation.
- **Preview-only email.** Emails are saved as files in the app's data folder and are never sent.
- **Link-only route.** The route is a plain Google Maps link that the user clicks. The app makes no call to Google.
- **Demo login.** The Login button has no password and is not real security. Run the app on your own computer only.
- **No amendments.** A booking cannot be edited or cancelled in the app.

## Licence

MIT. See [LICENSE](LICENSE).
