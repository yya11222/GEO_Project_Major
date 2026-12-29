"""
Converts data/pools.txt (easy to edit) into data/seed.csv (what build_dataset.py reads).

pools.txt format: a line starting with # is a question, the lines under it are URLs.

    # what is machine learning
    https://en.wikipedia.org/wiki/Machine_learning
    https://www.ibm.com/topics/machine-learning

    # how does SEO work
    https://...

Usage:  python make_seed.py
"""
import csv
import sys

SRC, DST = "data/pools.txt", "data/seed.csv"

pools, current = {}, None
with open(SRC, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            current = line.lstrip("#").strip()
            pools.setdefault(current, [])
        elif line.startswith("http"):
            if current is None:
                sys.exit(f"URL found before any '# question' line: {line}")
            if line not in pools[current]:
                pools[current].append(line)

rows = 0
with open(DST, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["query", "url"])
    for q, urls in pools.items():
        if len(urls) < 4:
            print(f"WARNING: only {len(urls)} URLs for: {q}  (aim for 6-8)")
        for u in urls:
            w.writerow([q, u])
            rows += 1

print(f"Wrote {rows} rows for {len(pools)} questions to {DST}")
