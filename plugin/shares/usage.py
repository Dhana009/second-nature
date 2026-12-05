"""Prints what the background claude runs used, per day (the share prep).

python3 usage.py  ->  one JSON line per day: runs, tokens, cost (USD, as
claude reports it; a subscription is not charged by it, but it measures the
same use that counts toward the account's limits).
"""
import collections
import json

import config
import prep


def by_day(home):
    """{day: totals} from the usage log."""
    days = collections.OrderedDict()
    try:
        lines = (home / prep.USAGE).read_text(encoding='utf-8').splitlines()
    except OSError:
        return days
    for text in lines:
        try:
            line = json.loads(text)
        except ValueError:
            continue
        day = days.setdefault(line['at'][:10], collections.Counter())
        day['runs'] += 1
        for key in ('seconds', 'input', 'output', 'cache_read',
                    'cache_write'):
            day[key] += line.get(key) or 0
        day['cost_usd'] += line.get('cost_usd') or 0
    return days


def main():
    """Prints the totals per day."""
    for day, totals in by_day(config.shares_home()).items():
        totals['cost_usd'] = round(totals['cost_usd'], 2)
        print(json.dumps({'day': day, **totals}))


if __name__ == '__main__':
    main()
