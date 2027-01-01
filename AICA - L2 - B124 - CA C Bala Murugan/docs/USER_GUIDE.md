# User guide: NSE Market Analysis

This guide explains how to start the app, get data, use each page and read the figures.

> **For education only.** The dashboard shows analysis, not investment advice or recommendations. Figures describe the past and do not predict what comes next.

## Contents

1. [Starting the app](#1-starting-the-app)
2. [First use: choosing the data folder](#2-first-use-choosing-the-data-folder)
3. [Finding your way around](#3-finding-your-way-around)
4. [Downloading and saving data](#4-downloading-and-saving-data)
5. [All indices](#5-all-indices)
6. [Sector rotation](#6-sector-rotation)
7. [Breadth and strength](#7-breadth-and-strength)
8. [Companies](#8-companies)
9. [Technical chart](#9-technical-chart)
10. [Fundamentals](#10-fundamentals)
11. [Scorecard](#11-scorecard)
12. [Backtest](#12-backtest)
13. [How the figures are worked out](#13-how-the-figures-are-worked-out)
14. [Building the Windows app](#14-building-the-windows-app)
15. [Common problems](#15-common-problems)
16. [Limits to keep in mind](#16-limits-to-keep-in-mind)
17. [What each project file does](#17-what-each-project-file-does)

---

## 1. Starting the app

### With the Windows app (no Python needed)

1. Download `NSE-Market-Analysis.exe` from the [Releases page](https://github.com/cabalamurugan/nse-market-analysis/releases/latest) to any folder on a 64-bit Windows 10 or 11 computer. While the repository is private, you need to be signed in to GitHub and invited to it.
2. Double-click it. A black window opens, then the dashboard opens in your browser. The first start can take a minute or more.
3. Keep the black window open while you use the dashboard. Close it to stop.

The app is not digitally signed, so Windows may show "Windows protected your PC". If you received the file from someone you trust, click **More info**, then **Run anyway**.

You can also [build the app yourself](#14-building-the-windows-app).

### From the source code

You need Python. The app was built and tested with Python 3.13 on Windows 11. In the project folder, install the packages once:

```powershell
python -m pip install -r requirements.txt
```

Start the dashboard:

```powershell
python -m streamlit run app.py
```

Then open http://localhost:8501. To stop, press **Ctrl+C** in the PowerShell window.

---

## 2. First use: choosing the data folder

The app keeps NSE's files on your computer, so a day is downloaded only once. If it has no data yet, it opens on this page.

![Data folder page](images/data-folder.png)

1. Type a full path such as `D:\NSE data`, or click **Browse**.
2. Choose how the folder should start:

   | Choice | When it appears |
   |---|---|
   | Use the data that came with the app | In the Windows app, on first use |
   | Copy the sessions I have now | When you already have data and are moving to a new folder |
   | Get the last month from NSE | Always. Takes a few minutes and needs internet |

3. Click **Use this folder**.

Good to know:

- If the folder already holds NSE data from this app, the app uses it as it is.
- If the folder holds other files, the app makes its own `NSE data` folder inside it.
- Allow about 100 MB for a year of data.

**To change the folder later**, open **Download data** in the sidebar and click **Change data folder**. The old folder is left as it is.

---

## 3. Finding your way around

**Top bar.** Shows the main indices and the date of the figures. All figures are end-of-day, not live.

**Sidebar.** These choices apply to every page:

| Control | What it does |
|---|---|
| Pages | Opens one of the eight pages. Backtest appears once you have 60 continuous sessions |
| Trading date | The day to analyse. Trading holidays are marked in red |
| Index | The group of companies to show, such as Nifty 50 |
| Include trend analysis | Switches trend figures on or off. Tick the ones you want: averages, Supertrend, MACD, ADX |
| Download data | Gets more days from NSE, saves a CSV file, or changes the data folder |

When you hide the sidebar, a strip of icons stays so you can still switch pages.

If you choose a date from the last 31 days that is not stored, the app gets it from NSE by itself. For older dates, use **Download data**.

**On each page:**

- Filters are in one row at the top, and the coloured cards below them summarise the page. The text under each figure says what it means.
- **About this page** and **Notes** open a short explanation, including what to be careful about.

**Colours:**

| Colour | Meaning |
|---|---|
| Green | Price rose, oversold, or support |
| Red | Price fell, overbought, or resistance |
| Green and orange (Scorecard) | Condition met, and condition not met |

Overbought is red and oversold is green throughout. The colours label the reading and do not suggest any action.

---

## 4. Downloading and saving data

![Download data panel](images/download-data.png)

Open **Download data** in the sidebar.

### To get more days from NSE

1. Choose **From** and **To**. Dates go back to 1 January 2020.
2. If any weekdays are missing, the panel says how many and about how long they will take.
3. Click **Get missing days from NSE**.

One download can cover at most 31 days. For a longer history, work backwards a month at a time from your earliest stored date, so that there is no gap.

**Why gaps matter:** averages, RSI and similar figures need continuous sessions. If the dates you choose are not next to your stored data, the app treats them as a separate stretch. To view it, set the trading date to one of those days.

Today's report normally comes out in the evening.

### To save a file for Excel

1. Choose the dates.
2. Under **Data to save**, choose the companies in the selected index, all indices, or all NSE companies.
3. Click **Save to this computer**. The file is a CSV, which opens in Excel.

### From the command line

This downloads whatever is missing from the last 31 days. It is safe to stop and run again:

```powershell
python update_data.py
```

Add `--wait` to make it wait and carry on if NSE refuses a request.

---

## 5. All indices

![All indices page](images/all-indices.png)

Shows every index NSE reported for the date.

| Filter | Choices |
|---|---|
| View | Tiles or Complete list |
| Period | Daily, Weekly (last 7 days), Monthly (last month) or Custom dates. All but Custom dates end on the trading date |
| % movement | Highest first or Lowest first |
| Groups | Broad market, Sector and others. The page opens with the first two |

**Reading a tile:** the top shows the close, the % change and a line of recent closes. The slider shows where the close sat between the day's low and high. Below it are open, low, high, close, P/E, P/B, dividend yield and RSI.

**Complete list** gives the same figures in a table. Click a heading to sort, or **Download this list** to save it. For periods longer than a day, a day-by-day table for one index appears underneath.

**Why some figures are missing:** for some indices NSE publishes only the closing value, or no valuation figures. Tiles say so, and lists show `n/a`.

---

## 6. Sector rotation

![Sector rotation page](images/sector-rotation.png)

Compares each index with the NIFTY 50 and places it in one of four areas:

| Area | Strength against the NIFTY 50 | Direction of that strength |
|---|---|---|
| Leading | Above its recent average | Growing |
| Weakening | Above its recent average | Fading |
| Lagging | Below its recent average | Fading |
| Improving | Below its recent average | Growing |

- **Group** picks the kind of index to compare.
- **Choose indices** adds or removes indices. The 12 furthest from the average are shown first.
- **Show the path** draws how each index moved to its present place.

An index can be Leading while its own price falls, if the NIFTY 50 fell more. An index close to the centre can change area on a very small move. The map needs 15 continuous sessions.

---

## 7. Breadth and strength

![Breadth and strength page](images/breadth.png)

**Breadth** counts how many companies took part in a move. An index can rise because of a few large companies while most others fall.

- **Advances** and **Declines**: companies that closed higher and lower.
- **Above average** cards and chart: the share of companies priced above their own 10-day and 20-day averages. With 200 sessions stored, 50-day and 200-day averages are used.

**Relative strength** shows each company's return over the chosen period, and how far it was ahead of or behind the index, the NIFTY 50 and the middle company of its industry. Differences are in percentage points: a 5% return against an index return of 3% is +2.

---

## 8. Companies

![Companies page](images/companies.png)

Shows every company in the index chosen in the sidebar.

| Filter | Choices |
|---|---|
| View | Tiles or Complete list |
| Period | Daily, Weekly, Monthly or Custom dates |
| % movement | Highest first or Lowest first |
| Show | All companies, Overbought (RSI) or Oversold (RSI) |
| Movement up to | Closing price, or Last traded price |

**Closing price or last traded price?** NSE's official close is an average price over the end of the session, so it can differ a little from the very last trade.

**Reading a tile:**

| Part | Meaning |
|---|---|
| Open, Low, High, Close | The day's prices. For longer periods: first open, lowest low, highest high, last close |
| Volume | Shares traded, and how that compares with the 20-day average |
| Delivery | Shares that changed hands for keeps instead of being bought and sold the same day |
| Support, Resistance | Nearest earlier turning points below and above the price |
| RSI, Stochastic | Momentum readings, coloured if overbought or oversold |
| Trend | The trend figures ticked in the sidebar |

If a tile warns of an **unusual price jump**, look for a split, demerger or new listing before relying on its indicators.

Large indices are shown 60 tiles at a time; use the page number on the right.

![Companies as a complete list](images/companies-list.png)

**Complete list** shows all companies in one table that you can sort and download. For longer periods it adds a day-by-day table for one company.

---

## 9. Technical chart

![Technical chart page](images/technical-chart.png)

Shows one company or index. Each candle is one session: the thick part runs from open to close, and the thin line from low to high. Green closed above its open, and red closed below.

- **Chart of**: Company or Index.
- **Period**: all stored days, or the last 3 months, 6 months or year once enough is stored.
- **Lines and panels**: adds support and resistance, pivot points, Bollinger Bands, and panels such as Volume, RSI, Stochastic, Rate of change, OBV, ATR and Delivery %.
- Averages, Supertrend, MACD and ADX follow the trend ticks in the sidebar.

The section under the chart explains each line that is switched on.

If there is no earlier turning point on one side of the price, the Support or Resistance card shows the lowest or highest stored price instead, and says so.

---

## 10. Fundamentals

![Fundamentals page](images/fundamentals.png)

The cards at the top are for the index as a whole. Each also says how the figure compares with the stored sessions.

| Figure | Meaning |
|---|---|
| P/E | Price paid for each ₹1 of yearly profit |
| P/B | Price paid for each ₹1 of net assets |
| Dividend yield | Yearly dividends as a share of price |
| Implied return on equity | P/B divided by P/E: yearly profit as a share of net assets |

The three tabs are:

- **Company comparison**: market value, P/E, the industry's middle P/E, implied EPS, dividends and yield for each company. Columns that need a longer history are left out until you have it.
- **Index history**: how the index's P/E, P/B or dividend yield has moved.
- **Company detail**: P/E over time, plus dividends, splits, bonuses and board meetings from NSE notices.

NSE's free files do not contain full financial statements, so debt, margins, ROCE and cash flow are not shown. P/E is blank for companies without positive earnings.

---

## 11. Scorecard

![Scorecard page](images/scorecard.png)

Lists plain yes-or-no facts about a company, with the reading behind each. Conditions that no company has enough history for are left out, and the count changes with the trend ticks in the sidebar.

| Group | Conditions |
|---|---|
| Trend | Price above its 10, 20, 50 and 200-day averages; MACD above its 9-day line; ADX of 25 or more |
| Momentum | RSI of 50 or more; price higher than 12 sessions ago; return above the index |
| Participation | Volume above its 20-day average; delivery % above its 20-day average |
| Fundamental | P/E below its industry's middle value; P/E below its own 1-year middle value; implied EPS higher than a year ago; dividend in the last 12 months |

- **Individual company** shows one company with an explanation of each condition.
- **Complete list** shows every company. Choose whether cells show **Readings** or **Met or not met**, and filter by industry.

**The count is not a rating.** Every condition counts the same, whatever its importance, and more conditions met does not mean a better company.

---

## 12. Backtest

![Backtest page](images/backtest.png)

Applies a fixed rule to past prices and compares it with simply holding the share. The page appears once you have 60 continuous sessions.

| Rule: invested while | In the market when |
|---|---|
| Price above its moving average | The close is above the average of the length you choose |
| MACD above its 9-day line | The MACD line is above its 9-day line. Needs 74 sessions |
| Supertrend rising | The Supertrend line is below the price |
| RSI recovering from 30 to 50 | From when RSI falls to 30 until it reaches 50 |

- The rule is checked at each close and acted on at the next day's open.
- **Cost of each trade** is charged on every entry and exit. It stands for brokerage, taxes and price slippage.
- **Largest fall** is the biggest drop from a high point to the next low.
- Dividends and interest on cash are not included.

One company over a short period proves little, and a rule that worked in the past may not work again.

---

## 13. How the figures are worked out

| Figure | Method | Sessions needed |
|---|---|---|
| Moving averages | Simple average of the last 10, 20, 50 or 200 closes | 10, 20, 50, 200 |
| Supertrend | 10-session ATR, multiplied by 3 | 11 |
| RSI | 14 sessions, Wilder's method. Overbought at 70 or more, oversold at 30 or less | 15 |
| Support and resistance | Earlier swing highs and lows; levels within 1.5% of each other are merged | 15 |
| Rate of change | % change over 12 sessions | 13 |
| ATR | 14 sessions, Wilder's method | 14 |
| Stochastic | 14 sessions, smoothed over 3. Overbought at 80 or more, oversold at 20 or less | 18 |
| Bollinger Bands | 20-day average, plus and minus 2 standard deviations | 20 |
| ADX | 14 sessions. 25 or more is commonly read as a clear trend | 28 |
| MACD | 12-day less 26-day exponential average, with a 9-day line | 34 |
| Pivot points | Classic method, from the last session's high, low and close | 1 |
| Sector strength | Index ÷ NIFTY 50, against its own 10-session average. Momentum is the change over 5 sessions | 15 |
| Implied EPS | Closing price ÷ P/E | Weekly P/E file |

With 80 or more sessions, sector strength uses a 50-session average and momentum uses 10 sessions.

**Adjustments:** prices and volumes are adjusted for splits and bonuses. They are not adjusted for dividends, rights issues or demergers.

Readings can differ slightly from other charting sites, because RSI, ADX and similar figures depend on how much earlier history is used.

---

## 14. Building the Windows app

This makes one `.exe` that runs without Python. You need Windows, Python, the packages in `requirements.txt`, and PyInstaller:

```powershell
python -m pip install pyinstaller==6.22.3
```

The build packs in the contents of the project's `data` folder as starter data, and stops with an error if that folder is missing. After a fresh download of this repository, get the data first:

```powershell
python update_data.py
```

Then build:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_app.ps1
```

The result is `dist\NSE Market Analysis.exe`, about 80 MB with 62 sessions of data. Each extra month of starter data adds about 4 MB. To keep the file small, `build_app.spec` leaves out library parts the app does not use; if you add features, open every page of the new build to check that nothing is missing.

Give `dist\Read me first.txt` to people along with it, and update the dates in that file if your starter data covers a different period.

The `.exe` contains NSE data. Check NSE's terms before passing it on. It does not update itself, so build it again after changing the code.

---

## 15. Common problems

| What you see | What to do |
|---|---|
| "Windows protected your PC" | The app is unsigned. If you trust the source, click **More info**, then **Run anyway** |
| The browser does not open | Open the address shown in the black window |
| The dashboard stops responding | Check that the black window, or PowerShell, is still open. Start the app again if not |
| Figures show `n/a` | There is not enough history, or NSE does not publish the figure. See [section 13](#13-how-the-figures-are-worked-out) |
| Backtest is missing from the sidebar | It needs 60 continuous sessions. Download more days |
| "NSE downloads are paused until…" | NSE refused a request, so the app waits an hour. Stored days still work |
| "NSE has not published today's report yet" | Try again in the evening |
| "NSE's server did not respond" | Check the internet connection and try again in a few minutes. Days already fetched are saved |
| A date is not stored | Get it with **Download data** |
| "The data folder … cannot be found" | Connect the drive it is on, or choose another folder |
| "Choose 31 days or fewer" | Shorten the range and download one month at a time |
| `File does not exist: app.py` | PowerShell is in another folder. Use `cd` to go to the project folder first |

---

## 16. Limits to keep in mind

- **End-of-day only.** There are no live prices.
- **Today's company lists.** Past dates use the companies in the index today, not those in it at the time.
- **Short histories say little.** A level that looks high over three months may be ordinary over several years.
- **Free data only.** Full financial statements are not available.
- **Notices may be incomplete.** Dividends, splits and board meetings cover only the periods you have downloaded.

---

## 17. What each project file does

| File | Purpose |
|---|---|
| `app.py` | Starts the dashboard; sidebar and download panel |
| `views.py` | The eight pages |
| `ui.py` | Colours, tiles, cards and charts |
| `analysis.py` | Snapshots, breadth, rotation, scorecard and backtest |
| `indicators.py` | Technical indicators |
| `fundamentals.py` | Valuation, implied EPS and dividends |
| `indices.py` | Index groups and company list names |
| `nse_data.py` | Downloads, reads and stores NSE files |
| `update_data.py` | Gets missing days; also runs from the command line |
| `data_folder.py` | The data folder page |
| `launcher.py`, `build_app.spec`, `build_app.ps1`, `app.ico` | Make the Windows app |
| `.streamlit/config.toml` | Theme and server settings |
