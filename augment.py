# recreates the augmented images listed in test_cases.csv (images_aug/)
# parameters were measured from the augmented images that survived in the original zip:
#   blur   = Gaussian blur radius 1.5          (out-of-focus capture)
#   dark   = every pixel x 0.55                (low light)
#   rotate = 4 degrees, canvas expanded, white (page slightly turned)
#   jpeg   = JPEG quality 12                   (heavy image compression)
#   noise  = Gaussian noise, sigma 18, per RGB channel (camera sensor noise)
# existing files are kept; use --force to rebuild everything
import csv, os, sys, zlib
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))


def augment(img, kind, seed):
    img = img.convert('RGB')
    if kind == 'blur':
        return img.filter(ImageFilter.GaussianBlur(1.5))
    if kind == 'dark':
        a = np.asarray(img, dtype=np.float32) * 0.55
        return Image.fromarray(np.clip(a, 0, 255).round().astype(np.uint8))
    if kind == 'rotate':
        return img.rotate(4, resample=Image.BILINEAR, expand=True, fillcolor='white')
    if kind == 'noise':
        rng = np.random.default_rng(seed)
        a = np.asarray(img, dtype=np.float32) + rng.normal(0, 18, (img.height, img.width, 3))
        return Image.fromarray(np.clip(a, 0, 255).round().astype(np.uint8))
    if kind == 'jpeg':
        return img  # quality is applied when saving
    raise ValueError(kind)


def main():
    force = '--force' in sys.argv
    made = kept = 0
    for row in csv.DictReader(open(os.path.join(HERE, 'test_cases.csv'))):
        kind = row['augmentation']
        if kind == 'none':
            continue
        out = os.path.join(HERE, row['image'])
        if os.path.exists(out) and not force:
            kept += 1
            continue
        # the source is the base test case's original image
        base = next(r for r in csv.DictReader(open(os.path.join(HERE, 'test_cases.csv')))
                    if r['test_id'] == row['base_test_case'])
        src = Image.open(os.path.join(HERE, base['image']))
        res = augment(src, kind, seed=zlib.crc32(row["test_id"].encode()))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if kind == 'jpeg':
            res.save(out, 'JPEG', quality=12)
        else:
            res.save(out)
        made += 1
        print('made', row['image'])
    print('%d made, %d already there' % (made, kept))


if __name__ == '__main__':
    main()
