# augmentation models used by documents/generate_cases.py
# parameters were measured from the augmented images of the original D3 package:
#   blur   = Gaussian blur radius 1.5          (out-of-focus capture)
#   dark   = every pixel x 0.55                (low light)
#   rotate = 4 degrees, canvas expanded, white (page slightly turned)
#   jpeg   = JPEG quality 12                   (heavy image compression)
#   noise  = Gaussian noise, sigma 18, per RGB channel (camera sensor noise)
import numpy as np
from PIL import Image, ImageFilter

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
