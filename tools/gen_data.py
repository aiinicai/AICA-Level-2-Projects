"""Generate data/parameters.json and data/glossary.json from the table below.

Run:  python tools/gen_data.py
Row format:  panel | canonical name | synonyms (;) | canonical unit (or q) | plausible min | plausible max | what it measures
Plausibility bounds are deliberately wide: they only catch OCR slips (lost decimal point etc.).
Glossary lines describe what a test measures only: no causes, no advice.
"""
from __future__ import annotations

import json
from pathlib import Path

TABLE = r"""
# ---------------- Complete Blood Count ----------------
Complete Blood Count|Haemoglobin|Hb;Hgb;Hemoglobin;Haemoglobin (Hb);Hemoglobin (Hb);Hb%;Hb Haemoglobin|g/dL|2|25|the amount of haemoglobin, the oxygen-carrying protein in red blood cells
Complete Blood Count|Total RBC Count|RBC;RBC Count;Red Blood Cell Count;Red Blood Cells;Total RBC;Erythrocyte Count;R.B.C. Count;RBC Count (Total)|10^6/µL|0.5|10|the number of red blood cells in a volume of blood
Complete Blood Count|Packed Cell Volume|PCV;Haematocrit;Hematocrit;HCT;Haematocrit (PCV);PCV (Hct);Hct|%|5|75|the percentage of blood volume taken up by red blood cells
Complete Blood Count|MCV|Mean Corpuscular Volume;Mean Cell Volume|fL|40|160|the average size of a red blood cell
Complete Blood Count|MCH|Mean Corpuscular Haemoglobin;Mean Corpuscular Hemoglobin;Mean Cell Haemoglobin|pg|10|50|the average amount of haemoglobin in one red blood cell
Complete Blood Count|MCHC|Mean Corpuscular Haemoglobin Concentration;Mean Corpuscular Hemoglobin Concentration;Mean Cell Hb Conc;Mean Corpuscular Hb Conc|g/dL|20|45|the average concentration of haemoglobin inside red blood cells
Complete Blood Count|RDW-CV|RDW;Red Cell Distribution Width;RDW CV;RDW (CV);R.D.W.;Red Cell Distribution Width (RDW-CV)|%|8|35|how much red blood cells vary in size
Complete Blood Count|RDW-SD|RDW SD;RDW (SD);Red Cell Distribution Width SD|fL|20|100|the spread of red blood cell sizes as a standard deviation
Complete Blood Count|Total Leucocyte Count|TLC;WBC;WBC Count;Total WBC Count;Total Leukocyte Count;Leucocyte Count;White Blood Cell Count;Total Leucocyte Count (TLC);White Cell Count;Total Leukocyte Count (TLC);Leukocyte Count|10^3/µL|0.3|500|the number of white blood cells in a volume of blood
Complete Blood Count|Platelet Count|Platelets;PLT;Platelet;Thrombocyte Count;Platelet Count (PLT);Total Platelet Count|10^3/µL|5|2000|the number of platelets, the small cell fragments that help blood clot
Complete Blood Count|MPV|Mean Platelet Volume|fL|4|20|the average size of platelets
Complete Blood Count|PDW|Platelet Distribution Width|fL|5|40|how much platelets vary in size
Complete Blood Count|PCT|Plateletcrit;Platelet Crit|%|0.01|2|the percentage of blood volume made up of platelets
Complete Blood Count|P-LCR|Platelet Large Cell Ratio;Platelet Large Cell Count Ratio|%|1|90|the proportion of large platelets
Complete Blood Count|Neutrophils|Neutrophil;Neutrophils %;Neutrophil %;Polymorphs;Segmented Neutrophils;Polymorphs %;Neutrophils (%);Polymorphonuclear Leucocytes;Neutrophils Percentage|%|0|100|the percentage of white blood cells that are neutrophils
Complete Blood Count|Lymphocytes|Lymphocyte;Lymphocytes %;Lymphocyte %;Lymphocytes (%);Lymphocyte Percentage|%|0|100|the percentage of white blood cells that are lymphocytes
Complete Blood Count|Monocytes|Monocyte;Monocytes %;Monocyte %;Monocytes (%)|%|0|100|the percentage of white blood cells that are monocytes
Complete Blood Count|Eosinophils|Eosinophil;Eosinophils %;Eosinophil %;Eosinophils (%)|%|0|100|the percentage of white blood cells that are eosinophils
Complete Blood Count|Basophils|Basophil;Basophils %;Basophil %;Basophils (%)|%|0|100|the percentage of white blood cells that are basophils
Complete Blood Count|Band Cells|Bands;Stab Cells;Band Forms;Band Neutrophils|%|0|100|the percentage of immature neutrophils (band forms) among white cells
Complete Blood Count|Absolute Neutrophil Count|ANC;Neutrophils Absolute;Abs Neutrophils;Absolute Neutrophils;Neutrophil Absolute Count;Absolute Neutrophil Count (ANC)|10^3/µL|0|100|the actual number of neutrophils per volume of blood
Complete Blood Count|Absolute Lymphocyte Count|ALC;Lymphocytes Absolute;Abs Lymphocytes;Absolute Lymphocytes;Lymphocyte Absolute Count|10^3/µL|0|100|the actual number of lymphocytes per volume of blood
Complete Blood Count|Absolute Monocyte Count|AMC;Monocytes Absolute;Abs Monocytes;Absolute Monocytes|10^3/µL|0|20|the actual number of monocytes per volume of blood
Complete Blood Count|Absolute Eosinophil Count|AEC;Eosinophils Absolute;Abs Eosinophils;Absolute Eosinophils|10^3/µL|0|20|the actual number of eosinophils per volume of blood
Complete Blood Count|Absolute Basophil Count|ABC Basophils;Basophils Absolute;Abs Basophils;Absolute Basophils|10^3/µL|0|10|the actual number of basophils per volume of blood
Complete Blood Count|Immature Granulocytes|IG;IG %;Immature Granulocyte %;Immature Granulocytes %|%|0|50|the percentage of immature granulocytes among white cells
Complete Blood Count|Absolute Immature Granulocytes|IG Absolute;IG#;Immature Granulocytes Absolute|10^3/µL|0|10|the actual number of immature granulocytes
Complete Blood Count|Nucleated RBC|NRBC;NRBC %;Nucleated Red Blood Cells|%|0|100|the percentage of nucleated red blood cells
Complete Blood Count|Neutrophil Lymphocyte Ratio|NLR;N/L Ratio;Neutrophil to Lymphocyte Ratio|ratio|0|100|the ratio of neutrophils to lymphocytes
Complete Blood Count|ESR|Erythrocyte Sedimentation Rate;E.S.R.;ESR (Westergren);ESR 1st Hour;ESR (Automated);Erythrocyte Sedimentation Rate (ESR)|mm/hr|0|200|how fast red blood cells settle in a tube in one hour
Complete Blood Count|Reticulocyte Count|Retic Count;Reticulocytes;Reticulocyte %;Reticulocyte Percentage|%|0|40|the percentage of young red blood cells (reticulocytes)
Complete Blood Count|Mentzer Index|Mentzer|ratio|1|100|the ratio of MCV to red cell count
# ---------------- Coagulation ----------------
Coagulation|Prothrombin Time|PT;PT Test;Prothrombin Time (PT);Patient PT;PT (Patient)|sec|5|120|the time blood takes to clot through the extrinsic pathway
Coagulation|PT Control|Control PT;PT (Control);Control Time|sec|5|60|the control plasma clotting time used for comparison with the patient PT
Coagulation|INR|International Normalized Ratio;International Normalised Ratio;PT INR|ratio|0.5|12|a standardised ratio derived from the prothrombin time
Coagulation|APTT|aPTT;Activated Partial Thromboplastin Time;PTT;Partial Thromboplastin Time;APTT (Patient)|sec|10|200|the time blood takes to clot through the intrinsic pathway
Coagulation|APTT Control|Control APTT;APTT (Control)|sec|10|80|the control plasma time used for comparison with the patient APTT
Coagulation|Fibrinogen|Plasma Fibrinogen;Fibrinogen Level|mg/dL|20|1500|the amount of fibrinogen, a clotting protein
Coagulation|D-Dimer|D Dimer;DDimer;D-Dimer Quantitative|ng/mL|0|100000|a fragment released when blood clots break down
Coagulation|Bleeding Time|BT|min|0|60|the time a small standard skin cut takes to stop bleeding
Coagulation|Clotting Time|CT;Clotting Time (CT)|min|0|60|the time blood takes to clot in a tube
# ---------------- Liver ----------------
Liver Function Test|Total Bilirubin|Bilirubin Total;Bilirubin (Total);S. Bilirubin Total;Serum Bilirubin Total;T. Bilirubin;Bilirubin, Total;Total Bilirubin (TBil)|mg/dL|0|40|the total amount of bilirubin, a yellow pigment from the breakdown of red blood cells
Liver Function Test|Direct Bilirubin|Bilirubin Direct;Bilirubin (Direct);Conjugated Bilirubin;D. Bilirubin;Bilirubin, Direct|mg/dL|0|30|the conjugated form of bilirubin processed by the liver
Liver Function Test|Indirect Bilirubin|Bilirubin Indirect;Bilirubin (Indirect);Unconjugated Bilirubin;I. Bilirubin;Bilirubin, Indirect|mg/dL|0|30|the unconjugated form of bilirubin, calculated from total minus direct
Liver Function Test|SGOT (AST)|SGOT;AST;Aspartate Aminotransferase;AST (SGOT);SGOT/AST;Aspartate Transaminase;AST/SGOT;S.G.O.T|U/L|1|5000|the level of the enzyme aspartate aminotransferase in blood
Liver Function Test|SGPT (ALT)|SGPT;ALT;Alanine Aminotransferase;ALT (SGPT);SGPT/ALT;Alanine Transaminase;ALT/SGPT;S.G.P.T|U/L|1|5000|the level of the enzyme alanine aminotransferase in blood
Liver Function Test|Alkaline Phosphatase|ALP;Alk Phos;Alkaline Phosphatase (ALP);Alk. Phosphatase|U/L|5|3000|the level of the enzyme alkaline phosphatase in blood
Liver Function Test|GGT|Gamma GT;Gamma Glutamyl Transferase;Gamma-Glutamyl Transferase;GGTP;Gamma Glutamyl Transpeptidase|U/L|1|3000|the level of the enzyme gamma-glutamyl transferase in blood
Liver Function Test|Total Protein|Protein Total;Serum Protein Total;Total Proteins;Protein, Total;T. Protein|g/dL|2|15|the total amount of protein (albumin plus globulin) in blood
Liver Function Test|Albumin|Serum Albumin;S. Albumin;Albumin (Serum)|g/dL|0.5|8|the amount of albumin, the main protein in blood plasma
Liver Function Test|Globulin|Serum Globulin;Globulins;Globulin (Calculated)|g/dL|0.5|8|the amount of globulin proteins in blood
Liver Function Test|A/G Ratio|Albumin/Globulin Ratio;AG Ratio;Albumin Globulin Ratio;A:G Ratio;A/G RATIO|ratio|0.1|6|the ratio of albumin to globulin
Liver Function Test|LDH|Lactate Dehydrogenase;LDH Total;Lactic Dehydrogenase;LD|U/L|20|5000|the level of the enzyme lactate dehydrogenase in blood
Liver Function Test|SGOT/SGPT Ratio|AST/ALT Ratio;AST:ALT Ratio;De Ritis Ratio|ratio|0.1|20|the ratio of AST to ALT
# ---------------- Kidney ----------------
Kidney Function Test|Urea|Blood Urea;Serum Urea;Urea (Serum);S. Urea;Urea, Serum|mg/dL|1|500|the amount of urea in blood, a waste product of protein breakdown
Kidney Function Test|BUN|Blood Urea Nitrogen;Urea Nitrogen;BUN (Blood Urea Nitrogen)|mg/dL|0.5|250|the amount of nitrogen in blood from urea
Kidney Function Test|Creatinine|Serum Creatinine;S. Creatinine;Creatinine (Serum);Creatinine, Serum;Creat|mg/dL|0.1|30|the amount of creatinine, a waste product of muscle metabolism
Kidney Function Test|eGFR|Estimated GFR;GFR;e-GFR;Estimated Glomerular Filtration Rate;eGFR (CKD-EPI);GFR Estimated|mL/min/1.73m²|1|200|an estimate of how well the kidneys filter blood
Kidney Function Test|BUN/Creatinine Ratio|BUN Creatinine Ratio;Urea/Creatinine Ratio;BUN:Creatinine|ratio|1|100|the ratio of blood urea nitrogen to creatinine
Kidney Function Test|Uric Acid|Serum Uric Acid;S. Uric Acid;Uric Acid (Serum);Uric Acid, Serum|mg/dL|0.5|25|the amount of uric acid, a by-product of purine breakdown, in blood
Kidney Function Test|Cystatin C|Cystatin-C|mg/L|0.1|10|the amount of cystatin C, a small protein used to estimate kidney filtration
Electrolytes|Sodium|Na;Na+;Serum Sodium;Sodium (Na);S. Sodium;Sodium, Serum|mEq/L|90|180|the amount of sodium in blood
Electrolytes|Potassium|K;K+;Serum Potassium;Potassium (K);S. Potassium;Potassium, Serum|mEq/L|1.5|10|the amount of potassium in blood
Electrolytes|Chloride|Cl;Cl-;Serum Chloride;Chloride (Cl);S. Chloride;Chloride, Serum|mEq/L|60|140|the amount of chloride in blood
Electrolytes|Bicarbonate|HCO3;HCO3-;Serum Bicarbonate;Total CO2;CO2 Total;Bicarbonate (HCO3)|mEq/L|5|50|the amount of bicarbonate, a buffer that helps keep blood pH steady
Electrolytes|Calcium|Serum Calcium;Calcium Total;Total Calcium;Calcium (Total);S. Calcium;Calcium, Total|mg/dL|3|20|the total amount of calcium in blood
Electrolytes|Ionised Calcium|Ionized Calcium;Calcium Ionized;Calcium Ionised;iCa|mmol/L|0.3|3|the amount of free (ionised) calcium in blood
Electrolytes|Phosphorus|Phosphate;Inorganic Phosphorus;Serum Phosphorus;Phosphorus (Inorganic);S. Phosphorus;Phosphorous|mg/dL|0.5|15|the amount of phosphate in blood
Electrolytes|Magnesium|Serum Magnesium;Mg;S. Magnesium;Magnesium (Mg)|mg/dL|0.3|10|the amount of magnesium in blood
Electrolytes|Anion Gap|AG;Anion Gap (Calculated)|mEq/L|0|60|a calculated difference between measured positive and negative ions in blood
Electrolytes|Osmolality|Serum Osmolality;Osmolality (Calculated)|mOsm/kg|200|450|the concentration of dissolved particles in blood
# ---------------- Lipid ----------------
Lipid Profile|Total Cholesterol|Cholesterol;Cholesterol Total;Serum Cholesterol;Cholesterol (Total);T. Cholesterol;Cholesterol, Total;Total Cholesterol (TC)|mg/dL|40|800|the total amount of cholesterol in blood
Lipid Profile|Triglycerides|TG;Serum Triglycerides;Triglyceride;Triglycerides (TG);Triglycerides, Serum|mg/dL|10|5000|the amount of triglycerides, a type of fat, in blood
Lipid Profile|HDL Cholesterol|HDL;HDL-C;HDL Cholesterol (Direct);Cholesterol HDL;HDL Chol;HDL-Cholesterol;High Density Lipoprotein|mg/dL|5|200|the cholesterol carried by high-density lipoproteins
Lipid Profile|LDL Cholesterol|LDL;LDL-C;LDL Cholesterol (Direct);Cholesterol LDL;LDL Chol;LDL-Cholesterol;LDL Cholesterol (Calculated);Low Density Lipoprotein|mg/dL|10|500|the cholesterol carried by low-density lipoproteins
Lipid Profile|VLDL Cholesterol|VLDL;VLDL-C;Cholesterol VLDL;VLDL Chol;VLDL Cholesterol (Calculated);Very Low Density Lipoprotein|mg/dL|1|200|the cholesterol carried by very-low-density lipoproteins
Lipid Profile|Non-HDL Cholesterol|Non HDL Cholesterol;Non-HDL;Non HDL;Non HDL-C;Cholesterol Non-HDL|mg/dL|10|700|the total cholesterol minus HDL cholesterol
Lipid Profile|Total Cholesterol/HDL Ratio|TC/HDL Ratio;Cholesterol/HDL Ratio;Chol/HDL Ratio;T. Chol/HDL Chol Ratio;TC:HDL;Cholesterol HDL Ratio;CHOL/HDL RATIO|ratio|0.5|30|the ratio of total cholesterol to HDL cholesterol
Lipid Profile|LDL/HDL Ratio|LDL HDL Ratio;LDL:HDL;LDL Chol/HDL Chol Ratio|ratio|0.1|20|the ratio of LDL cholesterol to HDL cholesterol
Lipid Profile|Triglyceride/HDL Ratio|TG/HDL Ratio;TG:HDL|ratio|0.1|50|the ratio of triglycerides to HDL cholesterol
Lipid Profile|Lipoprotein (a)|Lp(a);Lipoprotein a;Lipoprotein(a);LP(a)|mg/dL|0.5|500|the amount of lipoprotein (a), a cholesterol-carrying particle
Lipid Profile|Apolipoprotein A1|Apo A1;ApoA1;Apo A-1;Apolipoprotein A-1|mg/dL|20|300|the amount of apolipoprotein A1, the main protein of HDL
Lipid Profile|Apolipoprotein B|Apo B;ApoB;Apolipoprotein-B|mg/dL|10|300|the amount of apolipoprotein B, a protein on LDL and VLDL particles
Lipid Profile|Apo B/Apo A1 Ratio|ApoB/ApoA1;Apo B / Apo A1|ratio|0.1|5|the ratio of apolipoprotein B to apolipoprotein A1
# ---------------- Thyroid ----------------
Thyroid Profile|TSH|Thyroid Stimulating Hormone;TSH (Ultrasensitive);TSH Ultra;Thyrotropin;Thyroid Stimulating Hormone (TSH);TSH 3rd Generation;S. TSH|µIU/mL|0.005|500|the level of thyroid-stimulating hormone made by the pituitary gland
Thyroid Profile|Total T3|T3;T3 Total;Triiodothyronine;Triiodothyronine (T3);T3, Total;Total Triiodothyronine (TT3);TT3;Triiodothyronine Total;Triiodothyronine, Total;Triiodothyronine (T3), Total|ng/dL|10|1000|the total amount of the thyroid hormone triiodothyronine
Thyroid Profile|Total T4|T4;T4 Total;Thyroxine;Thyroxine (T4);T4, Total;Total Thyroxine (TT4);TT4;Thyroxine Total;Thyroxine, Total;Thyroxine (T4), Total|µg/dL|0.5|30|the total amount of the thyroid hormone thyroxine
Thyroid Profile|Free T3|FT3;T3 Free;Free Triiodothyronine;Free T3 (FT3);FT3 Free|pg/mL|0.3|30|the unbound (free) form of triiodothyronine
Thyroid Profile|Free T4|FT4;T4 Free;Free Thyroxine;Free T4 (FT4);FT4 Free|ng/dL|0.1|10|the unbound (free) form of thyroxine
Thyroid Profile|Anti-TPO|Anti TPO;TPO Antibody;Anti Thyroid Peroxidase;Thyroid Peroxidase Antibody;Anti-TPO Antibodies;TPO Ab;Anti Thyroid Peroxidase Antibodies|IU/mL|0|5000|the level of antibodies against thyroid peroxidase
Thyroid Profile|Anti-Thyroglobulin|Anti TG;Thyroglobulin Antibody;Anti-Tg;Anti Thyroglobulin Antibodies;TG Antibody|IU/mL|0|5000|the level of antibodies against thyroglobulin
Thyroid Profile|Thyroglobulin|Tg;Serum Thyroglobulin|ng/mL|0|10000|the amount of thyroglobulin, a protein made by the thyroid
# ---------------- Diabetes ----------------
Diabetes|Fasting Glucose|FBS;Fasting Blood Sugar;Glucose Fasting;Blood Glucose Fasting;Glucose (Fasting);Plasma Glucose Fasting;FBG;Fasting Plasma Glucose;Glucose, Fasting;Blood Sugar Fasting;Fasting Blood Glucose|mg/dL|20|900|the amount of glucose in blood after fasting
Diabetes|Post-Prandial Glucose|PPBS;Post Prandial Blood Sugar;Glucose PP;Blood Sugar PP;Glucose Post Prandial;Post Prandial Glucose;PP Glucose;Glucose (PP);Glucose, Post Prandial;2 Hr Post Prandial Glucose;Blood Glucose PP|mg/dL|20|900|the amount of glucose in blood about two hours after a meal
Diabetes|Random Glucose|RBS;Random Blood Sugar;Glucose Random;Blood Glucose Random;Glucose (Random);Plasma Glucose Random|mg/dL|20|900|the amount of glucose in a blood sample taken at any time of day
Diabetes|Glucose|Blood Glucose;Blood Sugar;Serum Glucose;Plasma Glucose;Glucose (Blood)|mg/dL|20|900|the amount of glucose in blood
Diabetes|HbA1c|Glycosylated Hb;Glycated Haemoglobin;Glycosylated Haemoglobin;Glycated Hemoglobin;HbA1C;A1c;Hemoglobin A1c;Haemoglobin A1c;Glycohemoglobin;GLYCOSYLATED HEMOGLOBIN (HBA1C);HbA1c (Glycosylated Hb);Glyco Hb;Glycosylated Hemoglobin;HB A1C;HBA1C|%|2|20|the percentage of haemoglobin with glucose attached, reflecting average glucose over about three months
Diabetes|Estimated Average Glucose|eAG;Average Glucose;Mean Plasma Glucose;Estimated Avg Glucose;Mean Blood Glucose|mg/dL|40|600|an estimate of average glucose calculated from HbA1c
Diabetes|Fasting Insulin|Insulin Fasting;Insulin (Fasting);Insulin, Fasting;Serum Insulin Fasting|µIU/mL|0.1|500|the amount of insulin in blood after fasting
Diabetes|Insulin|Serum Insulin;Insulin Level;Insulin (Random)|µIU/mL|0.1|500|the amount of insulin in blood
Diabetes|C-Peptide|C Peptide;C-Peptide Fasting;Connecting Peptide|ng/mL|0|50|the amount of C-peptide, released together with insulin
Diabetes|HOMA-IR|HOMA IR;HOMA-IR Index|ratio|0|100|a calculated index from fasting glucose and insulin
Diabetes|Fructosamine|Serum Fructosamine|µmol/L|50|1000|the amount of glycated serum protein
Diabetes|Urine Microalbumin|Microalbumin;Microalbumin Urine;Urine Albumin;Albumin Urine;Microalbumin (Urine);Urinary Microalbumin|mg/L|0|5000|the amount of albumin in urine
Diabetes|Albumin/Creatinine Ratio|ACR;Urine ACR;Microalbumin/Creatinine Ratio;Urine Albumin Creatinine Ratio;Albumin Creatinine Ratio|mg/g|0|10000|the amount of urine albumin relative to urine creatinine
Diabetes|Urine Creatinine|Creatinine Urine;Creatinine (Urine);Urinary Creatinine|mg/dL|1|600|the amount of creatinine in urine
# ---------------- Vitamins & minerals ----------------
Vitamins|Vitamin D (25-OH)|25-OH Vitamin D;25 OH Vitamin D;Vitamin D;Vitamin D Total;25-Hydroxy Vitamin D;25 Hydroxy Vitamin D;Vitamin D 25 Hydroxy;25-OH Vitamin D (Total);Vit D;Vitamin D3;25(OH) Vitamin D;Vitamin D, 25-Hydroxy;VITAMIN D TOTAL 25 OH|ng/mL|1|300|the amount of 25-hydroxy vitamin D, the main storage form of vitamin D
Vitamins|Vitamin B12|Vit B12;B12;Cyanocobalamin;Vitamin B-12;Vitamin B12 (Cobalamin);Cobalamin;Serum B12|pg/mL|50|5000|the amount of vitamin B12 in blood
Vitamins|Folate|Folic Acid;Serum Folate;Folate (Vitamin B9);Vitamin B9;Folic Acid (Serum)|ng/mL|0.5|60|the amount of folate (vitamin B9) in blood
Vitamins|Vitamin B1|Thiamine;Vitamin B1 (Thiamine)|nmol/L|10|500|the amount of vitamin B1 (thiamine) in blood
Vitamins|Vitamin B6|Pyridoxine;Vitamin B6 (Pyridoxine)|ng/mL|1|500|the amount of vitamin B6 in blood
Vitamins|Vitamin A|Retinol;Vitamin A (Retinol)|µg/dL|1|200|the amount of vitamin A in blood
Vitamins|Vitamin E|Tocopherol;Alpha Tocopherol|mg/L|1|100|the amount of vitamin E in blood
Vitamins|Vitamin C|Ascorbic Acid;Vitamin C (Ascorbic Acid)|mg/dL|0|10|the amount of vitamin C in blood
Vitamins|Homocysteine|Serum Homocysteine;Homocysteine Total;Homocysteine (Serum);HCY|µmol/L|1|200|the amount of the amino acid homocysteine in blood
Vitamins|Zinc|Serum Zinc;Zinc (Serum);Zn|µg/dL|10|400|the amount of zinc in blood
Vitamins|Copper|Serum Copper;Cu|µg/dL|10|500|the amount of copper in blood
Vitamins|Selenium|Serum Selenium|µg/L|10|500|the amount of selenium in blood
# ---------------- Iron ----------------
Iron Studies|Serum Iron|Iron;Iron Serum;S. Iron;Iron (Serum);Iron, Serum;Fe|µg/dL|1|1000|the amount of iron in blood serum
Iron Studies|TIBC|Total Iron Binding Capacity;Total Iron Binding Capacity (TIBC);Iron Binding Capacity|µg/dL|50|1000|the total capacity of blood proteins to bind iron
Iron Studies|UIBC|Unsaturated Iron Binding Capacity;Unsaturated Iron Binding Capacity (UIBC)|µg/dL|10|800|the part of iron-binding capacity not currently used
Iron Studies|Transferrin Saturation|TSAT;Transferrin Sat;% Saturation;Iron Saturation;Transferrin Saturation (%)|%|1|120|the percentage of transferrin that is carrying iron
Iron Studies|Transferrin|Serum Transferrin|mg/dL|50|600|the amount of transferrin, the iron-carrying protein
Iron Studies|Ferritin|Serum Ferritin;S. Ferritin;Ferritin (Serum);Ferritin, Serum|ng/mL|1|10000|the amount of ferritin, a protein that stores iron
# ---------------- Cardiac ----------------
Cardiac Markers|Troponin I|Troponin-I;TnI;Trop I;Cardiac Troponin I;hs Troponin I;Troponin I (hs)|ng/mL|0|1000|the amount of troponin I, a heart muscle protein
Cardiac Markers|Troponin T|Troponin-T;TnT;Trop T;Cardiac Troponin T;hs Troponin T;Troponin T (hs)|ng/L|0|50000|the amount of troponin T, a heart muscle protein
Cardiac Markers|CK-MB|CKMB;CK MB;Creatine Kinase MB;CPK-MB;CPK MB|ng/mL|0|500|the amount of the MB form of creatine kinase
Cardiac Markers|CPK|CK;Creatine Kinase;CPK Total;Creatine Phosphokinase;CK Total|U/L|5|50000|the level of the enzyme creatine kinase
Cardiac Markers|NT-proBNP|NT proBNP;NTproBNP;BNP;NT-Pro BNP;Pro BNP|pg/mL|0|100000|the amount of a peptide released by the heart
Cardiac Markers|hs-CRP|hsCRP;High Sensitivity CRP;CRP High Sensitivity;hs CRP;C-Reactive Protein (hs);CRP (hs);High Sensitivity C-Reactive Protein|mg/L|0|500|the amount of C-reactive protein measured with a high-sensitivity method
Cardiac Markers|Myoglobin|Serum Myoglobin|ng/mL|0|5000|the amount of myoglobin, a muscle protein
# ---------------- Inflammation / autoimmune ----------------
Inflammation|CRP|C-Reactive Protein;C Reactive Protein;CRP Quantitative;CRP (Quantitative);C.R.P.|mg/L|0|600|the amount of C-reactive protein, a marker of inflammation
Inflammation|RA Factor|Rheumatoid Factor;RF;RA Factor (Quantitative);Rheumatoid Factor (RF);RF Quantitative|IU/mL|0|2000|the level of rheumatoid factor in blood
Inflammation|ASO Titre|ASO;Anti Streptolysin O;ASLO;ASO Titer;Anti-Streptolysin O Titre|IU/mL|0|3000|the level of antibodies against streptolysin O
Inflammation|Anti-CCP|Anti CCP;CCP Antibody;Anti Cyclic Citrullinated Peptide;Anti-CCP Antibodies;Anti CCP Antibody|U/mL|0|5000|the level of antibodies against cyclic citrullinated peptide
Inflammation|Procalcitonin|PCT Procalcitonin;Serum Procalcitonin|ng/mL|0|500|the amount of procalcitonin in blood
Inflammation|IL-6|Interleukin 6;Interleukin-6|pg/mL|0|5000|the amount of interleukin-6 in blood
Inflammation|ANA Titre|ANA Titer;Antinuclear Antibody Titre|ratio|0|10000|the titre of antinuclear antibodies
Inflammation|Complement C3|C3;Serum C3|mg/dL|10|400|the amount of complement protein C3
Inflammation|Complement C4|C4;Serum C4|mg/dL|1|150|the amount of complement protein C4
Inflammation|Immunoglobulin E|IgE;Total IgE;IgE Total;Serum IgE|IU/mL|0|20000|the total amount of immunoglobulin E antibodies
Inflammation|Immunoglobulin G|IgG;Serum IgG|mg/dL|50|5000|the amount of immunoglobulin G antibodies
Inflammation|Immunoglobulin A|IgA;Serum IgA|mg/dL|5|2000|the amount of immunoglobulin A antibodies
Inflammation|Immunoglobulin M|IgM;Serum IgM|mg/dL|5|1000|the amount of immunoglobulin M antibodies
# ---------------- Hormones ----------------
Hormones|Cortisol|Serum Cortisol;Cortisol (Serum);Cortisol AM;Cortisol (Morning);Cortisol Morning|µg/dL|0.1|100|the amount of the hormone cortisol in blood
Hormones|Testosterone|Total Testosterone;Testosterone Total;Serum Testosterone;Testosterone (Total)|ng/dL|1|3000|the total amount of testosterone in blood
Hormones|Free Testosterone|Testosterone Free|pg/mL|0.1|500|the unbound (free) form of testosterone
Hormones|Estradiol|E2;Oestradiol;Estradiol (E2);Serum Estradiol|pg/mL|1|5000|the amount of the hormone estradiol in blood
Hormones|Progesterone|Serum Progesterone;Progesterone (P4)|ng/mL|0|200|the amount of the hormone progesterone in blood
Hormones|FSH|Follicle Stimulating Hormone;Follicle Stimulating Hormone (FSH);Serum FSH|mIU/mL|0.1|200|the amount of follicle-stimulating hormone in blood
Hormones|LH|Luteinizing Hormone;Luteinising Hormone;Luteinizing Hormone (LH);Serum LH|mIU/mL|0.1|200|the amount of luteinising hormone in blood
Hormones|Prolactin|PRL;Serum Prolactin;Prolactin (PRL)|ng/mL|0.5|500|the amount of the hormone prolactin in blood
Hormones|DHEA-S|DHEAS;DHEA Sulphate;DHEA Sulfate;Dehydroepiandrosterone Sulfate|µg/dL|1|2000|the amount of DHEA sulfate, an adrenal hormone
Hormones|AMH|Anti Mullerian Hormone;Anti-Mullerian Hormone;AMH (Anti Mullerian Hormone)|ng/mL|0|100|the amount of anti-Mullerian hormone in blood
Hormones|Beta hCG|Beta-hCG;β-hCG;HCG;Beta HCG;hCG Quantitative;Total Beta hCG;B-hCG|mIU/mL|0|1000000|the amount of the pregnancy hormone hCG in blood
Hormones|PTH|Parathyroid Hormone;Intact PTH;iPTH;Parathormone;PTH Intact|pg/mL|1|3000|the amount of parathyroid hormone in blood
Hormones|Growth Hormone|GH;hGH;Human Growth Hormone;Serum Growth Hormone|ng/mL|0|200|the amount of growth hormone in blood
Hormones|IGF-1|IGF 1;Insulin Like Growth Factor 1;Somatomedin C|ng/mL|10|1500|the amount of insulin-like growth factor 1 in blood
Hormones|17-OH Progesterone|17 OH Progesterone;17-Hydroxyprogesterone;17-OHP|ng/mL|0|200|the amount of 17-hydroxyprogesterone in blood
Hormones|SHBG|Sex Hormone Binding Globulin|nmol/L|1|500|the amount of sex hormone-binding globulin
Hormones|ACTH|Adrenocorticotropic Hormone;ACTH (Plasma)|pg/mL|0|2000|the amount of adrenocorticotropic hormone in blood
# ---------------- Tumour markers ----------------
Tumour Markers|PSA Total|Total PSA;PSA;Prostate Specific Antigen;PSA (Total);Prostate Specific Antigen (PSA);PSA, Total|ng/mL|0|10000|the amount of prostate-specific antigen in blood
Tumour Markers|PSA Free|Free PSA;PSA (Free);PSA, Free|ng/mL|0|1000|the free (unbound) fraction of prostate-specific antigen
Tumour Markers|Free/Total PSA Ratio|Free PSA/Total PSA Ratio;PSA Free/Total Ratio;% Free PSA|%|0|100|the proportion of PSA that is free
Tumour Markers|CEA|Carcinoembryonic Antigen;CEA (Carcinoembryonic Antigen)|ng/mL|0|10000|the amount of carcinoembryonic antigen in blood
Tumour Markers|AFP|Alpha Fetoprotein;Alpha-Fetoprotein;AFP (Alpha Fetoprotein);Alpha Feto Protein|ng/mL|0|100000|the amount of alpha-fetoprotein in blood
Tumour Markers|CA 125|CA-125;CA125;Cancer Antigen 125|U/mL|0|100000|the amount of cancer antigen 125 in blood
Tumour Markers|CA 19-9|CA19-9;CA 19.9;Cancer Antigen 19-9|U/mL|0|1000000|the amount of cancer antigen 19-9 in blood
Tumour Markers|CA 15-3|CA15-3;Cancer Antigen 15-3|U/mL|0|100000|the amount of cancer antigen 15-3 in blood
# ---------------- Pancreas ----------------
Pancreatic Enzymes|Amylase|Serum Amylase;Amylase (Serum);Amylase Total;S. Amylase|U/L|1|5000|the level of the enzyme amylase in blood
Pancreatic Enzymes|Lipase|Serum Lipase;Lipase (Serum);S. Lipase|U/L|1|5000|the level of the enzyme lipase in blood
# ---------------- Urine routine: physical ----------------
Urine Routine|Urine Colour|Colour;Color;Urine Color;Colour (Urine);Physical Colour|q|||the colour of the urine sample
Urine Routine|Urine Appearance|Appearance;Transparency;Appearance (Urine);Turbidity|q|||the clarity of the urine sample
Urine Routine|Urine Volume|Volume;Quantity;Volume (Urine)|mL|1|5000|the volume of the urine sample received
Urine Routine|Urine Specific Gravity|Specific Gravity;Sp. Gravity;Sp Gravity;SG;Specific Gravity (Urine);Urine SG|ratio|1.0|1.1|how concentrated the urine is compared with water
Urine Routine|Urine pH|pH;Reaction;Reaction (pH);Urine Reaction;pH (Urine);Reaction pH|ratio|3|10|how acidic or alkaline the urine is
Urine Routine|Urine Protein|Protein;Albumin (Urine);Protein (Urine);Urine Albumin Qualitative;Urinary Protein|q|||whether protein is present in the urine
Urine Routine|Urine Glucose|Glucose (Urine);Sugar;Urine Sugar;Glucose Urine;Urinary Glucose|q|||whether glucose is present in the urine
Urine Routine|Urine Ketones|Ketones;Ketone Bodies;Ketone;Acetone;Urine Ketone Bodies|q|||whether ketone bodies are present in the urine
Urine Routine|Urine Bilirubin|Bilirubin (Urine);Bile Pigments;Bile Pigment;Bilirubin Urine|q|||whether bilirubin is present in the urine
Urine Routine|Urine Urobilinogen|Urobilinogen;Urobilinogen (Urine);Bile Salts|q|||whether urobilinogen is present in the urine
Urine Routine|Urine Nitrite|Nitrite;Nitrites;Nitrite (Urine)|q|||whether nitrite is present in the urine
Urine Routine|Urine Leucocyte Esterase|Leucocyte Esterase;Leukocyte Esterase;Leukocytes (Urine);Leucocytes;Urine Leukocytes|q|||whether the enzyme leucocyte esterase is present in the urine
Urine Routine|Urine Blood|Blood;Blood (Urine);Occult Blood;Urine Occult Blood|q|||whether blood is present in the urine
Urine Routine|Urine Pus Cells|Pus Cells;Pus Cells (Urine);WBC (Urine);Leucocytes (Pus Cells);Pus Cell;WBCs;Pus Cells/HPF|/hpf|0|1000|the number of white cells (pus cells) seen under the microscope per high-power field
Urine Routine|Urine RBC|Red Blood Cells (Urine);RBC (Urine);Urine Red Cells;RBCs;R.B.C.|/hpf|0|1000|the number of red cells seen under the microscope per high-power field
Urine Routine|Urine Epithelial Cells|Epithelial Cells;Epithelial Cells (Urine);Epithelial Cell;Squamous Epithelial Cells;Epith. Cells|/hpf|0|1000|the number of epithelial cells seen under the microscope per high-power field
Urine Routine|Urine Casts|Casts;Cast;Casts (Urine)|q|||whether casts are seen under the microscope
Urine Routine|Urine Crystals|Crystals;Crystal;Crystals (Urine)|q|||whether crystals are seen under the microscope
Urine Routine|Urine Bacteria|Bacteria;Bacteria (Urine)|q|||whether bacteria are seen under the microscope
Urine Routine|Urine Yeast|Yeast Cells;Yeast;Budding Yeast Cells|q|||whether yeast cells are seen under the microscope
Urine Routine|Urine Mucus|Mucus;Mucus Threads|q|||whether mucus is seen under the microscope
Urine Routine|Urine Spermatozoa|Spermatozoa;Sperms|q|||whether spermatozoa are seen under the microscope
Urine Routine|Urine Amorphous Material|Amorphous Deposits;Amorphous Urates;Amorphous Phosphates|q|||whether amorphous material is seen under the microscope
Urine Routine|Urine Trichomonas|Trichomonas;Trichomonas Vaginalis|q|||whether trichomonas is seen under the microscope
Urine Routine|Urine Deposits|Deposits;Deposit|q|||the type of deposit seen in the urine
Urine Routine|Urine Odour|Odour;Odor|q|||the smell of the urine sample
Urine Routine|Urine Protein/Creatinine Ratio|PCR Urine;Urine Protein Creatinine Ratio;Protein Creatinine Ratio|mg/g|0|20000|the amount of urine protein relative to urine creatinine
Urine Routine|24 Hr Urine Protein|Urine Protein 24 Hours;24 Hour Urine Protein;Protein 24 Hr Urine;24 Hrs Urine Protein|mg/24h|0|50000|the amount of protein passed in urine over 24 hours
Urine Routine|24 Hr Urine Volume|Urine Volume 24 Hours;24 Hour Urine Volume;24 Hrs Urine Volume|mL|50|10000|the total urine volume passed in 24 hours
# ---------------- Serology / infection (qualitative) ----------------
Serology|HIV I & II|HIV;HIV 1 & 2;HIV 1/2 Antibody;HIV Antibodies;Anti HIV 1 & 2;HIV I/II;HIV 1 and 2 Antibodies;HIV Antibody|q|||whether antibodies to HIV are detected
Serology|HBsAg|Hepatitis B Surface Antigen;HBs Ag;HBsAg (Hepatitis B Surface Antigen);Hepatitis B Surface Antigen (HBsAg)|q|||whether hepatitis B surface antigen is detected
Serology|Anti-HCV|Hepatitis C Antibody;HCV;Anti HCV;HCV Antibody;Hepatitis C Virus Antibody;Anti-HCV Antibodies|q|||whether antibodies to hepatitis C virus are detected
Serology|Anti-HBs|Hepatitis B Surface Antibody;Anti HBs;HBs Antibody|q|||whether antibodies to hepatitis B surface antigen are detected
Serology|VDRL|VDRL Test;RPR;VDRL (Syphilis);Syphilis Screen|q|||the result of a screening test for syphilis antibodies
Serology|Dengue NS1 Antigen|Dengue NS1;NS1 Antigen;Dengue Antigen;Dengue NS1 Ag|q|||whether dengue NS1 antigen is detected
Serology|Dengue IgM|Dengue IgM Antibody;Dengue Antibody IgM|q|||whether dengue IgM antibodies are detected
Serology|Dengue IgG|Dengue IgG Antibody;Dengue Antibody IgG|q|||whether dengue IgG antibodies are detected
Serology|Malaria Antigen|Malaria Parasite;MP;Malaria Parasite (MP);Malaria Antigen Test;Malarial Parasite;MP Smear;Malaria Rapid Test|q|||whether malaria antigen or parasite is detected
Serology|Typhidot IgM|Typhidot;Typhoid IgM;Salmonella Typhi IgM|q|||whether typhoid IgM antibodies are detected
Serology|Widal Test|Widal;Widal (Slide Agglutination)|q|||the result of the Widal agglutination test
Serology|Widal TO|S. Typhi O;Salmonella Typhi O;Widal O;Typhi O|ratio|0|10000|the titre of antibodies against Salmonella O antigen
Serology|Widal TH|S. Typhi H;Salmonella Typhi H;Widal H;Typhi H|ratio|0|10000|the titre of antibodies against Salmonella H antigen
Serology|H. pylori Antibody|H Pylori;Helicobacter Pylori Antibody;H. Pylori IgG;H Pylori IgG|q|||whether antibodies to Helicobacter pylori are detected
Serology|ANA|Antinuclear Antibody;ANA (IFA);ANA Screening;ANA Immunofluorescence|q|||whether antinuclear antibodies are detected
Serology|Rheumatoid Factor Qualitative|RF Qualitative;RA Test;RA Qualitative|q|||whether rheumatoid factor is detected
Serology|COVID-19 Antibody|SARS-CoV-2 Antibody;SARS CoV 2 IgG;COVID IgG|q|||whether antibodies to SARS-CoV-2 are detected
Serology|Chikungunya IgM|Chikungunya Antibody IgM|q|||whether chikungunya IgM antibodies are detected
Serology|Blood Group|ABO Group;ABO Blood Group;Blood Group (ABO);ABO Grouping|q|||the ABO blood group
Serology|Rh Factor|Rh Type;Rh Typing;RH Factor;Rh (D) Type;Rh Group;Rh D|q|||the Rh (D) blood group status
Serology|Stool Occult Blood|Occult Blood (Stool);Stool for Occult Blood;FOBT|q|||whether hidden blood is detected in stool
Serology|Pregnancy Test (Urine)|UPT;Urine Pregnancy Test;Pregnancy Test|q|||whether hCG is detected in urine
# ---------------- Misc chemistry / bone ----------------
Bone & Minerals|Alkaline Phosphatase (Bone)|Bone ALP;Bone Specific ALP|µg/L|0|500|the bone-specific form of alkaline phosphatase
Bone & Minerals|Calcium (Urine 24 Hr)|24 Hr Urine Calcium;Urine Calcium 24 Hours|mg/24h|0|2000|the amount of calcium passed in urine over 24 hours
Bone & Minerals|Osteocalcin|Serum Osteocalcin|ng/mL|0|500|the amount of osteocalcin, a bone protein
Bone & Minerals|CTX|Beta CrossLaps;Beta-CTX;Serum CTX|ng/mL|0|10|the amount of a collagen breakdown product (CTX) in blood
Bone & Minerals|P1NP|PINP;Procollagen Type 1 N-Terminal Propeptide|ng/mL|0|2000|the amount of a collagen formation marker (P1NP) in blood
Misc Chemistry|Lactate|Lactic Acid;Blood Lactate;Serum Lactate|mmol/L|0.1|30|the amount of lactate in blood
Misc Chemistry|Ammonia|Blood Ammonia;Plasma Ammonia|µg/dL|5|1000|the amount of ammonia in blood
Misc Chemistry|Ceruloplasmin|Serum Ceruloplasmin|mg/dL|1|100|the amount of the copper-carrying protein ceruloplasmin
Misc Chemistry|Lead|Blood Lead;Lead (Blood)|µg/dL|0|200|the amount of lead in blood
Misc Chemistry|Acid Phosphatase|ACP;Total Acid Phosphatase|U/L|0|100|the level of the enzyme acid phosphatase
Misc Chemistry|Total Acid Phosphatase Prostatic|Prostatic Acid Phosphatase|U/L|0|100|the prostatic form of acid phosphatase
Blood Gases|pH (Blood)|Blood pH;Arterial pH;pH Arterial|ratio|6.5|8|how acidic or alkaline the blood is
Blood Gases|pCO2|PCO2;Partial Pressure CO2;Carbon Dioxide Partial Pressure|mmHg|5|150|the partial pressure of carbon dioxide in blood
Blood Gases|pO2|PO2;Partial Pressure O2;Oxygen Partial Pressure|mmHg|10|700|the partial pressure of oxygen in blood
Blood Gases|SpO2|Oxygen Saturation;O2 Saturation;sO2;Arterial Oxygen Saturation|%|30|100|the percentage of haemoglobin carrying oxygen
Blood Gases|Base Excess|BE;Base Excess (BE);BEecf|mmol/L|-40|40|a calculated measure of the blood's buffer base
Blood Gases|HCO3 (Blood Gas)|Actual Bicarbonate;HCO3 Actual|mmol/L|2|60|the bicarbonate level calculated from the blood gas
# ---------------- Stool / body fluids (quantitative only) ----------------
Stool Routine|Stool Colour|Stool Color|q|||the colour of the stool sample
Stool Routine|Stool Consistency|Consistency|q|||the consistency of the stool sample
Stool Routine|Stool Mucus|Mucus (Stool)|q|||whether mucus is seen in the stool
Stool Routine|Stool Pus Cells|Pus Cells (Stool)|/hpf|0|1000|the number of pus cells seen in stool per high-power field
Stool Routine|Stool RBC|RBC (Stool);Red Blood Cells (Stool)|/hpf|0|1000|the number of red cells seen in stool per high-power field
Stool Routine|Stool Ova|Ova;Ova & Cysts;Ova/Cyst;Ova and Cyst|q|||whether parasite eggs or cysts are seen in stool
Stool Routine|Stool Reaction|Reaction (Stool);Stool pH|q|||the reaction of the stool sample
# ---------------- Semen ----------------
Semen Analysis|Semen Volume|Volume (Semen);Semen Quantity|mL|0|20|the volume of the semen sample
Semen Analysis|Sperm Concentration|Sperm Count;Total Sperm Count;Sperm Count (Concentration);Sperm Density|million/mL|0|1000|the number of sperm per millilitre of semen
Semen Analysis|Sperm Motility|Total Motility;Motility;Progressive Motility|%|0|100|the percentage of sperm that move
Semen Analysis|Sperm Morphology|Normal Forms;Normal Morphology;Morphology|%|0|100|the percentage of sperm with normal shape
# ---------------- Additional common chemistry ----------------
Diabetes|Glucose (CSF)|CSF Glucose|mg/dL|5|500|the amount of glucose in cerebrospinal fluid
Kidney Function Test|Urea (Urine)|Urine Urea|mg/dL|1|5000|the amount of urea in urine
Kidney Function Test|Sodium (Urine)|Urine Sodium|mmol/L|1|500|the amount of sodium in urine
Kidney Function Test|Potassium (Urine)|Urine Potassium|mmol/L|1|300|the amount of potassium in urine
Kidney Function Test|Chloride (Urine)|Urine Chloride|mmol/L|1|500|the amount of chloride in urine
Kidney Function Test|Uric Acid (Urine)|Urine Uric Acid|mg/dL|1|500|the amount of uric acid in urine
Kidney Function Test|Creatinine Clearance|CrCl;Creatinine Clearance (Calculated)|mL/min|1|300|an estimate of the volume of blood cleared of creatinine per minute
Liver Function Test|Bile Acids|Serum Bile Acids;Total Bile Acids|µmol/L|0|500|the amount of bile acids in blood
Liver Function Test|5' Nucleotidase|5 Nucleotidase;5-Nucleotidase|U/L|0|200|the level of the enzyme 5'-nucleotidase
Liver Function Test|Cholinesterase|Pseudocholinesterase;Serum Cholinesterase|U/L|100|20000|the level of the enzyme cholinesterase
Hormones|Aldosterone|Serum Aldosterone|ng/dL|0|200|the amount of the hormone aldosterone
Hormones|Renin|Plasma Renin Activity;PRA;Renin Activity|ng/mL/hr|0|100|the activity of the enzyme renin
Hormones|Calcitonin|Serum Calcitonin|pg/mL|0|10000|the amount of the hormone calcitonin
Hormones|Androstenedione|Delta-4 Androstenedione;A4|ng/mL|0|50|the amount of androstenedione, a sex hormone precursor
Hormones|Inhibin B|Serum Inhibin B|pg/mL|0|1000|the amount of inhibin B in blood
Hormones|Vitamin D (1,25-OH)|1,25 Dihydroxy Vitamin D;1 25 OH Vitamin D;Calcitriol|pg/mL|1|300|the amount of the active form of vitamin D
Hormones|Free Cortisol (Urine)|Urine Free Cortisol;24 Hr Urine Cortisol|µg/24h|0|1000|the amount of free cortisol in urine
Hormones|Metanephrines|Plasma Metanephrines|pg/mL|0|5000|the amount of metanephrines in plasma
Inflammation|Anti-dsDNA|Anti dsDNA;Anti Double Stranded DNA;dsDNA Antibody|IU/mL|0|5000|the level of antibodies against double-stranded DNA
Inflammation|Anti-Cardiolipin IgG|ACA IgG;Anticardiolipin Antibody IgG|GPL|0|500|the level of IgG antibodies against cardiolipin
Inflammation|Anti-Cardiolipin IgM|ACA IgM;Anticardiolipin Antibody IgM|MPL|0|500|the level of IgM antibodies against cardiolipin
Inflammation|Anti-tTG IgA|Tissue Transglutaminase IgA;Anti Tissue Transglutaminase IgA;tTG IgA|U/mL|0|1000|the level of IgA antibodies against tissue transglutaminase
Inflammation|HLA-B27|HLA B27|q|||whether HLA-B27 is detected
Inflammation|Ferritin (Inflammation)|Ferritin Quantitative|ng/mL|1|100000|the amount of ferritin measured as an inflammation marker
Inflammation|Alpha-1 Antitrypsin|Alpha 1 Antitrypsin;A1AT|mg/dL|10|1000|the amount of alpha-1 antitrypsin
Inflammation|Haptoglobin|Serum Haptoglobin|mg/dL|1|500|the amount of the protein haptoglobin
Infection|Hepatitis B Core Antibody|Anti HBc;Anti-HBc Total;HBc Antibody Total|q|||whether hepatitis B core antibodies are detected
Infection|HBeAg|Hepatitis B e Antigen;HBe Ag|q|||whether hepatitis B e antigen is detected
Infection|Anti-HAV IgM|Hepatitis A IgM;HAV IgM|q|||whether hepatitis A IgM antibodies are detected
Infection|Anti-HEV IgM|Hepatitis E IgM;HEV IgM|q|||whether hepatitis E IgM antibodies are detected
Infection|CMV IgM|Cytomegalovirus IgM|q|||whether cytomegalovirus IgM antibodies are detected
Infection|CMV IgG|Cytomegalovirus IgG|q|||whether cytomegalovirus IgG antibodies are detected
Infection|Rubella IgG|Rubella Antibody IgG|IU/mL|0|1000|the level of IgG antibodies against rubella virus
Infection|Toxoplasma IgG|Toxoplasma Antibody IgG|IU/mL|0|1000|the level of IgG antibodies against Toxoplasma
Infection|Mantoux Test|Tuberculin Skin Test;TST;Mantoux|mm|0|50|the size of the skin reaction to a tuberculin test
Infection|Quantiferon TB|QuantiFERON TB Gold;TB Gold;Interferon Gamma Release Assay;IGRA|q|||the result of an interferon-gamma release assay
Infection|AFB Smear|AFB;Acid Fast Bacilli;AFB Stain;Sputum AFB|q|||whether acid-fast bacilli are seen
Infection|Culture & Sensitivity|Culture;Blood Culture;Urine Culture;Culture Result|q|||the result of a microbiology culture
Infection|Peripheral Smear|Peripheral Blood Smear;PS;Blood Smear;PBF;Peripheral Blood Film|q|||the description of blood cells seen under the microscope
Infection|Microfilaria|Microfilariae;Microfilaria Detection|q|||whether microfilariae are seen in blood
Infection|Procalcitonin Qualitative|PCT Qualitative|q|||whether procalcitonin is above a screening cut-off
# ---------------- Additional entries ----------------
Complete Blood Count|Mean Platelet Volume Ratio|MPV/PLT Ratio|ratio|0|100|the ratio of mean platelet volume to platelet count
Complete Blood Count|Total Eosinophil Count|TEC;Eosinophil Count Total;Absolute Eosinophil Count (Total)|/cumm|0|20000|the total number of eosinophils per volume of blood
Complete Blood Count|Haemoglobin A2|HbA2;Hb A2;Haemoglobin A2 (HbA2)|%|0|20|the percentage of haemoglobin A2 on haemoglobin electrophoresis
Complete Blood Count|Foetal Haemoglobin|HbF;Hb F;Fetal Haemoglobin;Haemoglobin F|%|0|100|the percentage of foetal haemoglobin
Complete Blood Count|Haemoglobin A|HbA;Hb A;Haemoglobin A (HbA)|%|0|100|the percentage of adult haemoglobin A
Complete Blood Count|Sickling Test|Sickle Cell Test;Sickling|q|||whether sickle-shaped red cells are induced in the sample
Complete Blood Count|G6PD|G6PD Quantitative;Glucose-6-Phosphate Dehydrogenase;G-6-PD|U/g Hb|0|50|the level of the enzyme G6PD in red blood cells
Coagulation|Thrombin Time|TT;Thrombin Time (TT)|sec|5|100|the time plasma takes to clot after thrombin is added
Coagulation|Factor VIII|Factor VIII Assay;Factor 8|%|0|500|the activity of clotting factor VIII
Coagulation|Protein C|Protein C Activity|%|0|300|the activity of protein C
Coagulation|Protein S|Protein S Activity|%|0|300|the activity of protein S
Coagulation|Antithrombin III|AT III;Antithrombin Activity|%|0|300|the activity of antithrombin III
Lipid Profile|Remnant Cholesterol|Remnant Chol|mg/dL|0|200|the cholesterol carried by remnant lipoprotein particles
Lipid Profile|Small Dense LDL|sdLDL|mg/dL|0|200|the cholesterol in small dense LDL particles
Thyroid Profile|Reverse T3|rT3|ng/dL|0|500|the amount of reverse triiodothyronine
Thyroid Profile|TSH Receptor Antibody|TRAb;TSH Receptor Antibodies;Anti TSH Receptor Antibody|IU/L|0|100|the level of antibodies against the TSH receptor
Diabetes|Glucose 1 Hr (OGTT)|OGTT 1 Hour;Glucose 1 Hour;GTT 1 Hr|mg/dL|20|900|the glucose level one hour after a glucose load
Diabetes|Glucose 2 Hr (OGTT)|OGTT 2 Hour;Glucose 2 Hour;GTT 2 Hr;Glucose 2 Hrs|mg/dL|20|900|the glucose level two hours after a glucose load
Diabetes|Glucose Fasting (OGTT)|OGTT Fasting;GTT Fasting|mg/dL|20|900|the fasting glucose measured at the start of a glucose tolerance test
Diabetes|1,5-Anhydroglucitol|1 5 AG;1,5 AG|µg/mL|0|100|the amount of 1,5-anhydroglucitol in blood
Diabetes|GAD Antibody|Anti GAD;GAD65 Antibody;Anti-GAD65|IU/mL|0|1000|the level of antibodies against glutamic acid decarboxylase
Kidney Function Test|Beta-2 Microglobulin|B2 Microglobulin;Beta 2 Microglobulin|mg/L|0|50|the amount of beta-2 microglobulin
Kidney Function Test|NGAL|Neutrophil Gelatinase Associated Lipocalin|ng/mL|0|2000|the amount of NGAL, a small protein released by the kidney
Liver Function Test|Prealbumin|Transthyretin|mg/dL|1|100|the amount of prealbumin (transthyretin)
Vitamins|Vitamin K|Vitamin K1;Phylloquinone|ng/mL|0|20|the amount of vitamin K in blood
Vitamins|Methylmalonic Acid|MMA;Serum MMA|nmol/L|0|5000|the amount of methylmalonic acid in blood
Vitamins|Biotin|Vitamin B7|ng/L|0|2000|the amount of biotin in blood
""".strip()

