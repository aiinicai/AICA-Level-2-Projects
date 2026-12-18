-- Makes the first administrator. Run once.
-- First add the user in Supabase: Authentication > Users > Add user > Create new user.
-- Then change the two values below and run this in the SQL editor.

insert into profiles (id, email, full_name, role)
select id, email, 'Your Name', 'admin'
from auth.users
where lower(email) = lower('you@example.com')
on conflict (id) do update set role = 'admin', active = true
returning email, role;   -- no row returned means the email was not found
