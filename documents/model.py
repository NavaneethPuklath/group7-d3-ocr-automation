# 3D test model for Documents (context x input x output), same structure as the Websites model.
# every test case row in test_cases.csv lists the input and context leaves it covers,
# so coverage is computed from the rows that actually ran.

CONTEXT_TREE = {
    'Capture': ['Page fills frame', 'Small page on table'],
    'Paper': ['Flat', 'Wrinkled', 'Crumpled'],
    'Orientation': ['Upright', 'Sideways (90°)', 'Upside down (180°)'],
    'Lighting': ['Even light', 'Low light', 'Warm / tinted light', 'Shadow'],
    'Geometry': ['Straight', 'Skewed / angled', 'Cropped edge'],
    'Image quality': ['Sharp', 'Out of focus', 'Sensor noise', 'Heavy compression'],
}

INPUT_TREE = {
    'Document type': ['Single-column handout', 'Multi-column flyer', 'Two-column research paper'],
    'Text style': ['Body text', 'Headings / bold', 'Italic', 'Small print', 'Monospace / code'],
    'Exact values': ['Numbers & units', 'Identifiers / versions', 'URLs', 'Dates & years', 'Symbols & math'],
    'Layout': ['Bullet list', 'Numbered list', 'Card grid', 'Two columns', 'Quote & attribution'],
    'Graphics': ['Logos', 'Photos', 'QR code'],
}

# output tree: 6 sections, each with a pass and a fail leaf (12 leaves)
OUTPUT_SECTIONS = ['Body text', 'Exact values', 'Reading order', 'Tables and fields', 'Language', 'Noise']

# input leaves each base document covers
DOC_INPUT = {
    'TC-DH': ['Single-column handout', 'Body text', 'Headings / bold', 'Italic', 'Monospace / code',
              'Numbers & units', 'Identifiers / versions', 'Bullet list', 'Logos'],
    'TC-DB': ['Multi-column flyer', 'Body text', 'Headings / bold', 'Small print', 'URLs',
              'Card grid', 'Quote & attribution', 'Logos', 'Photos', 'QR code'],
    'TC-DM': ['Two-column research paper', 'Body text', 'Headings / bold', 'Italic', 'Small print',
              'Monospace / code', 'Numbers & units', 'Identifiers / versions', 'Dates & years',
              'Symbols & math', 'Numbered list', 'Two columns', 'Logos'],
}


def sections_checked(spec):
    s = ['Body text']
    if spec.get('exact'):
        s.append('Exact values')
    if spec.get('order'):
        s.append('Reading order')
    if spec.get('rows'):
        s.append('Tables and fields')
    if spec.get('script'):
        s.append('Language')
    if spec.get('noise'):
        s.append('Noise')
    return s


def _split(v):
    return [x.strip() for x in (v or '').split(';') if x.strip()]


def coverage(spec_all, results):
    # results = score rows from one run; each carries input_leaves / context_leaves from test_cases.csv
    in_leaves, ctx_leaves, secs, rules = set(), set(), set(), set()
    bases = set()
    for r in results:
        bases.add(r['base_case'])
        in_leaves.update(_split(r.get('input_leaves')))
        ctx_leaves.update(_split(r.get('context_leaves')))
        secs.update(sections_checked(spec_all[r['base_case']]))
        rules.add(r.get('rule', ''))
    all_in = [x for v in INPUT_TREE.values() for x in v]
    all_ctx = [x for v in CONTEXT_TREE.values() for x in v]
    aug = sum(1 for r in results if r.get('augmentation') not in ('', 'none', None))
    lines = [
        '3D model size (complexity): context %d x input %d x output %d = %d combinations'
        % (len(all_ctx), len(all_in), len(OUTPUT_SECTIONS) * 2, len(all_ctx) * len(all_in) * len(OUTPUT_SECTIONS) * 2),
        'Test cases automated: %d (%d real captures of %d documents + %d augmented)'
        % (len(results), len(results) - aug, len(bases), aug),
        'Input leaves covered:   %d of %d (%.1f%%)' % (len(in_leaves), len(all_in), 100 * len(in_leaves) / len(all_in)),
        '   not covered: ' + (', '.join(x for x in all_in if x not in in_leaves) or 'none'),
        'Context leaves covered: %d of %d (%.1f%%)' % (len(ctx_leaves), len(all_ctx), 100 * len(ctx_leaves) / len(all_ctx)),
        '   not covered: ' + (', '.join(x for x in all_ctx if x not in ctx_leaves) or 'none'),
        'Output sections checked: %d of %d (%s)' % (len(secs), len(OUTPUT_SECTIONS), ', '.join(x for x in OUTPUT_SECTIONS if x in secs)),
        'Decision table rules run: ' + ', '.join(sorted(x for x in rules if x)),
    ]
    return '\n'.join(lines)
