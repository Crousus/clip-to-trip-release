#!/usr/bin/env python3
"""Interactive calibration of the LLM-judge TA-CTT accepted matches.

Verdicts: correct | partial | wrong | unsure  (unlisted rows in a batch -> correct)

Usage:
  python _match_review.py show <batch>
  python _match_review.py mark <batch> wrong=3,4 partial=20 unsure=7   # then auto-shows next batch
  python _match_review.py summary
"""
import json, sys, math

F = 'ta_match_validation.json'
BATCH = 20
LABELS = {'correct', 'partial', 'wrong', 'unsure'}


def load():
    return json.load(open(F))


def save(d):
    json.dump(d, open(F, 'w'), ensure_ascii=False, indent=2)


def fmt_signal(r):
    parts = [r.get('method') or '?']
    if r.get('distance_m') is not None:
        parts.append(f"{r['distance_m']:.0f}m")
    if r.get('fuzzy') is not None:
        parts.append(f"fuzz{r['fuzzy']:.0f}")
    return ' / '.join(parts)


def nbatches(rows):
    return math.ceil(len(rows) / BATCH)


def show(d, batch):
    rows = d['sample']
    if batch < 1 or batch > nbatches(rows):
        print(f"(no batch {batch}; valid 1-{nbatches(rows)})")
        return
    lo, hi = (batch - 1) * BATCH + 1, batch * BATCH
    sel = [r for r in rows if lo <= r['index'] <= hi]
    print(f"### Batch {batch}/{nbatches(rows)}  (indices {sel[0]['index']}-{sel[-1]['index']})\n")
    print("| # | Dataset | CTT place | TA place | Signal |")
    print("|---|---------|-----------|----------|--------|")
    for r in sel:
        print(f"| {r['index']} | {r['dataset']} | {r['ctt_name']} | {r['ta_name']} | {fmt_signal(r)} |")
    done = sum(1 for r in rows if r['verdict'] is not None)
    print(f"\n_reviewed so far: {done}/{len(rows)}_")


def mark(d, batch, groups):
    rows = d['sample']
    lo, hi = (batch - 1) * BATCH + 1, batch * BATCH
    flagged = {}
    for label, idxs in groups.items():
        for i in idxs:
            if not (lo <= i <= hi):
                print(f"WARNING: index {i} outside batch {batch} ({lo}-{hi}) - ignored")
                continue
            flagged[i] = label
    n = 0
    for r in rows:
        if lo <= r['index'] <= hi:
            r['verdict'] = flagged.get(r['index'], 'correct')
            n += 1
    save(d)
    from collections import Counter
    c = Counter(r['verdict'] for r in rows if lo <= r['index'] <= hi)
    print(f"batch {batch} saved: " + ', '.join(f"{k}={c[k]}" for k in ['correct', 'partial', 'wrong', 'unsure'] if c[k]))
    summary(d)
    if batch < nbatches(rows):
        print()
        show(d, batch + 1)
    else:
        print("\nAll batches reviewed. Run `summary` for the final number.")


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    den = 1 + z*z/n
    c = (p + z*z/(2*n)) / den
    h = (z * math.sqrt(p*(1-p)/n + z*z/(4*n*n))) / den
    return p, c - h, c + h


def summary(d):
    rows = d['sample']
    rev = [r for r in rows if r['verdict'] is not None]
    from collections import Counter
    c = Counter(r['verdict'] for r in rev)
    n = len(rev)
    if n == 0:
        print("nothing reviewed yet")
        return
    correct, partial, wrong, unsure = c['correct'], c['partial'], c['wrong'], c['unsure']
    den = correct + partial + wrong  # exclude unsure from precision denominator
    print(f"reviewed {n}: correct={correct} partial={partial} wrong={wrong} unsure={unsure}")
    if den:
        ps, lo_s, hi_s = wilson(correct, den)
        pl, lo_l, hi_l = wilson(correct + partial, den)
        print(f"  strict precision (correct only):      {correct}/{den} = {100*ps:.1f}%  (95% CI {100*lo_s:.1f}-{100*hi_s:.1f}%)")
        print(f"  lenient precision (correct+partial):  {correct+partial}/{den} = {100*pl:.1f}%  (95% CI {100*lo_l:.1f}-{100*hi_l:.1f}%)")


def parse_groups(args):
    groups = {}
    for tok in args:
        if '=' not in tok:
            continue
        label, vals = tok.split('=', 1)
        label = label.strip().lower()
        if label not in LABELS:
            print(f"WARNING: unknown label '{label}' ignored (use {sorted(LABELS)})")
            continue
        groups[label] = [int(x) for x in vals.replace(' ', '').split(',') if x]
    return groups


if __name__ == '__main__':
    d = load()
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'summary'
    if cmd == 'show':
        show(d, int(sys.argv[2]))
    elif cmd == 'mark':
        mark(d, int(sys.argv[2]), parse_groups(sys.argv[3:]))
    elif cmd == 'summary':
        summary(d)
    else:
        print(__doc__)
