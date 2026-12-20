# Form 146 JSON format: what the IT Department's offline utility writes

Source: `e-Filing_F145-F146_V1.1.zip` (incometax.gov.in > Downloads > Income Tax Forms > Income Tax Act 2025; first release 15 Apr 2026, latest 30 Apr 2026). No separate schema is published for 145/146; this was read from inside the utility.

* The zip holds one .msi. Inside: a UPX-packed Go + Wails program embedding an Angular app. Form 146 = form `T146`, model `TyForm19BF8`, form/schema version 1.
* File = one flat JSON object, field name -> value; empty fields omitted; dates `yyyy-MM-dd`.
* Drop-downs carry the list CODE. Country, purpose code, AD name are numbers (UK 44, USA 2, Other Business Services 10). Yes/No = `Y`/`N`. Item 31: `1` as per Act, `2` as per DTAA.
* UDIN goes in `form19bf8BSCcodeTDS`.
* File name `<login id>_146_<tax year>_<timestamp>.json`.
* Full field rules and code lists: `f146app/f146/portal_fields.json`. Mapping code: `f146app/f146/jsongen.py`.

## Item to field (all prefixed `form19bf8`)
| Item | Fields |
|---|---|
| 1-8 | RemitterName, Address, PAN, Status, ResStatus (RES/NRI/NOR), TAN, Email, MobileNumber |
| 9-16 | RemiteeName, RemiteePAN, RemiteeTIN, RemiteeCountry, RemiteeFullAddr, BusinPlace, RemiteeEmail, RemiteeMob |
| 17-26 | RemittaceCntry, Currency, AmtPayableFore/Ind, IFSCcode, NameBank, Branch, BSRcode, Dealer, NameDealer, Itdrein, ProposedDate, RemittanceName (+remittanceNatureOthTxt), Purposecode, Subcode, GrossedTax |
| 27 | RemittanceTax, Reasons, Taxable (section), TaxableInc, TaxLiability, Taxdetermine, Ratededctax |
| 28 | ReliefClaimed, TaxResidency, TaxResidNum, Relevant, Article, NaturePayment, TaxbleIncome, TaxbleLiablity |
| 29A | RemitanceAcc, ArticleDTAA, AmtTaxInd, RateDTAA, CertAdd |
| 29B | RemittanceDrp, DedTax, AmtPay, SubItems, ArticleReasons |
| 29C | CaptialGains, articleDt, LTCG/STCG child tables, LongTerm (rate), Basis |
| 29D | NatureRemittance, TaxableIncDTAA, FurnishReasons, ShortTerm, AmountTDS, Taxdetermine1 |
| 30-34 | AmtPayableFore1, RateTDS, OthersTDS, TDSforeign/TDSIndian, DateAmtTDS |
| Verification | NameAcc, CAMemberNo, form19f8Namefirm, FirmRegNo, CertAddress, CertPlace, CertDate; RemiteeName1 = remitter, Subcode2 = remittee |

## Still to confirm
1. Import one app-generated JSON into the official utility; check every item.
2. Upload one real form on the portal with it.
3. RBI sub-code list is fetched live by the utility, not stored in it; sub-codes are written as entered.
4. 29C capital-gains tables are not generated yet.

Extract files here: `ty-form19-bf8.ts.txt` (field model), `form19bf8ntb.component.js.txt` (screen logic), `form19bf8ntbpreview.txt` (preview), `labels.tsv`, `extracts.txt` (save/import code).
