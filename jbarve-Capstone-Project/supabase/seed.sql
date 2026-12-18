-- Optional fictional sample data. Run once on an EMPTY database, after the migrations.
-- Dates are relative to today so the dashboard always has something to show.

insert into asset_types (name, code, fields) values
('Laptop', 'LAP', '[
  {"key":"processor","label":"Processor","type":"text","required":false},
  {"key":"ram","label":"RAM","type":"select","options":["8 GB","16 GB","32 GB"],"required":true},
  {"key":"storage","label":"Storage","type":"text","required":false},
  {"key":"operating_system","label":"Operating system","type":"text","required":false}]'),
('Desktop', 'DSK', '[
  {"key":"processor","label":"Processor","type":"text","required":false},
  {"key":"ram","label":"RAM","type":"select","options":["8 GB","16 GB","32 GB"],"required":false}]'),
('Server', 'SRV', '[
  {"key":"hostname","label":"Hostname","type":"text","required":true},
  {"key":"ip_address","label":"IP address","type":"text","required":false}]'),
('Network device', 'NET', '[
  {"key":"ports","label":"Ports","type":"number","required":false},
  {"key":"ip_address","label":"IP address","type":"text","required":false}]'),
('Printer', 'PRN', '[{"key":"colour","label":"Printing","type":"select","options":["Mono","Colour"],"required":false}]'),
('Mobile phone', 'MOB', '[{"key":"imei","label":"IMEI","type":"text","required":false}]');

insert into locations (site, building, floor, room) values
('Head Office', 'Main Building', 'Floor 1', 'Reception'),
('Head Office', 'Main Building', 'Floor 2', 'Finance'),
('Head Office', 'Main Building', 'Floor 3', 'IT Store'),
('Data Centre', 'Block A', 'Ground', 'Server Room'),
('Branch Office', 'West Wing', 'Floor 1', '');

insert into vendors (name, service_type, contact_name, phone, email) values
('Northwind Computers', 'supplier', 'Sample Contact', '000-0001', 'sales@northwind.example'),
('Contoso Networks', 'both', 'Sample Contact', '000-0002', 'help@contoso.example'),
('Fixit Services', 'service', 'Sample Contact', '000-0003', 'desk@fixit.example');

insert into people (employee_code, full_name, email, department, active) values
('E001', 'Asha Sample', 'asha@example.com', 'Finance', true),
('E002', 'Bharat Sample', 'bharat@example.com', 'Sales', true),
('E003', 'Chitra Sample', 'chitra@example.com', 'IT', true),
('E004', 'Dev Sample', 'dev@example.com', 'Operations', true),
('E005', 'Esha Sample', 'esha@example.com', 'HR', false);

-- Inserted one statement at a time so the numbers follow this order.
insert into assets (type_id, make, model, serial_number, condition, location_id, custom_values)
select t.id, d.make, d.model, d.serial, d.condition, l.id, d.custom::jsonb
from (values
  (1,  'LAP', 'Dell', 'Latitude 5440', 'SMP-DL-001', 'good', 'Finance', '{"processor":"Core i5","ram":"16 GB","storage":"512 GB SSD","operating_system":"Windows 11"}'),
  (2,  'LAP', 'Lenovo', 'ThinkPad E14', 'SMP-LN-002', 'good', 'Finance', '{"processor":"Core i5","ram":"16 GB","storage":"512 GB SSD","operating_system":"Windows 11"}'),
  (3,  'LAP', 'HP', 'ProBook 450', 'SMP-HP-003', 'fair', 'IT Store', '{"processor":"Core i3","ram":"8 GB","storage":"256 GB SSD","operating_system":"Windows 11"}'),
  (4,  'LAP', 'Dell', 'Latitude 3540', 'SMP-DL-004', 'new', 'IT Store', '{"processor":"Core i5","ram":"16 GB","storage":"512 GB SSD","operating_system":"Windows 11"}'),
  (5,  'DSK', 'HP', 'ProDesk 400', 'SMP-HP-005', 'good', 'Reception', '{"processor":"Core i5","ram":"8 GB"}'),
  (6,  'DSK', 'Dell', 'OptiPlex 3080', 'SMP-DL-006', 'poor', 'IT Store', '{"processor":"Core i3","ram":"8 GB"}'),
  (7,  'SRV', 'Dell', 'PowerEdge R450', 'SMP-DL-007', 'good', 'Server Room', '{"hostname":"srv-app-01","ip_address":"192.0.2.10"}'),
  (8,  'NET', 'Cisco', 'Catalyst 9200', 'SMP-CS-008', 'good', 'Server Room', '{"ports":48,"ip_address":"192.0.2.2"}'),
  (9,  'PRN', 'HP', 'LaserJet M428', 'SMP-HP-009', 'good', '', '{"colour":"Mono"}'),
  (10, 'MOB', 'Samsung', 'Galaxy A55', 'SMP-SG-010', 'good', '', '{"imei":"SAMPLE-IMEI"}')
) as d (n, code, make, model, serial, condition, room, custom)
join asset_types t on t.code = d.code
join locations l on l.room = d.room
order by d.n;

