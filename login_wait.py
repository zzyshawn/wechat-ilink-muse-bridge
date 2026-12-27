#!/usr/bin/env python3
"""Local wrapper: fetch QR, print image path, wait for scan confirm.

Keeps the QR id (a login credential) inside this process instead of
printing it to a log. Exits with cmd_login's code (0 = LOGIN_OK).

Supports --instance NAME (parsed by ilink at import time), so each
bot instance logs into its own data dir:
  python3 login_wait.py --instance xiaohao

When the server returns only a QR_URL (no image), rendering a PNG
locally is best-effort: if the optional `qrcode` package is importable
(e.g. installed under ~/tools/qrcode-lib), save login-qr.png (0600)
into the instance data dir and print its path; otherwise just the
QR_URL line from ilink is printed and the operator opens it manually.
"""
import os
import sys

import ilink


def _maybe_render_qr_png(data):
    img = (data or {}).get("qrcode_img_content") or ""
    if not img.startswith("http"):
        return  # server already gave an image; _print_qrcode saved it
    extra = os.path.expanduser("~/tools/qrcode-lib")
    if os.path.isdir(extra) and extra not in sys.path:
        sys.path.insert(0, extra)
    try:
        import qrcode
    except ImportError:
        return  # optional dependency: QR_URL line is enough
    try:
        path = os.path.join(ilink.BRIDGE, "login-qr.png")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            qrcode.make(img).save(f, format="PNG")
        os.chmod(path, 0o600)
        print(f"QR_IMAGE:{path}")
    except Exception as e:
        print(f"QR_RENDER_FAILED:{type(e).__name__}")


def main():
    data = ilink._fetch_qrcode()
    code = ilink._print_qrcode(data)
    _maybe_render_qr_png(data)
    sys.stdout.flush()
    return ilink.cmd_login(code, wait_secs=600)


if __name__ == "__main__":
    raise SystemExit(main())
