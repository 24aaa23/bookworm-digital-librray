# app/services/dates.py
from datetime import date

def this_month_start() -> date:
    t = date.today()
    return date(t.year, t.month, 1)

def ym_first_day(ym: str) -> date:
    # 'YYYY-MM' -> date(year, month, 1)
    y, m = ym.split("-")
    return date(int(y), int(m), 1)
