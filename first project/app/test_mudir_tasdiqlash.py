# -*- coding: utf-8 -*-
"""
Kafedralar.uz — Kafedra mudiri tomonidan yangi o'qituvchilarni tasdiqlash testlari.
"""

import time
from datetime import date

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from django.urls import reverse

from .models import Dekanatlar, Foydalanuvchilar, Kafedralar


class MudirOqituvchiTasdiqlashTests(TestCase):
    def setUp(self):
        self.fakultet = Dekanatlar.objects.create(nomi="Kompyuter injiniringi")
        self.kafedra_a = Kafedralar.objects.create(
            nomi="Dasturiy injiniring",
            fakultet=self.fakultet,
        )
        self.kafedra_b = Kafedralar.objects.create(
            nomi="Axborot xavfsizligi",
            fakultet=self.fakultet,
        )

        self.mudir_a = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="kafedra mudiri",
            kafedra=self.kafedra_a,
            fakulteti=self.fakultet,
            ism="Akmal",
            familiya="Rahimov",
            sharifi="Rustamovich",
            ilmiy_daraja="DSc",
            gmail="mudir.a@univ.edu.uz",
            tugulgan_sana=date(1980, 3, 10),
            login_f="mudir_a",
            parol=make_password("MudirParol123!"),
            accepted=True,
        )
        self.kafedra_a.mudir = self.mudir_a
        self.kafedra_a.save()

        self.yangi_oqituvchi = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            kafedra=self.kafedra_a,
            fakulteti=self.fakultet,
            ism="Jasur",
            familiya="Toshmatov",
            sharifi="Alisherovich",
            ilmiy_daraja="PhD",
            gmail="jasur@univ.edu.uz",
            tugulgan_sana=date(1994, 7, 21),
            login_f="jasur_new",
            parol=make_password("JasurParol123!"),
            accepted=False,
        )

        self.boshqa_kafedra_oqituvchi = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            kafedra=self.kafedra_b,
            fakulteti=self.fakultet,
            ism="Dilnoza",
            familiya="Karimova",
            sharifi="Olimovna",
            gmail="dilnoza@univ.edu.uz",
            tugulgan_sana=date(1995, 2, 11),
            login_f="dilnoza_b",
            parol=make_password("Dilnoza123!"),
            accepted=False,
        )

    def _login_sifatida(self, user):
        session = self.client.session
        session["user_id"] = user.id
        session["username"] = user.login_f
        session["last_activity"] = time.time()
        session.save()

    def test_01_mudir_panelida_kutilayotgan_oqituvchi_korinadi_va_tasdiqlanadi(self):
        # 1) Tasdiqlanmagan o'qituvchi tizimga kira olmaydi
        login_before = self.client.post(
            reverse("login"),
            {"login_f": "jasur_new", "password": "JasurParol123!"},
        )
        self.assertEqual(login_before.status_code, 200)
        self.assertIsNone(self.client.session.get("user_id"))

        # 2) Kafedra mudiri o'z panelida kutilayotgan o'qituvchini va hisoblagichni ko'radi
        self._login_sifatida(self.mudir_a)
        dash_resp = self.client.get(reverse("home2"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertEqual(dash_resp.context["kutilayotgan_oqituvchilar_soni"], 1)
        self.assertContains(dash_resp, "jasur_new")
        self.assertContains(dash_resp, "Tasdiqlashni kutayotgan yangi o'qituvchilar")

        # 3) GET so'rovi holatni o'zgartirmasligi shart
        tasdiq_url = reverse("tasdiqlash_oqituvchi", kwargs={"oqituvchi_id": self.yangi_oqituvchi.id})
        self.client.get(tasdiq_url)
        self.yangi_oqituvchi.refresh_from_db()
        self.assertFalse(self.yangi_oqituvchi.accepted)

        # 4) POST orqali mudir o'qituvchini tasdiqlaydi
        post_resp = self.client.post(tasdiq_url, {"amal": "tasdiqlash"})
        self.assertEqual(post_resp.status_code, 302)
        self.yangi_oqituvchi.refresh_from_db()
        self.assertTrue(self.yangi_oqituvchi.accepted)
        self.assertTrue(self.kafedra_a.oqituvchilar.filter(id=self.yangi_oqituvchi.id).exists())

        # 5) Endi yangi o'qituvchi o'z login va paroli bilan tizimga kira oladi
        self.client.logout()
        login_after = self.client.post(
            reverse("login"),
            {"login_f": "jasur_new", "password": "JasurParol123!"},
        )
        self.assertRedirects(login_after, reverse("home1"))

    def test_02_mudir_boshqa_kafedra_oqituvchisini_tasdiqlay_olmaydi(self):
        self._login_sifatida(self.mudir_a)
        begona_url = reverse(
            "tasdiqlash_oqituvchi",
            kwargs={"oqituvchi_id": self.boshqa_kafedra_oqituvchi.id},
        )
        resp = self.client.post(begona_url, {"amal": "tasdiqlash"})
        self.assertEqual(resp.status_code, 403)
        self.boshqa_kafedra_oqituvchi.refresh_from_db()
        self.assertFalse(self.boshqa_kafedra_oqituvchi.accepted)

    def test_03_oddiy_oqituvchi_tasdiqlash_huquqiga_ega_emas(self):
        faol_oqituvchi = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            kafedra=self.kafedra_a,
            fakulteti=self.fakultet,
            ism="Aziz",
            familiya="Nazarov",
            sharifi="Salimovich",
            gmail="aziz@univ.edu.uz",
            tugulgan_sana=date(1992, 4, 4),
            login_f="aziz_teacher",
            parol=make_password("Aziz123!"),
            accepted=True,
        )
        self._login_sifatida(faol_oqituvchi)
        tasdiq_url = reverse("tasdiqlash_oqituvchi", kwargs={"oqituvchi_id": self.yangi_oqituvchi.id})
        resp = self.client.post(tasdiq_url, {"amal": "tasdiqlash"})
        self.assertEqual(resp.status_code, 403)
        self.yangi_oqituvchi.refresh_from_db()
        self.assertFalse(self.yangi_oqituvchi.accepted)

    def test_04_mudir_yuqori_lavozimli_hisobni_tasdiqlay_olmaydi(self):
        soxta_dekan = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="dekan",
            kafedra=self.kafedra_a,
            fakulteti=self.fakultet,
            ism="Soxta",
            familiya="Dekan",
            sharifi="Testovich",
            gmail="soxta.dekan@univ.edu.uz",
            tugulgan_sana=date(1985, 1, 1),
            login_f="soxta_dekan",
            parol=make_password("Soxta123!"),
            accepted=False,
        )
        self._login_sifatida(self.mudir_a)
        url = reverse("tasdiqlash_oqituvchi", kwargs={"oqituvchi_id": soxta_dekan.id})
        resp = self.client.post(url, {"amal": "tasdiqlash"})
        self.assertEqual(resp.status_code, 403)
        soxta_dekan.refresh_from_db()
        self.assertFalse(soxta_dekan.accepted)

    def test_05_ommaviy_tasdiqlash_va_tasdiqni_bekor_qilish(self):
        ikkinchi_oqituvchi = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            kafedra=self.kafedra_a,
            fakulteti=self.fakultet,
            ism="Malika",
            familiya="Yusupova",
            sharifi="Anvarovna",
            gmail="malika@univ.edu.uz",
            tugulgan_sana=date(1996, 9, 12),
            login_f="malika_new",
            parol=make_password("Malika123!"),
            accepted=False,
        )
        self._login_sifatida(self.mudir_a)

        # Barchasini tasdiqlash faqat mudirning o'z kafedrasidagi o'qituvchilarni tasdiqlaydi
        bulk_resp = self.client.post(reverse("tasdiqlash_barcha_oqituvchilar"))
        self.assertEqual(bulk_resp.status_code, 302)
        self.yangi_oqituvchi.refresh_from_db()
        ikkinchi_oqituvchi.refresh_from_db()
        self.boshqa_kafedra_oqituvchi.refresh_from_db()
        self.assertTrue(self.yangi_oqituvchi.accepted)
        self.assertTrue(ikkinchi_oqituvchi.accepted)
        self.assertFalse(self.boshqa_kafedra_oqituvchi.accepted)

        # Tasdiqni vaqtincha bekor qilish
        revoke_url = reverse("tasdiqlash_oqituvchi", kwargs={"oqituvchi_id": ikkinchi_oqituvchi.id})
        self.client.post(revoke_url, {"amal": "bekor_qilish"})
        ikkinchi_oqituvchi.refresh_from_db()
        self.assertFalse(ikkinchi_oqituvchi.accepted)
