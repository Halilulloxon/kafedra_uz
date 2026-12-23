# -*- coding: utf-8 -*-
"""
Kafedralar.uz — Parolni xavfsiz qayta tiklash moduli.

Ishlash tamoyili:
- Django'ning kriptografik `django.core.signing` (HMAC-SHA256) imzosidan foydalanadi.
- Token ichida foydalanuvchi ID si (`uid`) va joriy parol xeshining qisqa barmoq izi (`ph`)
  saqlanadi. Parol yangilanishi bilanoq eski token o'z-o'zidan yaroqsiz bo'ladi (bir martalik).
- Tokenning amal qilish muddati: 30 daqiqa (1800 soniya).
"""

import hashlib
import logging
import os
import secrets
from email.mime.image import MIMEImage

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMultiAlternatives

from .models import Foydalanuvchilar

logger = logging.getLogger(__name__)

TOKEN_SALT = "kafedralar-uz-parol-tiklash-v1"
TOKEN_MAX_AGE_SECONDS = 1800  # 30 daqiqa


def _parol_fingerprint(parol_qiymati: str) -> str:
    raw = (parol_qiymati or "").encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def yaratish_tiklash_token(foydalanuvchi: Foydalanuvchilar) -> str:
    payload = {
        "uid": foydalanuvchi.id,
        "ph": _parol_fingerprint(foydalanuvchi.parol),
    }
    return signing.dumps(payload, salt=TOKEN_SALT)


def tekshirish_tiklash_token(token: str, max_age: int = TOKEN_MAX_AGE_SECONDS):
    """Tokenni tekshiradi va `(foydalanuvchi, holat)` juftligini qaytaradi.

    `holat` qiymatlari:
    - `'ok'`      — token haqiqiy va foydalanuvchi topildi;
    - `'expired'` — 30 daqiqalik muddat tugagan;
    - `'used'`    — ushbu havola orqali parol allaqachon yangilangan;
    - `'invalid'` — token buzilgan yoki noto'g'ri.
    """
    if not token:
        return None, "invalid"

    try:
        data = signing.loads(token, salt=TOKEN_SALT, max_age=max_age)
    except signing.SignatureExpired:
        return None, "expired"
    except signing.BadSignature:
        return None, "invalid"

    if not isinstance(data, dict) or "uid" not in data or "ph" not in data:
        return None, "invalid"

    foydalanuvchi = Foydalanuvchilar.objects.filter(id=data["uid"]).first()
    if foydalanuvchi is None:
        return None, "invalid"

    joriy_fp = _parol_fingerprint(foydalanuvchi.parol)
    if not secrets.compare_digest(joriy_fp, str(data["ph"])):
        return None, "used"

    return foydalanuvchi, "ok"


def tekshirish_parol_kuchi(parol: str) -> str:
    """Yangi parol talablarga mos bo'lsa bo'sh satr `''`, aks holda xato matnini qaytaradi."""
    if not parol:
        return "Yangi parolni kiriting."
    if len(parol) < 6:
        return "Parol kamida 6 ta belgidan iborat bo'lishi kerak."
    if len(parol) > 128:
        return "Parol juda uzun (maksimal 128 ta belgi)."
    return ""


def smtp_sozlanganmi() -> bool:
    backend = getattr(settings, "EMAIL_BACKEND", "")
    if backend != "django.core.mail.backends.smtp.EmailBackend":
        return True
    return bool(getattr(settings, "EMAIL_HOST_USER", "") and getattr(settings, "EMAIL_HOST_PASSWORD", ""))


