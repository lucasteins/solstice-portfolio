# Reconciliation summary

- Left rows: 6
- Right rows: 4
- Unambiguous matched keys written to `reconciled.csv`: 2
- Exception records written to `exceptions.csv`: 5

Rows with duplicates, missing counterparts, blank keys or amount differences are never silently dropped: they stay out of `reconciled.csv` and are listed in `exceptions.csv`.
