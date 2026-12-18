# AI Usage / AI का उपयोग

I used **Claude (an AI assistant by Anthropic) as a coding agent** to build this project. I decided what the app should do, tested the results on screen, and corrected the agent many times. The agent wrote code, ran tests and built the files.

## Where AI helped
| Area | What the AI did | What I did |
|---|---|---|
| Design of features | Suggested options (for example menu tiles, icon choices) | Chose what to keep, asked for changes |
| Code | Wrote the HTML/JavaScript app, the build script and the Android project settings | Gave requirements in Hindi/English, reported bugs from my phone screenshots |
| Testing | Wrote and ran automated browser tests with sample data | Checked screenshots and results |
| Research | Read ICAI and Google Play rules, DPDP Rules notes | Decided the privacy rules for the app |
| Documents | Drafted README, summary, video script, slides | Reviewed and edited them |

## Where AI was NOT used (on purpose)
No AI model runs inside the app. The app never sends health data to any AI service. This keeps the main promise: *data stays only on the user's phone*.

## Things I checked myself
- The app has no INTERNET permission (shown in the Android permission list).
- Only sample data was used.
- I decided to remove the document scanner after it did not work well, and kept a simple camera option instead.

## Honest limits
AI-written code can contain mistakes. The app is tested with sample data and automated tests, but it still needs testing on real phones and a lawyer's review before a public launch.
