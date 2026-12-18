# CalorieBook

A free, mobile-friendly **food diary for Indian home food** (roti, dal, katori portions). It is a diary, not a diet coach.

> **Status: working prototype, tested by a small group. Not a medical product. No dietitian has reviewed it. Adults (18+) only.**

- **Live app:** shared privately with a small group of testers. It is kept off this public page until a dietitian has reviewed it (the video shows it working).
- **Video walkthrough:** https://youtu.be/Y-hYU9NvEX0

## The problem
Indian users cannot easily find a free calorie tracker that understands home food and logs quickly. Many apps use Western food data or put features behind a subscription.

## What it does
- **Log food four ways:** search (English or Hindi), voice (English, Hindi, Hinglish), photo, or a custom meal.
- **One review screen** for voice and photo: fix the food, amount and meal, then save.
- **Recent meals** for one-tap re-adding, and **day tags** (Normal, Fasting, Festival or party, Travel, Ate out, Unwell).
- **Diary:** today's calories and protein, carbs and fat.
- **Calories left today:** worked out from your Profile (a target or a range). It also appears on the review screen *before* you save a photo or voice meal, so you can change the portion first (for example, with a restaurant plate). Nothing is shown if a safety rule blocks a target.
- **Insights:** 7, 30 or 90 days. Daily calories, logging calendar, averages by meal and weekday, top foods, macros, and how your entries were added.
- **Report:** a summary with a period choice, as an Excel file and a PDF.
- **Profile:** BMI, healthy weight range and a calorie range, with safety rules (below).
- **Delete my data** and **Delete my profile** buttons.

## The main rule
**AI only names foods and amounts. Calories always come from a food table (277 foods).** The only exception is a custom meal, which is always marked *Custom*. Photos and voice recordings are not saved by the app. Only the foods and amounts are saved.

## Honest limits (please read)
- Calories are **approximate**. Accuracy was **not measured** against weighed meals.
- **No dietitian has reviewed this app.** It should not be opened to the public until one has, and until its accuracy has been tested.
- Photo and voice counts can be wrong. That is why the review screen exists.
- Photos and voice go to Google AI. On the free tier, people at Google may read them. The app does not save them.
- A photo cannot show oil, ghee, sugar or hidden ingredients.
- It is a diary. It gives no medical or diet advice.

## Food data
This table describes how the 277 foods in the database were prepared. The app itself does not show a label for each food.