def yuborish_tiklash_email(foydalanuvchi: Foydalanuvchilar, reset_url: str) -> bool:
    """Foydalanuvchi elektron pochtasiga parolni tiklash havolasini yuboradi."""
    if not foydalanuvchi.gmail:
        return False

    if not smtp_sozlanganmi():
        if getattr(settings, "DEBUG", False):
            logger.warning(
                "[DEV] SMTP sozlanmagan. %s (%s) uchun parolni tiklash havolasi: %s",
                foydalanuvchi.login_f,
                foydalanuvchi.gmail,
                reset_url,
            )
            print(f"\n[Kafedralar.uz DEV] Parolni tiklash havolasi ({foydalanuvchi.login_f}): {reset_url}\n")
        return False

    full_name = f"{foydalanuvchi.familiya} {foydalanuvchi.ism} {foydalanuvchi.sharifi}".strip()
    subject = "Kafedralar.uz — Parolni qayta tiklash"
    sender_addr = getattr(settings, "EMAIL_HOST_USER", "") or "noreply@kafedralar.uz"
    from_email = f'"Kafedralar.uz" <{sender_addr}>'

    text_content = (
        f"Assalomu alaykum, {full_name}!\n\n"
        f"Kafedralar.uz tizimidagi hisobingiz uchun parolni qayta tiklash so'rovi qabul qilindi.\n"
        f"Sizning loginingiz: {foydalanuvchi.login_f}\n\n"
        f"Yangi parol o'rnatish uchun quyidagi havolani oching (amal qilish muddati 30 daqiqa):\n"
        f"{reset_url}\n\n"
        f"Agar bu so'rovni siz yubormagan bo'lsangiz, ushbu xatga e'tibor bermang — "
        f"joriy parolingiz o'zgarishsiz qoladi.\n\n"
        f"Hurmat bilan,\nKafedralar.uz platformasi"
    )

    logo_candidates = [
        os.path.join(settings.BASE_DIR, "static", "app", "app-assets", "images", "logo", "logo.png"),
        os.path.join(settings.BASE_DIR, "app", "static", "app", "app-assets", "images", "logo", "logo.png"),
    ]
    logo_path = next((p for p in logo_candidates if os.path.exists(p)), logo_candidates[0])
    has_logo = os.path.exists(logo_path)
    logo_html = (
        '<div style="margin-bottom:16px;"><img src="cid:logo_image" alt="Kafedralar.uz" '
        'style="height:80px;width:auto;display:inline-block;"></div>'
        if has_logo
        else ""
    )

    html_content = f"""<!DOCTYPE html>
<html lang="uz">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{subject}</title>
</head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#f1f5f9;padding:36px 16px;">
    <tr>
      <td align="center">
        <table width="580" cellpadding="0" cellspacing="0" border="0"
               style="max-width:580px;width:100%;background:#ffffff;border-radius:16px;overflow:hidden;box-shadow:0 4px 24px rgba(15,23,42,0.08);">
          <tr>
            <td style="background:linear-gradient(135deg,#0f172a 0%,#1e3a8a 100%);padding:32px 36px;text-align:center;">
              {logo_html}
              <h1 style="margin:0;color:#ffffff;font-size:22px;font-weight:700;">Parolni qayta tiklash</h1>
              <p style="margin:8px 0 0;color:rgba(255,255,255,0.75);font-size:13px;">Kafedralar.uz &mdash; Xavfsizlik xizmati</p>
            </td>
          </tr>
          <tr>
            <td style="padding:32px 36px 24px;color:#334155;font-size:15px;line-height:1.7;">
              <p style="margin:0 0 16px;">Assalomu alaykum, <strong>{full_name}</strong>!</p>
              <p style="margin:0 0 16px;">
                Sizning <strong>Kafedralar.uz</strong> platformasidagi hisobingiz uchun parolni yangilash so'rovi kelib tushdi.
              </p>
              <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 16px;margin:0 0 22px;font-size:14px;">
                Hisob loginingiz: <strong style="color:#0f172a;">{foydalanuvchi.login_f}</strong><br>
                Havola amal qilish muddati: <strong style="color:#1d4ed8;">30 daqiqa</strong>
              </div>
              <div style="text-align:center;margin:26px 0;">
                <a href="{reset_url}"
                   style="display:inline-block;background:#1d4ed8;color:#ffffff;text-decoration:none;font-size:15px;font-weight:700;padding:14px 34px;border-radius:10px;">
                  Yangi parol o'rnatish &rarr;
                </a>
              </div>
              <p style="margin:0;font-size:13px;color:#64748b;">
                Agar ushbu so'rovni siz yubormagan bo'lsangiz, xatga e'tibor bermang — hisobingiz xavfsiz holatda qoladi.
              </p>
            </td>
          </tr>
          <tr>
            <td style="background:#0f172a;padding:20px 36px;text-align:center;color:#94a3b8;font-size:12px;">
              &copy; 2026 Kafedralar.uz &bull; Universitet ilmiy va o'quv faoliyati monitoringi tizimi
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    try:
        email = EmailMultiAlternatives(subject, text_content, from_email, [foydalanuvchi.gmail])
        email.attach_alternative(html_content, "text/html")
        if has_logo:
            try:
                with open(logo_path, "rb") as f:
                    logo = MIMEImage(f.read())
                    logo.add_header("Content-ID", "<logo_image>")
                    logo.add_header("Content-Disposition", "inline", filename="logo.png")
                    email.attach(logo)
            except OSError:
                pass
        email.send(fail_silently=False)
        return True
    except Exception as exc:
        logger.exception("Parolni tiklash xatini yuborishda xatolik: %s", exc)
        return False
