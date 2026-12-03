# 3D test model for Websites (same trees as 2A / 2B report, Section 2)
# each test case is linked to the leaves it covers, so the script can report 3D model coverage

CONTEXT_TREE = {
    'Capture': ['Screenshot file', 'Phone photo of screen'],
    'Display': ['Light mode', 'Dark mode'],
    'Zoom': ['100%', '50%'],
    'Screen artifacts': ['None', 'Moire lines', 'Glare'],
    'Angle': ['Straight', 'Side'],
}

INPUT_TREE = {
    'Page': ['Landing page', 'Dashboard', 'Web form', 'Bilingual page'],
    'Style': ['Plain', 'Over an image', 'Light gray', 'Decorative font'],
    'Exact values': ['URL or email', 'Order ID', 'KPI with units', 'Timestamp'],
    'Layout': ['Simple block', 'Menu and card grid', 'Table and chart', 'Popup'],
    'Form': ['Label and typed value', 'Error message', 'Password dots and icons'],
}

# output tree: 6 sections, each with a pass and a fail leaf (12 leaves)
OUTPUT_SECTIONS = ['Body text', 'Exact values', 'Reading order', 'Tables and fields', 'Language', 'Noise']

BASE_CONTEXT = ['Screenshot file', 'Light mode', '100%', 'None', 'Straight']

# input leaves each test case covers
TEST_INPUT = {
    'TC-W1': ['URL or email', 'Plain'],
    'TC-W2': ['Dashboard', 'KPI with units', 'Timestamp'],
    'TC-W3': ['Table and chart'],
    'TC-W4': ['Web form', 'Label and typed value', 'Password dots and icons'],
    'TC-W5': ['Bilingual page', 'Timestamp'],
    'TC-W6': ['Error message'],
    'TC-W8': ['Landing page', 'Over an image'],
    'TC-W8b': ['Over an image'],
    'TC-W8c': ['Over an image'],
    'TC-W9': ['Light gray'],
    'TC-W10': ['Decorative font'],
    'TC-W10a': ['Decorative font'],
    'TC-W10b': ['Decorative font'],
    'TC-W11': ['Menu and card grid'],
    'TC-W12': ['Popup', 'Simple block'],
    'TC-WC1': ['Plain'],
    'TC-WC2': ['Table and chart'],
    'TC-WC3': ['Simple block'],
    'TC-WC4': ['Table and chart'],
}

# context leaves (anything not listed uses the base context)
TEST_CONTEXT = {
    'TC-WC1': ['Dark mode'],
    'TC-WC2': ['50%'],
    'TC-WC3': ['Phone photo of screen', 'Moire lines'],
    'TC-WC4': ['Phone photo of screen', 'Glare', 'Side'],
}


def sections_checked(spec):
    # which output sections a test case checks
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


def coverage(spec_all, results):
    # results = list of score rows from one run (only the tests that actually ran)
    ran = sorted(set(r.get('base_case', r['test_id']) for r in results))
    in_leaves = set()
    ctx_leaves = set()
    secs = set()
    rules = set()
    for tc in ran:
        in_leaves.update(TEST_INPUT.get(tc, []))
        ctx_leaves.update(TEST_CONTEXT.get(tc, BASE_CONTEXT))
        rules.add(spec_all[tc]['rule'])
    for r in results:
        secs.update(sections_checked(spec_all[r.get('base_case', r['test_id'])]))
    all_in = [x for v in INPUT_TREE.values() for x in v]
    all_ctx = [x for v in CONTEXT_TREE.values() for x in v]
    lines = []
    lines.append('3D model size (complexity): context %d x input %d x output %d = %d combinations'
                 % (len(all_ctx), len(all_in), len(OUTPUT_SECTIONS) * 2, len(all_ctx) * len(all_in) * len(OUTPUT_SECTIONS) * 2))
    lines.append('Test cases automated: %d (%d base test cases + %d augmented)' % (len(results), len(ran), len(results) - len(ran)))
    lines.append('Input leaves covered:   %d of %d (%.1f%%)' % (len(in_leaves), len(all_in), 100 * len(in_leaves) / len(all_in)))
    lines.append('   not covered: ' + (', '.join(x for x in all_in if x not in in_leaves) or 'none'))
    lines.append('Context leaves covered: %d of %d (%.1f%%)' % (len(ctx_leaves), len(all_ctx), 100 * len(ctx_leaves) / len(all_ctx)))
    lines.append('   not covered: ' + (', '.join(x for x in all_ctx if x not in ctx_leaves) or 'none'))
    lines.append('Output sections checked: %d of %d' % (len(secs), len(OUTPUT_SECTIONS)))
    lines.append('Decision table rules run: ' + ', '.join(sorted(rules)))
    return '\n'.join(lines)