PCT_ABS = {
    "Neutrophils": "Absolute Neutrophil Count",
    "Lymphocytes": "Absolute Lymphocyte Count",
    "Monocytes": "Absolute Monocyte Count",
    "Eosinophils": "Absolute Eosinophil Count",
    "Basophils": "Absolute Basophil Count",
    "Immature Granulocytes": "Absolute Immature Granulocytes",
}


def build() -> tuple[dict, dict]:
    params = []
    glossary: dict[str, str] = {}
    seen: set[str] = set()
    for line in TABLE.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) != 7:
            raise SystemExit(f"bad row ({len(parts)} fields): {line[:80]}")
        panel, name, syns, unit, pmin, pmax, phrase = parts
        if name in seen:
            raise SystemExit(f"duplicate canonical name: {name}")
        seen.add(name)
        qual = unit == "q"
        entry = {
            "name": name,
            "panel": panel,
            "synonyms": [s.strip() for s in syns.split(";") if s.strip()],
            "type": "qualitative" if qual else "numeric",
            "unit": "" if qual else unit,
        }
        if not qual:
            entry["plausible_min"] = float(pmin)
            entry["plausible_max"] = float(pmax)
        params.append(entry)
        glossary[name] = f"Measures {phrase}."
    data = {"version": 1, "count": len(params), "pct_abs_pairs": PCT_ABS, "parameters": params}
    return data, {"_note": "Plain-language descriptions of what each test measures. No causes, no advice.", "entries": glossary}


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "data"
    p, g = build()
    (out / "parameters.json").write_text(json.dumps(p, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "glossary.json").write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"parameters: {p['count']}  glossary entries: {len(g['entries'])}")
