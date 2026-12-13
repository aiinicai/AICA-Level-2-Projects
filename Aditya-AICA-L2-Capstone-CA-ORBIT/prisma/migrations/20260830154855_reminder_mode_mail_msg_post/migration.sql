-- Simplify ReminderMode to exactly the three modes the firm actually uses
-- day to day: Mail (email), Msg (WhatsApp/SMS-style text), Post (physical/
-- courier post). No FeeReminder rows existed at migration time, so this is
-- a safe rename/narrow rather than a data-loss migration in practice.
BEGIN;

CREATE TYPE "ReminderMode_new" AS ENUM ('EMAIL', 'MSG', 'POST');

ALTER TABLE "FeeReminder"
  ALTER COLUMN "mode" TYPE "ReminderMode_new"
  USING ("mode"::text::"ReminderMode_new");

DROP TYPE "ReminderMode";
ALTER TYPE "ReminderMode_new" RENAME TO "ReminderMode";

COMMIT;
