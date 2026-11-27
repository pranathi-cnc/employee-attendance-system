# PostgreSQL

Create a PostgreSQL database and user, then set the backend's `DATABASE_URL`.
The backend creates the tables and indexes on startup using SQLAlchemy. The
[`init.sql`](./init.sql) file documents the corresponding PostgreSQL schema for
review or manual setup; do not run it in addition to the automatic table
creation on the same empty database.

Use schema migrations instead of `create_all` for a production database that
will be upgraded over time. Do not expose this database to the public internet.
