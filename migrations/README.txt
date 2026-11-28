Alembic migration scripts live here.

Current chain:
- 0001_initial
- 0002_directory_duties_reviews
- 0003_appt_overlap
- 0004_cdd_features

Apply with: python -m alembic upgrade head

Generate future migrations with: alembic revision --autogenerate -m "describe change"; inspect the generated file before running alembic upgrade head. Never rewrite migrations that have already been applied to a shared database.
