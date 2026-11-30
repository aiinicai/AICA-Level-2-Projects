# PF ECR Generator

**Desktop application to prepare the monthly EPFO ECR file from clients' wage registers**

Submitted by: CA Amit T. Shah, Amit T Shah & Co., Chartered Accountants
Course: AICA Level 2, Batch 99

## Demo video

[Watch the demonstration]

https://drive.google.com/drive/folders/1nPCnRONNQy_fZbfaYUSRarZgbnzg_zC9?usp=drive_link

## Problem

A CA firm handling PF compliance receives wage data from many clients, each in its own format. Preparing the ECR text file manually takes time, and small errors can lead to rejection on the EPFO Unified Portal.

## What the application does

- Maintains an Employer master; the employer is selected from a drop-down
- Reads wage data from Excel, finding columns even where their position differs
- Auto-corrects common spelling and clerical errors in column headings
- Calculates PF contribution on the wage ceiling
- Calculates NCP days as 26 working days minus days present
- Provides a tick option for members aged 58 and above (no EPS contribution)
- Generates the ECR text file for upload on the Unified Portal
- Saves a PF Excel statement in the standard ECRSheet_1 layout
- Generates the wage register, attendance register and monthly salary slips
- Records the payment date of the previous month's PF
- Produces a year-end PF payment report for tax audit (Form 3CD)
- Stores data client-wise and month-wise, with automatic backup on closing

## Technology used

- Python (desktop application)
- Windows batch files for setup and launch
- AI assistance: [name of the AI tools you used]

## Requirements

- Windows computer with a D: drive (used for the data folder)
- Python installed

## How to run

1. Download or copy the project folder to your computer.
2. Double-click `SETUP.bat` (first time only).
3. Double-click `RUN.bat` to open the application.

## How to use

1. Create the employer in the Employer master.
2. Select the employer and the month.
3. Import the wage data file.
4. Review the employee details and tick members aged 58 and above.
5. Generate the ECR text file and other reports.
6. Check the figures, then upload the ECR file on the EPFO Unified Portal.

## Data privacy

No client data is included in this repository. Use only dummy employer names, employee names and UANs for testing.

## Limitations

- The user must verify the figures before uploading to the portal.
- The application prepares the file; uploading and payment are done by the user on the portal.

## Benefit

Reduces manual data preparation and the chance of errors in monthly PF filing.

https://drive.google.com/drive/folders/1nPCnRONNQy_fZbfaYUSRarZgbnzg_zC9?usp=drive_link