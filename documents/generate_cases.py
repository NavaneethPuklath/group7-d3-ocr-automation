# builds the Documents test suite: input images, ground truth and test_cases.csv
#
#   python3 documents/generate_cases.py                      (defaults below)
#   python3 documents/generate_cases.py --scans ~/Downloads --profiles ../cmpe287-ocr-testing/data/user_documents/profiles
#
# 1. extracts every page image of the three Adobe Scan (iOS) PDFs -> documents/images/  (37 real captures)
# 2. writes ground truth for each document from the testing app's verified profiles -> documents/ground_truth/
# 3. makes 5 augmented copies (blur, dark, rotate, jpeg, noise) of each document's cleanest capture -> documents/images_aug/
# 4. writes documents/test_cases.csv: one row per test case with its input leaves, context leaves and decision rule
import argparse, csv, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import pymupdf
from PIL import Image
from augment import augment  # same augmentation models and parameters as the Websites suite

DOCS = {
    # base case: (source pdf, profile file, ground-truth name, document title, clean capture used for augmentation)
    'TC-DH': ('scan1_test.pdf', 'hp_edge_ai_sjsuhack.json', 'HP_handout', 'HP Edge AI SJSUHack handout', 4),
    'TC-DB': ('scan_2.pdf', 'hbr_executive_flyer.json', 'HBR_flyer', 'HBR Executive flyer', 1),
    'TC-DM': ('scan_3.pdf', 'moral_tensors_decisionproofs.json', 'MoralTensors_paper', 'Moral Tensors and DecisionProofs paper', 2),
}

# context of every real capture, labelled by looking at each page image
# (capture, paper, orientation, lighting, geometry); image quality of real captures = Sharp
F, W, C = 'Flat', 'Wrinkled', 'Crumpled'
UP, SIDE, DOWN = 'Upright', 'Sideways (90°)', 'Upside down (180°)'
EVEN, LOW, WARM, SHADOW = 'Even light', 'Low light', 'Warm / tinted light', 'Shadow'
STR, SKEW, CROP = 'Straight', 'Skewed / angled', 'Cropped edge'
FRAME, TABLE = 'Page fills frame', 'Small page on table'
CAPTURES = {
    'TC-DH': [  # scan1_test.pdf
        (FRAME, F, UP, LOW, STR), (FRAME, F, UP, EVEN, SKEW), (FRAME, F, UP, SHADOW, STR), (FRAME, F, UP, EVEN, STR),
        (FRAME, W, UP, EVEN, STR), (FRAME, F, SIDE, EVEN, STR), (FRAME, F, UP, EVEN, STR), (FRAME, C, UP, EVEN, STR),
        (FRAME, F, DOWN, EVEN, STR), (FRAME, W, DOWN, EVEN, STR), (FRAME, C, UP, SHADOW, STR), (FRAME, C, DOWN, EVEN, STR)],
    'TC-DB': [  # scan_2.pdf
        (FRAME, F, UP, EVEN, STR), (FRAME, F, UP, EVEN, STR), (FRAME, F, UP, WARM, STR), (FRAME, F, UP, EVEN, CROP),
        (FRAME, F, UP, EVEN, STR), (FRAME, W, UP, WARM, STR), (FRAME, W, UP, EVEN, STR), (FRAME, W, UP, EVEN, SKEW),
        (FRAME, F, UP, EVEN, STR), (FRAME, F, DOWN, EVEN, STR), (FRAME, C, UP, WARM, STR), (FRAME, C, UP, EVEN, STR),
        (FRAME, C, UP, WARM, STR)],
    'TC-DM': [  # scan_3.pdf
        (FRAME, W, UP, SHADOW, STR), (FRAME, W, UP, EVEN, STR), (FRAME, W, UP, EVEN, CROP), (FRAME, C, UP, LOW, STR),
        (FRAME, W, UP, EVEN, STR), (FRAME, C, UP, SHADOW, STR), (TABLE, W, SIDE, EVEN, SKEW), (TABLE, C, SIDE, EVEN, SKEW),
        (FRAME, W, UP, EVEN, STR), (FRAME, W, UP, EVEN, STR), (FRAME, C, UP, LOW, STR), (FRAME, C, UP, LOW, STR)],
}

AUG = [('blur', 'out-of-focus capture', 'Out of focus'), ('dark', 'low light', 'Low light'),
       ('rotate', 'page slightly turned', 'Skewed / angled'), ('jpeg', 'heavy image compression', 'Heavy compression'),
       ('noise', 'camera sensor noise', 'Sensor noise')]