| | Rows | What it means |
|---|---|---|
| **Checked** | 43 | Calories and macros calculated from IFCT 2017 values (India's national food tables, NIN), using a stated recipe or unit weight. **"Checked" means calculated, not measured.** |
| **Estimated** | 234 | 232 are starter estimates that were never calculated from a recipe. Kadhi and Raita have recipes, but curd is not in IFCT, so they stay unverified. |

The food table lives in the database, not in this repository (see the licence note below).

### Macros (protein, carbs, fat)
- Computed when shown: food table value per unit times the amount you logged. Nothing extra is stored in the diary.
- **Checked rows:** calculated from IFCT. The three macros can differ from the table calories by a few percent, because IFCT energy counts fibre.
- **Estimated rows:** the calories in the table are split into protein, carbs and fat using an **assumed home recipe that I wrote**, with IFCT values for the ingredients. This is a guess, scaled to the table calories so the numbers add up. It is not a measurement.
- 73 estimated rows use a stand-in ingredient because IFCT has no entry (for example curd, cheese, butter, besan). Each row's note names it.
- 46 estimated rows are flagged because the recipe's calories differ from the table's by more than 25%. **No calories were changed.** For these rows the macro split is weak.
- Custom meals and foods no longer in the list have no macros and are left out. The app does not show a per-food label for any of this. The limits in this README apply to all calorie and macro numbers.
- Known problems in the IFCT extract used: lemon juice has no carbohydrate value, small prawns have inconsistent energy, and chicken leg (N001) has a wrong energy value, so it was not used.

## Profile and safety rules
- Adults only. **No calorie target is given** if: under 18, any health condition is ticked, BMI is below 18.5, or BMI is 35 or more. The screen says to see a doctor or dietitian. The diary still works.
- BMI uses Indian cut-offs: healthy 18.5 to 22.9, overweight 23 to 24.9, obese 25 or more.
- Calories: Mifflin-St Jeor times an activity factor, shown as a **range** (the low end is 90% of the formula). Formulas can be 10% to 20% off, and none is proven for Indians.
- Weight loss: the target weight must give a healthy BMI. At most 500 kcal a day below the low end (about 0.5 kg a week). Floor of 1,200 kcal (women) and 1,500 kcal (men).
- **Source caveat:** the floors and pace come from Harvard Health and a Singapore hospital guide, not from Indian or ICMR sources. The ICMR-NIN sedentary reference figures shown on screen come from secondary pages, not the official report.

## Privacy
- Stored in Supabase (Mumbai): your email (for login), diary entries, day tags, and, if you fill it in, your profile.
- **The profile table stores health conditions.** You can erase it from the Profile screen.
- Each person can read only their own rows (row-level security). This was tested on the profile table: an anonymous visitor and another user saw no rows, and the owner saw their own.
- **Delete my data** erases diary entries, day tags and profile. It keeps the login account.
- The Report is made on the page when you ask for it and is not stored. It does not contain your email. The optional name on it is not saved.

## Known issues
- A page refresh logs you out unless "Remember me on this phone" was ticked.
- On iPhone, downloaded Excel and PDF files open in another app (Numbers or Preview) and there is no back button. Use the app switcher to return.
- The PDF cannot show Hindi letters. Custom meal names in Hindi appear as `?` in the PDF. The Excel file shows them.
- Chart tooltips stay on screen on phones until you tap elsewhere.
- The 7-day average line includes today's partial day.
- The camera can stay on if you switch tabs without pressing Close camera.
- Free hosting sleeps when idle. The free database pauses after 7 days without use.

## Path to a real product
This is a full working prototype built in limited time. To go further it needs a dietitian review, an accuracy test against weighed meals, a food-data licence check, and a proper look and feel.

## Not built yet (next version)
PIN login, dietitian review, a weighing test of real meals, an in-app feedback box, a look-and-feel pass, a saved "My meals" list, a date picker for day tags, a weight log, charts in the report.

## How AI was used
- **AI as developer:** I wrote the requirements, the food and safety rules and the tests in plain language. Claude (Anthropic's AI assistant) wrote and tested the code step by step, and I checked the results on the live app.
- **AI inside the app:** Google Gemini (`gemini-3.5-flash-lite`) only turns a voice recording or a photo into a list of food names and amounts. It never gives calories.
- **My role:** problem definition, the rule that calories come from a table, the safety rules, the choice of data and labels, and testing on real phones.

## Built with
Python and Streamlit (hosting: Streamlit Community Cloud), Supabase (login and database), Google Gemini (voice and photo), pandas and Altair (charts), openpyxl (Excel), fpdf2 (PDF). All free tiers.

## Run your own copy
You need your own free Supabase project (tables `foods`, `diary_entries`, `day_context`, `profiles`, each with row-level security) and a Gemini key. Put these in Streamlit secrets, never in the code or on GitHub:

```
SUPABASE_URL = "..."
SUPABASE_KEY = "..."
GEMINI_API_KEY = "..."
```
Then: `pip install -r requirements.txt` and `streamlit run app.py`.

## Data source and licence
- Food values come from IFCT 2017 (National Institute of Nutrition, India). The npm package used to extract it is AGPL-3.0 and the data is from NIN's book. **Check the licence before any public or commercial use.**
- Licence for this code: not decided yet.
- All diary data used in the demo is made-up sample data.

## Declaration
This app was designed, specified and tested by me, a Chartered Accountant and not a developer. The code was written with Claude, an AI coding agent, from my requirements. It is a college project prototype. It is not medical advice, and its accuracy has not been measured.
