"""Checks that the QR images the server generates decode exactly with an independent QR decoder, including shrunken and blurred copies.
Run from backend/ with the virtualenv active:   pip install opencv-python-headless numpy && python ../scripts/verify_qr_decodes.py"""
import base64, io, os, secrets, sys

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.testing")
import django

django.setup()
import cv2, numpy as np
from PIL import Image, ImageFilter

from apps.qr_sessions import tokens

# OpenCV's standard detector occasionally fails on valid codes (about 2% in testing); every such image decoded with the second
# detector. An image counts as readable if EITHER detector reads it exactly. The standard detector's own rate is reported too.
std = cv2.QRCodeDetector()
aruco = cv2.QRCodeDetectorAruco()
to_bgr = lambda im: cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
std_hits = {}
def decode(im, payload, name):
    arr = to_bgr(im)
    first = std.detectAndDecode(arr)[0] == payload
    std_hits[name] = std_hits.get(name, 0) + first
    return payload if first else aruco.detectAndDecode(arr)[0]
results = {}
for _ in range(25):
    payload = tokens.PREFIX + secrets.token_urlsafe(32)
    img = Image.open(io.BytesIO(base64.b64decode(tokens.render_png_data_url(payload).split(",", 1)[1]))).convert("RGB")
    for name, v in {"as served": img, "220px": img.resize((220, 220), Image.BILINEAR),
                    "260px + blur": img.resize((260, 260), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.1))}.items():
        r = results.setdefault(name, [0, 0]); r[1] += 1; r[0] += decode(v, payload, name) == payload
for name, (ok, tot) in results.items():
    print(f"{name:14s} readable {ok}/{tot}   (first detector alone: {std_hits[name]}/{tot})")
sys.exit(0 if all(ok == tot for ok, tot in results.values()) else 1)