def rule_for(base_rule, ctx):
    # decision table rule exercised by this capture (most disruptive condition wins), from Deliverable 2A
    if ctx[2] != UP:
        return 'Context R6 (orientation)'
    if ctx[1] in (W, C):
        return 'Context R2'
    if ctx[4] != STR or ctx[0] == TABLE:
        return 'Context R4'
    if ctx[3] != EVEN:
        return 'Context R5'
    return base_rule


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scans', default=os.path.expanduser('~/Downloads'))
    ap.add_argument('--profiles', default=os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                                       'cmpe287-ocr-testing', 'data', 'user_documents', 'profiles'))
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    for d in ('images', 'images_aug', 'ground_truth'):
        os.makedirs(os.path.join(HERE, d), exist_ok=True)

    # ground truth from the app's profiles
    for base, (pdf, prof, gtname, title, _) in DOCS.items():
        p = json.load(open(os.path.join(a.profiles, prof)))
        open(os.path.join(HERE, 'ground_truth', gtname + '.txt'), 'w').write(p['ground_truth_text'].strip() + '\n')

    import importlib, spec as specmod
    importlib.reload(specmod)
    SPEC = specmod.SPEC
    import model

    rows = []
    for base, (pdf, prof, gtname, title, clean) in DOCS.items():
        doc = pymupdf.open(os.path.join(a.scans, pdf))
        if len(doc) != len(CAPTURES[base]):
            raise SystemExit('%s has %d pages, expected %d' % (pdf, len(doc), len(CAPTURES[base])))
        s = SPEC[base]
        for i, page in enumerate(doc, 1):
            xref = page.get_images()[0][0]
            img = Image.open(io.BytesIO(doc.extract_image(xref)['image'])).convert('RGB')
            stem = '%s-%02d_%s_p%02d' % (base, i, gtname, i)
            path = 'images/%s.jpg' % stem
            img.save(os.path.join(HERE, path), quality=95)
            ctx = CAPTURES[base][i - 1]
            tid = '%s-%02d' % (base, i)
            rows.append(dict(test_id=tid, base_test_case=base, document=title, source='%s page %d' % (pdf, i),
                             augmentation='none', augmentation_models='', image=path,
                             ground_truth='ground_truth/%s.txt' % gtname,
                             input_leaves='; '.join(model.DOC_INPUT[base]),
                             context_leaves='; '.join(list(ctx) + ['Sharp']),
                             feature_checked=s['feature'], decision_rule=rule_for(s['rule'], ctx),
                             expected=s['expected'], exact_values_checked=len(s['exact'])))
            if i == clean:
                for kind, desc, leaf in AUG:
                    out = 'images_aug/%s-%02d__%s.%s' % (base, i, kind, 'jpg' if kind == 'jpeg' else 'png')
                    res = augment(img, kind, seed=sum(map(ord, tid + kind)))
                    if kind == 'jpeg':
                        res.save(os.path.join(HERE, out), 'JPEG', quality=12)
                    else:
                        res.save(os.path.join(HERE, out))
                    actx = list(ctx)
                    if kind == 'dark':
                        actx[3] = LOW
                    if kind == 'rotate':
                        actx[4] = SKEW
                    rows.append(dict(test_id='%s~%s' % (tid, kind), base_test_case=base,
                                     document=title, source='%s page %d + %s' % (pdf, i, kind), augmentation=kind,
                                     augmentation_models=desc, image=out, ground_truth='ground_truth/%s.txt' % gtname,
                                     input_leaves='; '.join(model.DOC_INPUT[base]),
                                     context_leaves='; '.join(actx + ['Sharp' if kind in ('dark', 'rotate') else leaf]),
                                     feature_checked=s['feature'], decision_rule=rule_for(s['rule'], tuple(actx)) if kind in ('dark', 'rotate') else 'Context R7 (image quality)',
                                     expected=s['expected'], exact_values_checked=len(s['exact'])))
        print('%s: %d captures from %s' % (base, len(doc), pdf))

    # real captures first, then augmented copies (same order as the Websites test_cases.csv)
    rows.sort(key=lambda r: (r['augmentation'] != 'none', ['none', 'blur', 'dark', 'rotate', 'jpeg', 'noise'].index(r['augmentation']), r['test_id']))
    with open(os.path.join(HERE, 'test_cases.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('%d test cases written to documents/test_cases.csv' % len(rows))


if __name__ == '__main__':
    main()
