# Daily sample data - five separate days

Each folder is one complete end-of-day file set for the trade reconciliation tool: a different as-of date,
different trades, different volume and a different error level. All data is synthetic.

| Folder | As-of date | Character | Trades | Breaks |
|---|---|---|---|---|
| day1_2026-11-01 | Sun 1 Nov 2026 | Normal day | 240 | 77 |
| day2_2026-11-02 | Mon 2 Nov 2026 | Quiet day, few errors | 200 | 39 |
| day3_2026-11-03 | Tue 3 Nov 2026 | Bad day, many errors and settlement fails | 280 | 158 |
| day4_2026-11-04 | Wed 4 Nov 2026 | Normal day, slightly busier | 280 | 85 |
| day5_2026-11-05 | Thu 5 Nov 2026 | Busy day, high volume, more errors | 400 | 132 |

Every folder holds the same 9 input files as `data/input`, plus:
- `config.json` - the same rules as `config/config.json` with that day's `as_of_date`
- `answer_key_injected_breaks.csv` - the errors that were deliberately planted (used only by the tests)

Each folder holds the as-of day plus the three trading days before it, so T+2 settlements fall due and some trades are
still pending (timing, not breaks).

## Run one day

    python src/run_recon.py --input data/daily_samples/day3_2026-11-03 --config data/daily_samples/day3_2026-11-03/config.json --output output/daily/day3_2026-11-03

(The `--config` part matters: it tells the tool which date "today" is for that folder.)

## Run all five days in one go

    python src/generate_daily_samples.py

This regenerates all five folders, reconciles each, checks it against its answer key, and writes reports to
`output/daily/<day>/` plus `output/daily/daily_summary.csv` (one row per day for comparison).
