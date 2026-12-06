# POL-04 Inventory Management & Provisioning Policy
Owner: Chief Operating Officer & CFO | Version 1.8 | Effective 1 January 2026

## 1. Stock holding targets
Stock is held at the minimum level required to meet service targets. Days inventory outstanding (DIO) is monitored by business unit.
THRESHOLD dio_target_equipment_days = 100 | Target days of inventory for the Heavy Equipment Sales unit.
THRESHOLD dio_target_spares_days = 140 | Target days of inventory for the Spare Parts unit.
THRESHOLD inventory_over_180_days_max = 25 % | Stock without movement for more than 180 days should not exceed this share of inventory value.

## 2. Slow-moving and obsolete stock provision
Provision matrix by days since last movement (net realisable value test): 0-90 days 0%, 91-180 days 5%, 181-365 days 25%, over 365 days 60%. Items over 365 days are reviewed monthly for disposal, return to supplier or rework. Provisions below the matrix result require CFO explanation.
THRESHOLD inventory_provision_cover_min = 5 % | The provision should cover at least this share of gross inventory.

## 3. Stock counts
A full physical count is performed twice a year, with monthly cycle counts of the 20 highest-value items. Differences above 0.5% of value are investigated.
