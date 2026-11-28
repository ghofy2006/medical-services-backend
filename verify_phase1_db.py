from sqlalchemy import create_engine, text
from app.core.config import settings

engine = create_engine(settings.database_url)

queries = [
    (
        "1. APPOINTMENT OVERLAP CONSTRAINT",
        """
        SELECT conname, contype, pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE conrelid = 'appointments'::regclass
          AND contype = 'x'
        """
    ),
    (
        "2. DATABASE TABLES",
        """
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
        ORDER BY tablename
        """
    ),
    (
        "3. IMPORTANT NEW COLUMNS",
        """
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND (
              column_name IN (
                  'totp_secret_encrypted',
                  'totp_enabled',
                  'services',
                  'sector',
                  'teleconsultation_available'
              )
              OR table_name = 'professional_schedules'
          )
        ORDER BY table_name, ordinal_position
        """
    )
]

with engine.connect() as connection:
    for title, query in queries:
        print(f"\n===== {title} =====")
        rows = connection.execute(text(query)).fetchall()
        if rows:
            for row in rows:
                print(row)
        else:
            print("NO RESULTS")

engine.dispose()
