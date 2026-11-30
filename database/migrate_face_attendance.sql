BEGIN;

ALTER TABLE users ALTER COLUMN email DROP NOT NULL;
ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS photo BYTEA;
ALTER TABLE users ADD COLUMN IF NOT EXISTS photo_content_type VARCHAR(100);
ALTER TABLE users ADD COLUMN IF NOT EXISTS face_embedding BYTEA;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS check_in_latitude DOUBLE PRECISION;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS check_in_longitude DOUBLE PRECISION;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS check_out_latitude DOUBLE PRECISION;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS check_out_longitude DOUBLE PRECISION;
CREATE TABLE IF NOT EXISTS shifts (
    id SERIAL PRIMARY KEY,
    shift_name VARCHAR(80) NOT NULL UNIQUE,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
INSERT INTO shifts (shift_name, start_time, end_time)
VALUES
    ('Shift 1', '09:30', '18:00'),
    ('Shift 2', '10:00', '18:30'),
    ('Shift 3', '14:00', '23:00')
ON CONFLICT (shift_name) DO NOTHING;
ALTER TABLE users ADD COLUMN IF NOT EXISTS shift_id INTEGER;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_users_shift_id'
    ) THEN
        ALTER TABLE users ADD CONSTRAINT fk_users_shift_id
        FOREIGN KEY (shift_id) REFERENCES shifts(id) ON DELETE SET NULL;
    END IF;
END $$;
UPDATE users
SET shift_id = (SELECT id FROM shifts WHERE shift_name = 'Shift 1')
WHERE role = 'employee'
  AND (shift_id IS NULL OR NOT EXISTS (SELECT 1 FROM shifts WHERE shifts.id = users.shift_id));
CREATE TABLE IF NOT EXISTS shift_adjustments (
    id SERIAL PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    attendance_date DATE NOT NULL,
    original_shift_id INTEGER NOT NULL REFERENCES shifts(id),
    requested_start_time TIME NOT NULL,
    requested_end_time TIME NOT NULL,
    reason VARCHAR(500) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    manager_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    manager_comment VARCHAR(500),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_shift_adjustments_employee_id ON shift_adjustments(employee_id);
CREATE INDEX IF NOT EXISTS ix_shift_adjustments_attendance_date ON shift_adjustments(attendance_date);
CREATE TABLE IF NOT EXISTS system_settings (
    key VARCHAR(100) PRIMARY KEY,
    value VARCHAR(100) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
INSERT INTO system_settings (key, value)
VALUES ('attendance_grace_period_minutes', '10')
ON CONFLICT (key) DO NOTHING;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS applied_shift_id INTEGER REFERENCES shifts(id) ON DELETE SET NULL;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS scheduled_start_time TIME;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS scheduled_end_time TIME;
ALTER TABLE attendance ADD COLUMN IF NOT EXISTS attendance_status VARCHAR(40) NOT NULL DEFAULT 'Incomplete';
UPDATE attendance
SET attendance_status =
    CASE
        WHEN check_out_at IS NULL THEN 'Incomplete'
        ELSE 'Present'
    END
WHERE attendance_status IS NULL;

COMMIT;
