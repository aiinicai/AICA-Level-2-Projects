-- Bank statements covering several months now go to the month holding most of the entries (was: Exception Centre).
UPDATE settings SET value = '"majority"' WHERE key = 'bank_statement_multi_month' AND value = '"review"';
