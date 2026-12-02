BEGIN;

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

CREATE INDEX IF NOT EXISTS ix_leave_requests_employee_id
    ON leave_requests(employee_id);
CREATE INDEX IF NOT EXISTS ix_leave_requests_start_date
    ON leave_requests(start_date);
CREATE INDEX IF NOT EXISTS ix_leave_requests_end_date
    ON leave_requests(end_date);

COMMIT;