insert into location_moves (asset_id, to_location_id, moved_on, reason)
select id, location_id, current_date - 300, 'Initial location' from assets;

insert into purchases (asset_id, vendor_id, po_number, invoice_number, purchase_date, cost, tax, warranty_start, warranty_end)
select a.id, v.id, 'PO-' || a.id, 'INV-' || a.id, current_date - d.age, d.cost, round(d.cost * 0.18, 2),
       current_date - d.age, current_date + d.warranty_left
from (values
  ('SMP-DL-001', 'Northwind Computers', 700, 78000, 20),
  ('SMP-LN-002', 'Northwind Computers', 650, 65000, 45),
  ('SMP-HP-003', 'Northwind Computers', 900, 62000, -30),
  ('SMP-DL-004', 'Northwind Computers', 300, 71000, 800),
  ('SMP-HP-005', 'Northwind Computers', 800, 42000, 80),
  ('SMP-DL-006', 'Northwind Computers', 1800, 38000, -700),
  ('SMP-DL-007', 'Contoso Networks', 400, 385000, 700),
  ('SMP-CS-008', 'Contoso Networks', 400, 146000, 700),
  ('SMP-HP-009', 'Northwind Computers', 500, 31000, 230),
  ('SMP-SG-010', 'Northwind Computers', 310, 28000, 55)
) as d (serial, vendor, age, cost, warranty_left)
join assets a on a.serial_number = d.serial
join vendors v on v.name = d.vendor;

insert into assignments (asset_id, person_id, issued_on, returned_on, return_condition, notes)
select a.id, p.id, current_date - d.issued, current_date - d.returned, d.cond, d.notes
from (values
  ('SMP-DL-001', 'E001', 290, null::integer, null, ''),
  ('SMP-LN-002', 'E005', 290, 120, 'good', 'Employee left'),
  ('SMP-LN-002', 'E002', 110, null, null, ''),
  ('SMP-HP-003', 'E003', 280, null, null, ''),
  ('SMP-HP-005', 'E004', 250, null, null, ''),
  ('SMP-SG-010', 'E002', 200, null, null, '')
) as d (serial, code, issued, returned, cond, notes)
join assets a on a.serial_number = d.serial
join people p on p.employee_code = d.code;

insert into maintenance (asset_id, type, issue, vendor_id, parts, cost, opened_on, closed_on, resolution)
select a.id, d.type, d.issue, v.id, d.parts, d.cost, current_date - d.opened, current_date - d.closed, d.resolution
from (values
  ('SMP-HP-003', 'repair', 'Battery drains within an hour', 'Fixit Services', '', 0, 4, null::integer, ''),
  ('SMP-DL-006', 'repair', 'Hard disk failure', 'Fixit Services', '1 TB disk', 4800, 200, 195, 'Disk replaced'),
  ('SMP-DL-006', 'repair', 'Will not start', 'Fixit Services', '', 1500, 60, 57, 'Motherboard dead, not worth repairing'),
  ('SMP-DL-007', 'preventive', 'Yearly service', 'Contoso Networks', '', 12000, 90, 89, 'Serviced'),
  ('SMP-HP-009', 'repair', 'Paper jams', 'Fixit Services', 'Roller kit', 2200, 30, 28, 'Rollers replaced')
) as d (serial, type, issue, vendor, parts, cost, opened, closed, resolution)
join assets a on a.serial_number = d.serial
join vendors v on v.name = d.vendor;

update assets set lifecycle = 'retired', lifecycle_date = current_date - 50, lifecycle_note = 'Not worth repairing'
where serial_number = 'SMP-DL-006';
