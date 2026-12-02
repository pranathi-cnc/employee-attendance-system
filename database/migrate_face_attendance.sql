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
DO $$
BEGIN
    CREATE TYPE leave_status AS ENUM ('pending', 'approved', 'rejected');
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;
CREATE TABLE IF NOT EXISTS leave_requests (
    id SERIAL PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    reason VARCHAR(1000) NOT NULL,
    request_type VARCHAR(20) NOT NULL DEFAULT 'leave',
    status leave_status NOT NULL DEFAULT 'pending',
    manager_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    manager_comment VARCHAR(1000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);
ALTER TABLE leave_requests ADD COLUMN IF NOT EXISTS manager_id INTEGER;
ALTER TABLE leave_requests ADD COLUMN IF NOT EXISTS manager_comment VARCHAR(1000);
ALTER TABLE leave_requests ADD COLUMN IF NOT EXISTS request_type VARCHAR(20) NOT NULL DEFAULT 'leave';
ALTER TABLE leave_requests ADD COLUMN IF NOT EXISTS decided_at TIMESTAMPTZ;
DO $$
DECLARE
    manager_column SMALLINT;
    employee_column SMALLINT;
BEGIN
    SELECT attnum INTO manager_column
    FROM pg_attribute
    WHERE attrelid = 'leave_requests'::regclass
      AND attname = 'manager_id'
      AND NOT attisdropped;

    SELECT attnum INTO employee_column
    FROM pg_attribute
    WHERE attrelid = 'leave_requests'::regclass
      AND attname = 'employee_id'
      AND NOT attisdropped;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'leave_requests'::regclass
          AND confrelid = 'users'::regclass
          AND contype = 'f'
          AND conkey = ARRAY[manager_column]::SMALLINT[]
          AND confdeltype = 'n'
    ) THEN
        ALTER TABLE leave_requests
        ADD CONSTRAINT fk_leave_requests_manager_id
        FOREIGN KEY (manager_id) REFERENCES users(id) ON DELETE SET NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'leave_requests'::regclass
          AND confrelid = 'users'::regclass
          AND contype = 'f'
          AND conkey = ARRAY[employee_column]::SMALLINT[]
          AND confdeltype = 'c'
    ) THEN
        ALTER TABLE leave_requests
        ADD CONSTRAINT fk_leave_requests_employee_id
        FOREIGN KEY (employee_id) REFERENCES users(id) ON DELETE CASCADE;
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = 'leave_requests'::regclass
          AND attname = 'reviewed_by'
          AND NOT attisdropped
    ) THEN
        UPDATE leave_requests
        SET manager_id = reviewed_by
        WHERE manager_id IS NULL AND reviewed_by IS NOT NULL;
    END IF;

    IF EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = 'leave_requests'::regclass
          AND attname = 'manager_note'
          AND NOT attisdropped
    ) THEN
        UPDATE leave_requests
        SET manager_comment = manager_note
        WHERE manager_comment IS NULL AND manager_note IS NOT NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS ix_leave_requests_employee_id ON leave_requests(employee_id);
CREATE INDEX IF NOT EXISTS ix_leave_requests_start_date ON leave_requests(start_date);
CREATE INDEX IF NOT EXISTS ix_leave_requests_end_date ON leave_requests(end_date);

COMMIT;
