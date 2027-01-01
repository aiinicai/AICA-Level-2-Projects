# Prompts used to build NSE Market Analysis

Part 1 has the prompts in the order they were given, in their original words. Part 2 combines them into one prompt for building a similar app from the start.

The app was built with Claude Code between 23 December 2026 and 1 January 2027.

---

## Part 1: The prompts as given

### A. Setting up (23 December 2026)

**1.** Connecting NSE data

> how to add mcp

> how to call a specific mcp

> nse mcp is added now. should the nse be opened in the browser

> confirm connection to nse mcp

### B. First version: Nifty 50 tiles (23 December 2026)

**2.** The first dashboard

> using nse mcp show the nifty 50 companies open, low, high, close, % of movement, volume and delivery of each company for the day in each tile a company. Give attractive tile design sorted with % of movement from last price. The date to be selected and based on the date it should refresh the dashboard.
> Use python for the same.

**3.** Starting the app (an error message was pasted)

> Error: Invalid value: File does not exist: app.py

### C. Growing it into a full project (1 January 2027)

**4.** Technical and fundamental analysis, all indices

> i want to showcase the technical analysis of the share market including fundamental analysis as a project.
> Recommend what are the technical analysis which can be included in the same and fundamental analysis as well.
> Now it is covering only the Nifty 50 companies. All the indexes in the NSE to be part of the same.

**5.** Trend switch and colour rules

> Trend - Option to include or remove should be there.
> Momentum - Overbought should be indicated in Red and oversold to be indicated as Green.
> Price levels - Support to be shown in green and resistance to be shown in red.
> Other technical analysis are ok.

**6.** Fundamentals, pages, wording and layout. Some lines here quote Claude's suggestions, with the reply after the dash.

> For fundamental analysis whatever is available in public, cover that alone.
>
> Sector rotation map - ok
> Company scorecard - ok
> Backtest - ok
> Earnings quality red flags - can be ignored.
>
> Wording: use "bullish", "neutral" and "bearish" rather than "buy" or "sell", with an educational-use note. Public buy/sell calls can fall under SEBI's research analyst rules. - Not to use any signal. This is to show case only the analysis.
>
> Shall I start by adding all NSE indices with the core technical charts? - yes
>
> use a professional catchy layout with sidebar, top bar.
>
> should it require historical data mcp as well

**7.** Limiting the download

> Download only 1 month data and not more than that considering the volume of the data.

> what is the status

### D. Design and explanations (1 January 2027)

**8.** Readable text (with a screenshot)

> The text colour is not visible. Check all the texts how it is showing and ensure that it is clearly visible against the background

**9.** A more attractive scorecard (with a screenshot)

> it is visible now.
> The scorecard is shown as a simple plain text tile. Include some attractive colour or picture about each tile and include the information about each tile.

**10.** The same design everywhere, and a scorecard table

> apply the same attractive design to all the pages.
> Add the tabular details also for the scorecard with switch between individual company and complete list.

**11.** Met and not met colours (with a screenshot)

> The conditions met or not met is not having any differentiation other that the Met or Not Met button. Make it clearly visible using different background colour to attract.

**12.** What each tile means

> What is the impact of each tile. If it is added as information that will give good insights to the readers.

**13.** Notes on the other pages, and missing values (with screenshots)

> add the same notes to the other pages also.
> Why support for the index is showing N/A

> Why some indices values are N/A

### E. Lists, periods and data (1 January 2027)

**14.** List view and periods

> For Companies and Indices option, include tabular list view also same like scorecard and viewing the data to be added for daily, weekly, monthly or custom dates as well as per the user requireements.

**15.** Compact sidebar and downloads

> make side bar compact and remove scroll bar.
> Include option to download the data in the sidebar with custom dates.

**16.** How the data is stored

> Each day's csv files are stored in the data folder. Will it make any difference if the data is consolidated in JSON file and kept instead of keeping the files day wise.

**17.** Older dates

> downloading data is not allowing for dates before 1 Dec 26

**18.** Icons when the sidebar is hidden (with a screenshot)

> Sidebar when it is hidden should show the icons for user selection.

**19.** Trading holidays

> In the calendar mark the trading holidays after download.

**20.** Insights without scrolling (with a screenshot)

> When any page option is selected, it should show the important insights in the face of the screen without scrolling. But the page attached is showing nothing in the screen and after scrolling only information is available.
> Make the page compact and arrange the selection tiles / filters at the top so that clear insights will be visible.
> Check for all the pages.

> October data downloaded.

> it is working fine.

### F. Sharing the app (1 January 2027)

**21.** Windows app

> prepare the executable file for the same so that anyone can run the app.

> include data folder selection also

**22.** Guide and GitHub

> prepare the detailed guide for the app and push to github

> Add the app

---

## Part 2: One combined prompt

Claude wrote this version from the prompts above and the decisions made along the way. It has not been run from the start, and a new build would not match this app exactly.

```text
Build a dashboard in Python (Streamlit) that showcases technical and fundamental
analysis of the Indian share market, using only data NSE publishes free of charge.

PURPOSE
- Show analysis only. No signals, no recommendations, and no "buy", "sell",
  "bullish" or "bearish" wording. Include an educational-use note.

COVERAGE
- All NSE indices, and the companies in each index whose company list is available.
- The user selects the trading date, and every page refreshes for it.

PAGES
1. All indices: tiles or a complete list.
2. Sector rotation map against the NIFTY 50.
3. Breadth and relative strength.
4. Companies: a tile for each company with open, low, high, close, % movement,
   volume and delivery, sorted by % movement; or a complete list.
5. Technical chart: candles with moving averages, Supertrend, MACD, ADX, RSI,
   Stochastic, Bollinger Bands, volume, pivot points, support and resistance.
6. Fundamentals: P/E, P/B, dividend yield, market value, dividends, splits,
   bonuses and board meetings.
7. Scorecard: factual conditions met or not met, with a switch between one company
   and the complete list. No rating.
8. Backtest of simple rules against holding the share, including trading costs.

OPTIONS
- Trend analysis can be included or removed.
- Indices and Companies can be viewed daily, weekly, monthly or for custom dates.

COLOURS
- Overbought red, oversold green. Support green, resistance red.
- Conditions met and not met have clearly different background colours.

DESIGN
- Professional, catchy layout with a top bar and a sidebar.
- Colourful tiles with a picture, the figure, and a short note on what it means.
- All text clearly readable against its background.
- Filters in one row at the top, with the main insights visible on the first screen
  without scrolling, on every page.
- Compact sidebar without a scroll bar. When hidden, it shows an icon for each page.
- Where a figure is n/a, explain why.

DATA
- Keep one file per day. Download at most 31 days at a time, with dates allowed back
  to 1 January 2020.
- Space out the requests, and stop for an hour if NSE refuses one.
- The sidebar can download missing days for custom dates and save data for Excel.
- Mark trading holidays in the calendars.
- The user can choose and change the data folder.

DELIVERY
- A single Windows app file that runs without Python.
- A detailed user guide with pictures of every page.
- A private GitHub repository with the source code and guide, and the Windows app as
  a release download. Do not store market data files with the source code.

Check every page in the running app before finishing, and tell me what was not tested.
```
