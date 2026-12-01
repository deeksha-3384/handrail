"""Generate the Arena QR code image.

Usage: python scripts/make_qr.py https://YOUR-APP.vercel.app/inject
Writes frontend/src/app/inject/qr/inject-qr.png, shown at /inject/qr.
"""
import sys
from pathlib import Path

import qrcode

OUT = Path(__file__).resolve().parent.parent / "frontend" / "src" / "app" / "inject" / "qr" / "inject-qr.png"


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].startswith(("http://", "https://")):
        sys.exit("Usage: python scripts/make_qr.py https://your-app.example/inject")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    qrcode.make(sys.argv[1], box_size=12, border=4).save(OUT)
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()