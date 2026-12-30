ALTER TABLE public.map_places
  ADD COLUMN rotation smallint NOT NULL DEFAULT 0
  CHECK (rotation BETWEEN -180 AND 180);

ALTER TABLE public.room_positions
  ADD COLUMN rotation smallint NOT NULL DEFAULT 0
  CHECK (rotation BETWEEN -180 AND 180);