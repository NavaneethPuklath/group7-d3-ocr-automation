# what each document test checks. One entry per physical document (the base case);
# every capture of that document (and every augmented copy) is scored against the same spec.
# target       = text that must reach CA >= 95% (here: the whole page ground truth, see gtfile)
# exact        = values that must come back character for character
# order_lines  = lines that must appear in this order (reading order check)
# rows         = (label, [values]) that must stay together (card heading + its caption)
# noise        = no short invented tokens (show-through / crumple marks read as text)
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _gt(name):
    return [l.strip() for l in open(os.path.join(HERE, 'ground_truth', name + '.txt')).read().split('\n') if l.strip()]


SPEC = {
 'TC-DH': dict(file='HP_handout', gtfile='HP_handout', feature='Single-column handout: body text, bullets, code tokens',
   rule='Docs R1', ctx='Base', expected='CA >= 95%, exact values kept, headings in order, no show-through text',
   exact=['ZGX Nano GB10', '200B', 'NVFP4', '1 PFLOP', 'FP4', 'hp1, hp2, hp3... hpX', 'edgehack',
          'All 25 units', 'SJSU subnet', 'sudo reboot'],
   order=True,
   order_lines=['HP Edge AI SJSUHack', 'The Challenge', 'Your Hardware and Access', 'Access: SSH only.',
                'Networking: All 25 units', 'Rules of engagement:', 'State: Assume your node'],
   noise=True),
 'TC-DB': dict(file='HBR_flyer', gtfile='HBR_flyer', feature='Multi-column flyer: card headings with captions, URL',
   rule='Docs R5', ctx='Base', expected='CA >= 95%, every caption stays with its card heading, URL exact',
   exact=['HBR Executive', 'Harvard Business Review', 'Adi Ignatius', 'hbr.org/executive-subscription',
          'HBR Executive Live', 'HBR Premium'],
   rows=[('The Agenda', ['A weekly newsletter']), ('Playbooks', ['Proven ways to solve']),
         ('Masterclasses', ['Quick videos to level up']), ('HBR Executive Live', ['Conversations with the smartest']),
         ('Bonus Content', ['Some of the most forward-thinking']), ('HBR Premium', ['The complete set of all'])]),
 'TC-DM': dict(file='MoralTensors_paper', gtfile='MoralTensors_paper', feature='Two-column paper: reading order, IDs, numbers, symbols',
   rule='Docs R4', ctx='Base', expected='CA >= 95%, column 1 before column 2, every number and ID exact',
   exact=['0009-0003-2599-6158', 'v0.9.0', '477 tests', '12-pass', 'SHA-256', 'v3.1.0', 'N=600', '0.155',
          '20,030', '1985-2017', '1.049', '[1.027, 1.072]', 'k=20', '1.092', 'p = 0.001',
          'cross_projection_disagreement', 'proof_hash', 'erisml-compiler', 'erisml-lib'],
   order=True,
   # headings anchored with their first words ("The compiler" alone also occurs inside a paragraph)
   order_lines=['Moral Tensors and DecisionProofs', 'Structure before the scalar A single good/bad score',
                'The compiler erisml-compiler', 'Four lenses, no silent winner. One graph',
                'The runtime erisml-lib', 'The geometry, corrected Hohfeld', 'The Bond Index Bd is the fraction']),
}

for _k, _s in SPEC.items():
    if os.path.exists(os.path.join(HERE, 'ground_truth', _s['gtfile'] + '.txt')):
        _s['target'] = _gt(_s['gtfile'])
    else:
        _s['target'] = []
