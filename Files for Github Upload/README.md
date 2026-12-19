# Healthcare Hospital: AI-Assisted UPI & Card Reconciliation
**AICA Level 2 Capstone Project**

## 📌 Project Overview
This project automates the complex daily reconciliation of digital receipts (UPI and Cards) for a healthcare facility. It transitions a manual 3-hour daily process into a "Zero-Touch" batch workflow taking less than 5 seconds.

Crucially, it utilizes **Local Machine Learning and Pattern Recognition (AI)** to address the most time-consuming part of reconciliation: **identifying, categorizing, and suggesting resolutions for mismatched transactions.**

### 🏥 Healthcare Context & Data Privacy
In healthcare finance, **Data Privacy is critical**. Patient names, UHIDs, and financial footprints cannot be sent to external Cloud LLMs (like ChatGPT) without strict compliance frameworks. 
Therefore, this tool is designed entirely around **Offline AI**. All matching, anomaly detection, and machine learning operate locally on the hospital's network.

---

## 🤖 The "Level 2" AI Components

This is not a simple rules-based (`A == B`) script. It incorporates three distinct Agentic/AI layers:

1. **Fuzzy Reference Pattern Recognition (`RapidFuzz`)**
   - *The Problem:* Hospital staff often type UPI UTR numbers manually into the ERP, leading to typos or truncated references (e.g., typing `123456` instead of `00123456`). Traditional VLOOKUP fails here.
   - *The AI Solution:* When exact matching fails, the engine uses Levenshtein distance to find a **"Probable Match"**. It requires a minimum 90% similarity threshold and flags it for human review rather than blindly posting it.

2. **Supervised ML Exception Classifier (`Scikit-Learn`)**
   - *The Problem:* When a difference occurs (e.g., Amount mismatch), finance teams spend hours investigating *why* (Bank MDR? Rounding? Missing entry?).
   - *The AI Solution:* A local **Logistic Regression Model (TF-IDF)** trained on historical, human-labeled exceptions. When a new difference occurs, the AI reads the contextual features (Amount, Payment Mode, System Remark) and **predicts the exception category** (e.g., "Bank Charges") along with a Confidence Score.

3. **Unsupervised Anomaly Detection (`IsolationForest`)**
   - *The AI Solution:* The system evaluates transaction distributions and flags statistically unusual payment amounts for review, acting as a background fraud/error detection control.

---

## ⚙️ Workflow & Architecture

### 1. The Inputs
The system ingests 4 highly variable daily reports:
1. Hospital ERP Cash Collection (Excel)
2. Pine Labs POS Terminal Report (Excel)
3. Pine Labs UPI Cloud Transactions (CSV)
4. ICICI Bank Statement (Excel/XLS)

### 2. The Execution (Zero-Touch)
The user places the daily reports into a date folder and executes the `Run_Hospital_AI.bat` file. 
- The Python script automatically detects headers (regardless of export shifts).
- It performs a 4-tier exact priority match, followed by Fuzzy Matching and Anomaly Detection.
- It passes unresolved exceptions through the locally trained ML classifier.

### 3. The Output
The system generates a locked, audit-ready Excel workbook (`Automated_Gpay_Card_Reconciliation.xlsx`) containing:
- **Dashboard:** Management metrics and AI confidence status.
- **Exceptions:** The actionable list of mismatches, complete with AI-suggested categories and fuzzy-match suggestions.

---

## 🛠️ Installation & Setup (For Examiners)

*Note: The data provided in this repository (`Sample_Data_AICA.zip`) is synthetic/dummy data. No actual Patient Identifiable Information (PII) is included.*

**1. Install Python**
Ensure Python 3.12 (Stable) is installed with "Add to PATH" selected.

**2. Install Dependencies**
Open Command Prompt in this folder and run:
```bash
pip install -r requirements.txt
```

**3. Run the Reconciliation**
- Extract the `Sample_Data_AICA.zip` folder.
- Run the batch file:
```bash
Run_Hospital_AI.bat
```
*(Or run `python Hospital_Reconciliation_Level2.py` and provide the sample data folder path if prompted).*

**4. Review the AI**
- Open the generated `Automated_Gpay_Card_Reconciliation.xlsx`.
- Check the **Exceptions** tab to see how the system handled the intentional discrepancies in the dummy data (Rounding differences, Bank MDR, and a Fuzzy Typo match).

---

## 📊 Business Impact (ROI)
* **Time Saved:** Reduced reconciliation effort from ~60 hours/month to under 1 hour/month.
* **Accuracy:** Eliminated manual VLOOKUP errors and eye-strain fatigue.
* **Control:** Exceptions are now categorized by AI instantly, allowing staff to focus purely on resolution and evidence gathering rather than data manipulation.

🔒 Data Privacy Note:
The demo video linked below showcases this AI tool processing real, high-volume hospital reconciliation data to demonstrate its true impact and speed. However, to strictly comply with Healthcare Data Privacy and Financial Confidentiality policies, the files provided in this GitHub repository contain synthetic/dummy sample data. This allows examiners to test the code's logic and ML capabilities without exposing sensitive personal identifiable information (PII).