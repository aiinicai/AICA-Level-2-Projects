-- Nothing is ever deleted: a removed client identifier is only marked as removed.
ALTER TABLE client_identifiers ADD COLUMN removed_at TEXT;
