# automatic validation: scores Adobe Scan's text against the ground truth
# pass = CA >= 95% on the feature under test AND every exact value right (plus order / table / script / noise checks)
import sys, os, re, json, unicodedata, csv
from collections import Counter
from rapidfuzz import process, fuzz
from rapidfuzz.distance import Levenshtein
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spec import SPEC


def norm(s):
    s = unicodedata.normalize('NFKC', s)
    for a, b in [('−', '-'), ('–', '-'), ('—', '-'), ('‘', "'"), ('’', "'"), ('“', '"'), ('”', '"')]:
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip()

def word_ca(gt_text, ocr_text):
    gt_words = norm(gt_text).split()
    ocr_words = norm(ocr_text).split()
    nospace = norm(ocr_text).replace(' ', '')
    n = sum(len(w) for w in gt_words)
    pool = Counter(ocr_words)
    left = []
    for w in gt_words:
        if pool[w] > 0:
            pool[w] -= 1
        else:
            left.append(w)
    pool_list = list(pool.elements())
    errors = 0
    for w in left:
        if len(w) > 3 and w in nospace:
            errors += 1          # word is there but split by a space
            continue
        if pool_list:
            match, dist, idx = process.extractOne(w, pool_list, scorer=Levenshtein.distance)
            err = min(dist, len(w))
            if dist < len(w):
                pool_list.pop(idx)
        else:
            err = len(w)
        errors += err
    if n == 0:
        return 1.0
    return max(0.0, 1 - errors / n)

def check_exact(value, ocr_text):
    v = norm(value)
    t = norm(ocr_text)
    if v in t:
        return 'exact'
    if v.replace(' ', '') in t.replace(' ', ''):
        return 'spacing'
    return 'wrong'

def line_order(lines, ocr_text):
    t = norm(ocr_text)
    pos = []
    found = 0
    for line in lines:
        r = fuzz.partial_ratio_alignment(norm(line), t)
        if r and r.score >= 80:
            found += 1
            pos.append(r.dest_start)
    # longest increasing run of positions = lines that kept their order
    best = [1] * len(pos)
    for i in range(len(pos)):
        for j in range(i):
            if pos[j] < pos[i] and best[j] + 1 > best[i]:
                best[i] = best[j] + 1
    lis = max(best) if best else 0
    return found, lis

def junk_count(ocr_text):
    count = 0
    for w in norm(ocr_text).split():
        alnum = sum(c.isalnum() for c in w)
        if alnum / len(w) < 0.5:
            count += 1
    return count

def score_one(tc, s, gt, ocr):
    # checks one test case: gt = ground truth text, ocr = text Adobe Scan gave back
    r = {'test_id': tc, 'feature': s['feature'], 'context': s['ctx'], 'rule': s['rule'], 'expected': s['expected']}
    r['overall_ca'] = round(word_ca(gt, ocr) * 100, 1) if 'gtfile' not in s else ''
    r['target_ca'] = round(word_ca('\n'.join(s['target']), ocr) * 100, 1)
    ex = {v: check_exact(v, ocr) for v in s['exact']}
    r['exact_total'] = len(ex)
    r['exact_ok'] = sum(1 for v in ex.values() if v == 'exact')
    r['exact_spacing'] = sum(1 for v in ex.values() if v == 'spacing')
    r['exact_wrong'] = sum(1 for v in ex.values() if v == 'wrong')
    r['wrong_values'] = '; '.join(k for k, v in ex.items() if v == 'wrong')
    r['spacing_values'] = '; '.join(k for k, v in ex.items() if v == 'spacing')
    r['junk_tokens'] = junk_count(ocr)
    notes = []
    checks_ok = True
    if s.get('order'):
        lines = s.get('order_lines', s['target'])   # documents check headings only; websites check the target lines
        found, lis = line_order(lines, ocr)
        r['order'] = '%d/%d lines found, %d in order' % (found, len(lines), lis)
        if found < len(lines) or lis < found:
            checks_ok = False
            notes.append('reading order broken')
    if s.get('rows'):
        t = norm(ocr)
        labels = [lab for lab, vals in s['rows']]
        kept = 0
        for i, (label, vals) in enumerate(s['rows']):
            start = t.find(' ' + label + ' ')
            end = len(t)
            if i + 1 < len(labels):
                nxt = t.find(' ' + labels[i + 1] + ' ', start + 1)
                if nxt != -1:
                    end = nxt
            seg = t[start:end] if start != -1 else ''
            if all(norm(v) in seg for v in vals):
                kept += 1
        r['rows_kept'] = '%d/%d' % (kept, len(s['rows']))
        if kept < len(s['rows']):
            checks_ok = False
            notes.append('row values split from their label')
    gt_words = set(norm(gt).split())
    invented = []
    region = norm(ocr)
    if s.get('noise_region'):
        a, b = s['noise_region']
        region = region[region.find(a):region.find(b)]
    for w in region.split():
        if len(w) <= 3 and w not in gt_words and not any(ch.isdigit() for ch in w):
            invented.append(w)
    r['invented_tokens'] = len(invented)
    if s.get('noise'):
        r['invented_examples'] = ' '.join(invented[:15])
        if invented:
            checks_ok = False
            notes.append('icons and field borders read as text')
    if s.get('script') == 'telugu':
        tel_gt = sum(1 for c in gt if 'ఀ' <= c <= '౿')
        tel_ocr = sum(1 for c in ocr if 'ఀ' <= c <= '౿')
        r['script'] = 'Telugu chars: %d in GT, %d in scan' % (tel_gt, tel_ocr)
        if tel_ocr < 0.5 * tel_gt:
            checks_ok = False
            notes.append('Telugu script dropped')
    passed = r['target_ca'] >= 95 and r['exact_wrong'] == 0 and r['exact_spacing'] == 0 and checks_ok
    r['result'] = 'Pass' if passed else 'Fail'
    sev = ''
    if not passed:
        if r['exact_wrong'] > 0 or 'Telugu script dropped' in notes or r['target_ca'] < 80:
            sev = 'High'
        elif [n for n in notes if not n.startswith('icons')] or r['exact_spacing'] > 0 or r['target_ca'] < 95:
            sev = 'Medium'
        else:
            sev = 'Low'
    r['severity'] = sev
    r['notes'] = '; '.join(notes)
    return r


def main():
    # usage: python3 score.py ground_truth scans_text results.csv
    gt_dir, ocr_dir, out_csv = sys.argv[1:4]
    rows_out = []
    for tc, s in SPEC.items():
        gt_name = s.get('gtfile', s['file'])
        gt = open(os.path.join(gt_dir, gt_name + '.txt')).read()
        ocr = open(os.path.join(ocr_dir, s['file'] + '_adobe.txt')).read()
        rows_out.append(score_one(tc, s, gt, ocr))
    write_csv(rows_out, out_csv)
    for r in rows_out:
        print(r['test_id'], r['result'], r['severity'], 'CA', r['target_ca'], 'exact', r['exact_ok'], '/', r['exact_total'], r['notes'])


def write_csv(rows_out, out_csv):
    keys = []
    for r in rows_out:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(out_csv, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows_out)


if __name__ == "__main__":
    main()
