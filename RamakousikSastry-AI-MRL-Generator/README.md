# AI-Powered Management Representation Letter (MRL) Generator

**AICA Level 2 Project - Ramakousik Sastry**

A Streamlit application that drafts a Management Representation Letter (MRL) for statutory audits and limited reviews of Indian companies. It combines a standard library of representations (based on SA 580, CARO 2020 and IFC requirements) with **Google Gemini** for wording that depends on the facts of each engagement. **Every AI-generated sentence is highlighted and commented so that the reviewer can check it.**

## The problem
Each audit needs an MRL. Preparing one by hand means copying last year's letter, which can miss new representations, CARO exceptions reported by management, or matters specific to the year. Reviewers also cannot tell which sentences are standard and which were newly drafted.

## How it works
| Step | What happens |
|---|---|
| 1. Engagement details | Company, framework (Ind AS / AS), statutory audit or limited review, standalone or consolidated, dates |
| 2. Applicability | Audit Committee, CARO 2020, IFC reporting, uncorrected misstatements |
| 3. CARO questionnaire | The audit team fills the Word questionnaire with management (Agreed / Exception / Not applicable) and uploads it |
| 4. Specific matters | Free-text matters (e.g. litigation); Gemini drafts a representation for each |
| 5. Output | **Review copy** (highlights + Word comments) and **Clean copy** (for signature) |

### Where AI is used (human-in-the-loop)
| Highlight | Meaning |
|---|---|
| Yellow | Wording drafted by Gemini (CARO exceptions and specific matters) |
| Pink | Exception inserted exactly as given because AI was unavailable; wording to be finalised |
| Green | CARO wording used without a filled questionnaire (or a blank answer); confirm with management |

The AI is instructed to use only the facts supplied and to write `[to be confirmed]` where a fact is missing. Standard library text is never sent to the AI for rewriting. The clean copy contains no highlights or comments.

### Limited review
For limited reviews (SRE 2410, Regulation 33 of SEBI LODR), Section 1 is replaced by Statement-specific representations, audit wording in Sections 2 to 6 switches to review wording (e.g. "audit" to "review", "year" to "period"), and CARO, IFC and the uncorrected-misstatements annexure are excluded.

### CARO 2020
Section 7 follows paragraph 3 of the Order sub-clause by sub-clause, each written as management's representation. "Not applicable" answers produce a separate not-applicable representation for that sub-clause. For consolidated financial statements only clause 3(xxi) is included. If CARO applies and no questionnaire is uploaded, standard no-exception wording is used and highlighted green.

## Project structure
```
app.py                      Streamlit user interface
mrl/library.py              Standard representation library
mrl/questionnaire.py        Creates and reads the Word CARO questionnaire
mrl/ai_helper.py            Google Gemini calls (REST API)
mrl/builder.py              Builds the letter; renders review and clean copies
templates/                  Blank CARO 2020 questionnaire (Word)
samples/                    Fictional filled questionnaire and generated letters
make_samples.py             Regenerates the template and samples
test_scenarios.py           Runs the 14 test scenarios (see TEST_RESULTS.md)
install.bat / run.bat       Windows double-click install and start
USER_GUIDE.md               Step-by-step guide for users
RULES_AND_SOURCES.md        Standards and rules behind each section
TEST_RESULTS.md             Test scenarios and results
SUBMISSION_NOTES.md         Notes for evaluators
```

## How to run (Windows)
Double-click `install.bat` once, then `run.bat`. Or from Command Prompt:
```
pip install -r requirements.txt
streamlit run app.py
```
The app opens in the browser. Optionally paste a Gemini API key (from Google AI Studio) in the sidebar, or set the environment variable `GEMINI_API_KEY`. Without a key the app still works; AI items appear as pink placeholders.

## Tools and technologies
Python, Streamlit, python-docx, Google Gemini API.

## Limitations and responsible use
- The output is a **draft**. The engagement team and reviewer remain responsible for the final letter.
- The library uses generic wording, not any firm's template. Adapt it to your firm's practice.
- Do not send confidential client information to an external AI service without the client's and firm's approval. All sample data is fictional.
