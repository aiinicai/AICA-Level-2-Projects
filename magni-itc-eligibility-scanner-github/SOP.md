# Standard Operating Procedure (SOP) — Magni ITC Eligibility Scanner

**Author:** Gurpreet Kaur  
**Purpose:** Step-by-step operating procedure for scanning GST purchase invoices and evaluating Input Tax Credit (ITC) eligibility under the CGST Act, 2017 and CGST Rules.

---

## 1. End-to-End Workflow

![SOP Workflow](images/sop_workflow.png)

---

## 2. Prerequisites
- **Python Environment (CLI / Sample Mode):** Python 3.10+ with packages from `requirements.txt` (`pip install -r requirements.txt`).
- **Desktop Client (Full GUI Mode):** `Magni_ITC_Eligibility_Scanner_Setup.exe` installed on Windows (bundles Tesseract-OCR and all PDF/export dependencies).
- **Sample Invoices:** Stored in the `data/` directory.

---

## 3. Step-by-Step Operating Procedure

### Step 1: Select Client Profile & Financial Year
1. Enter or select the recipient client's **Legal Name**, **GSTIN**, **Registration Type** (`Regular`, `Composition`, or `NRTP`), and **Outward Supply Mix** (`Taxable only`, `Exempt only`, or `Both`).
2. Choose the **Financial Year** (or `Auto` from the invoice date) to compute the statutory Section 16(4) time limit (**30 November** following the end of the FY).

### Step 2: Load & Scan the Purchase Invoice
1. Upload a **digital PDF**, **scanned PDF**, **JPG**, or **PNG** tax invoice (or run `python main.py` to scan the sample invoices in `data/`).
2. The scanner extracts:
   - **Invoice Number** (`Invoice No.`, `Invoice ID`, `Inv ID`)
   - **Invoice Date** (`DD/MM/YYYY`, `14 Oct 2026`, `14.oct.2026`, etc.)
   - **Supplier Name & GSTIN** and **Buyer GSTIN** (supporting `Bill To`/`Seller` and `To`/`From` layouts)
   - **Taxable Value**, **CGST**, **SGST/UTGST**, **IGST**, **Cess**, **Round-off**, and **Invoice Total**
3. Verify any amber-highlighted fields against the invoice preview and confirm that `Taxable + Tax + Round-off = Invoice Total`.

### Step 3: Describe Purchase Purpose & Answer Statutory Questions
1. Enter or dictate the purchase description (e.g., *Office laptop*, *Staff canteen*, *Software services*).
2. Review the detected **Blocked-Credit Category (Section 17(5))** and **Nature of Purchase** (`Capital asset` vs `Revenue expense`).
3. Answer the statutory compliance prompts:
   - Business vs. personal use (Section 17(5)(g))
   - Exclusive use for taxable vs. exempt supplies or common credit (Section 17(2), Rule 42/43)
   - Exceptions under Section 17(5) (e.g., statutory obligation under Factories Act, further taxable supply of same category)
   - Income-tax depreciation on the tax component for capital goods (Section 16(3))
   - GSTR-2B reflection, supplier tax payment, and 180-day payment compliance (Section 16(2)(aa), (c), (d))

### Step 4: Review Verdict & Export Reports
- Review the item-wise and invoice-level **ITC Eligibility Verdict** (`ELIGIBLE`, `PARTLY ELIGIBLE`, or `BLOCKED`).
- Export the **ITC Eligibility Report** (`.docx` / `.pdf`) and **Accounting Journal Entry** (`.csv` / clipboard).

---

## 4. Sample Invoice Walkthroughs

### Case A — Eligible Capital Goods Purchase (`01_Laptops_intra_state_capital.pdf`)
- **Extracted Data:** Supplier GSTIN `27AABCN4821K1ZE`, Buyer GSTIN `27AAACB2230M1ZW`, Date `14/09/2026`, Total `₹2,95,000.00`.
- **Assessment:** **ELIGIBLE u/s 16(1)** (subject to no income-tax depreciation claimed on the GST component u/s 16(3) and GSTR-2B reflection).

![Eligible Capital Goods Sample Invoice](images/sample_invoice_eligible.png)

### Case B — Blocked Credit Purchase (`08_Staff_canteen_catering.pdf`)
- **Extracted Data:** Supplier GSTIN `27AABCF2201B1ZJ`, Buyer GSTIN `27AAACB2230M1ZW`, Date `30/09/2026`, Total `₹2,63,340.00`.
- **Assessment:** **BLOCKED u/s 17(5)(b)(i)** (food/outdoor catering), unless obligatory for the employer under any law in force (e.g., Section 46 of the Factories Act, per CBIC Circular 172/04/2022-GST).

![Blocked Staff Canteen Sample Invoice](images/sample_invoice_blocked.png)

---

## 5. Quick CLI Verification
Run the following command inside the repository folder to verify extraction and ITC classification on all sample invoices:
```bash
python main.py
```
