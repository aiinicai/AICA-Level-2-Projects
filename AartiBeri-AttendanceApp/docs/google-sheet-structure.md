# Google Sheet structure (headings only, no data)

Two Google Sheets are used. Create them empty and type the headings below into row 1 of each tab, with the **exact spelling**: the workflow matches by column name.

## Sheet 1: "AB Attendance"

### Tab `Config`
| Key | Value |
|---|---|
Rows (one per setting): `Timezone`, `GraceMin`, `HalfDayHours`, `RadiusM`, `WeekOff`, `AdminEmails`, `OfficeLat`, `OfficeLng`.
Values are set by you; the office location, radius and grace period can also be changed from the Admin screen of the app.

### Tab `Employees`
| EmployeeID | Name | Role | ShiftStart | PIN_Hash | DeviceID | Active | Mobile | RegisteredOn |
|---|---|---|---|---|---|---|---|---|
- `Role`: Staff or Admin. `ShiftStart`: HH:MM.
- `Active`: Yes for approved staff, with separate states for pending and rejected registrations.
- `PIN_Hash` is a salted hash, never a plain PIN.
- `EmployeeID` is allotted automatically by the workflow (AB01, AB02, …) based on the row number. Add the first person only through the app, not by hand.

### Tab `Attendance`
| Date | EmployeeID | Name | InTime | OutTime | Hours | InLat | InLng | InDistance_m | Status |
|---|---|---|---|---|---|---|---|---|---|
`Status` is one of Present, Late, Half day.

### Tab `Holidays`
| Date | Name | Type | OriginalType |
|---|---|---|---|
`Type` is Gazetted, Office closed or Working. `OriginalType` remembers the original type when a holiday is turned into a working day.

### Tab `AdminLog`
| Timestamp | AdminID | Action | Details |
|---|---|---|---|

## Sheet 2: "AB Leave Ledger"

Single tab (the workflow reads the first tab, which Google names `Untitled` or `Sheet1`; rename it consistently in the workflow if you change it).

| AppliedOn | Days | DecidedBy | DecidedOn | EmployeeID | FromDate | HalfDay | Name | Note | Reason | RequestID | Status | ToDate | Type |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
- `Type`: Leave, or Credit for balance entries set by an admin.
- `Status`: Pending, Approved, Rejected or Cancelled.
