import datetime
import decimal
import itertools
import re


def canon(v):
    """Turn a value into a comparable form."""
    if v is None:
        return None
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float, decimal.Decimal)):
        return round(float(v), 2)
    if isinstance(v, datetime.datetime):
        if v.day == 1 and v.hour == 0 and v.minute == 0 and v.second == 0:
            return v.strftime("%Y-%m")
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m") if v.day == 1 else v.strftime("%Y-%m-%d")
    s = str(v)
    m = re.match(r"^(\d{4}-\d{2})-01( 00:00:00)?$", s)
    return m.group(1) if m else s


def _key(row):
    return [str(x) for x in row]


def compare(expected_rows, got_rows):
    """Return 'exact', 'subset' (fewer columns, all correct), or 'wrong'."""
    exp = [tuple(canon(v) for v in r) for r in expected_rows]
    got = [tuple(canon(v) for v in r) for r in got_rows]
    if len(exp) != len(got):
        return "wrong"
    if not exp:
        return "exact"
    n_exp, k = len(exp[0]), len(got[0])
    if k > n_exp:
        return "wrong"
    got_sorted = sorted(got, key=_key)
    for cols in itertools.permutations(range(n_exp), k):
        projected = [tuple(r[c] for c in cols) for r in exp]
        if sorted(projected, key=_key) == got_sorted:
            return "exact" if k == n_exp else "subset"
    return "wrong"
