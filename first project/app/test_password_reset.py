# -*- coding: utf-8 -*-
"""
Kafedralar.uz — Parolni qayta tiklash ("Parolni unutdingizmi?") avtomatik testlari.
"""

import re
from datetime import date

from django.contrib.auth.hashers import check_password, make_password
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from . import password_reset
from .models import Foydalanuvchilar


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ParolTiklashTests(TestCase):
    def setUp(self):
        cache.clear()
        self.eski_parol = "EskiParol123!"
        self.user = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            ism="Sardor",
            familiya="Eshmatov",
            sharifi="Karimovich",
            ilmiy_daraja="PhD",
            gmail="sardor.test@univ.edu.uz",
            tugulgan_sana=date(1990, 5, 14),
            login_f="sardor_test",
            parol=make_password(self.eski_parol),
            accepted=True,
        )
        # Ro'yxatdan o'tish signalidan kelgan xatlarni tozalaymiz
        mail.outbox.clear()

    def test_01_login_sahifasida_parolni_unutdingizmi_havolasi_bor(self):
        resp = self.client.get(reverse("login"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Parolni unutdingizmi?")
        self.assertContains(resp, reverse("parol_tiklash"))

    def test_02_login_yoki_email_orqali_sorov_xat_yuboradi(self):
        # 1) Login orqali
        resp1 = self.client.post(reverse("parol_tiklash"), {"ident": "sardor_test"})
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, "So'rov qabul qilindi!")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["sardor.test@univ.edu.uz"])
        self.assertIn("sardor_test", mail.outbox[0].body)
        self.assertIn("/parolni-tiklash/", mail.outbox[0].body)

        mail.outbox.clear()

        # 2) Email orqali (katta-kichik harflarga sezgir emas)
        resp2 = self.client.post(reverse("parol_tiklash"), {"ident": "SARDOR.TEST@univ.edu.uz"})
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["sardor.test@univ.edu.uz"])

    def test_03_mavjud_bolmagan_hisobda_xat_ketmaydi_va_malumot_oshkor_etilmaydi(self):
        resp = self.client.post(reverse("parol_tiklash"), {"ident": "noma_lum@univ.edu.uz"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(resp, "30 daqiqa")

    def test_04_bir_xil_emailga_ega_ikki_hisobda_xatolik_chiqmaydi(self):
        Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            ism="Sardor",
            familiya="Ikkinchi",
            sharifi="Karimovich",
            gmail="sardor.test@univ.edu.uz",
            tugulgan_sana=date(1991, 1, 1),
            login_f="sardor_alias",
            parol=make_password("AliasParol123"),
            accepted=True,
        )
        mail.outbox.clear()

        resp = self.client.post(reverse("parol_tiklash"), {"ident": "sardor.test@univ.edu.uz"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

    def test_05_toliq_tiklash_zanjiri_va_token_bir_martalik_ekani(self):
        # 1) Email yuborish
        self.client.post(reverse("parol_tiklash"), {"ident": "sardor_test"})
        self.assertEqual(len(mail.outbox), 1)

        match = re.search(r"/parolni-tiklash/([^/\s]+)/", mail.outbox[0].body)
        self.assertIsNotNone(match)
        token = match.group(1)
        tasdiq_url = reverse("parol_tiklash_tasdiq", kwargs={"token": token})

        # 2) Havolani ochish va Referrer-Policy sarlavhasini tekshirish
        get_resp = self.client.get(tasdiq_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp["Referrer-Policy"], "no-referrer")
        self.assertContains(get_resp, "sardor_test")

        # 3) Mos kelmaydigan parollar rad etilishi kerak
        bad_resp = self.client.post(
            tasdiq_url,
            {"parol": "YangiParol99!", "parolni_tasdiqlang": "BoshqaParol99!"},
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, "mos kelmadi")

        # 4) Juda qisqa parol rad etilishi kerak
        short_resp = self.client.post(
            tasdiq_url,
            {"parol": "12345", "parolni_tasdiqlang": "12345"},
        )
        self.assertEqual(short_resp.status_code, 200)
        self.assertContains(short_resp, "kamida 6 ta")

        # 5) To'g'ri yangi parol saqlanadi va login sahifasiga yo'naltiriladi
        yangi_parol = "YangiKuchliParol2026!"
        ok_resp = self.client.post(
            tasdiq_url,
            {"parol": yangi_parol, "parolni_tasdiqlang": yangi_parol},
        )
        self.assertRedirects(ok_resp, reverse("login"))

        self.user.refresh_from_db()
        self.assertTrue(check_password(yangi_parol, self.user.parol))
        self.assertFalse(check_password(self.eski_parol, self.user.parol))

        # 6) Ishlatilgan token ikkinchi marta ochilganda "used" sifatida bloklanadi
        reuse_resp = self.client.get(tasdiq_url)
        self.assertEqual(reuse_resp.status_code, 200)
        self.assertContains(reuse_resp, "allaqachon yangilangan")

        # 7) Yangi parol bilan tizimga muvaffaqiyatli kiriladi
        login_resp = self.client.post(
            reverse("login"),
            {"login_f": "sardor_test", "password": yangi_parol},
        )
        self.assertEqual(login_resp.status_code, 302)
        self.assertEqual(self.client.session.get("user_id"), self.user.id)

    def test_06_muddati_otgan_va_buzilgan_tokenlar_rad_etiladi(self):
        token = password_reset.yaratish_tiklash_token(self.user)

        # Muddati o'tgan token (max_age=-1)
        foydalanuvchi, holat = password_reset.tekshirish_tiklash_token(token, max_age=-1)
        self.assertIsNone(foydalanuvchi)
        self.assertEqual(holat, "expired")

        # Buzilgan (soxtalashtirilgan) token
        bad_url = reverse("parol_tiklash_tasdiq", kwargs={"token": token + "soxta"})
        resp = self.client.get(bad_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Havola yaroqsiz")

    def test_07_rate_limit_ortiqcha_sorovlarni_cheklaydi(self):
        for _ in range(6):
            r = self.client.post(reverse("parol_tiklash"), {"ident": "sardor_test"})
            self.assertEqual(r.status_code, 200)

        cheklangan = self.client.post(reverse("parol_tiklash"), {"ident": "sardor_test"})
        self.assertEqual(cheklangan.status_code, 200)
        self.assertContains(cheklangan, "10 daqiqadan")
