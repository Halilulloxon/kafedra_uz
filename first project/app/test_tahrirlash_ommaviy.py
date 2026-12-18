# -*- coding: utf-8 -*-
"""
Kafedralar.uz — Shaxsiy ("private") ishni tahrirlab "Hamma uchun" (ommaviy) qilish testlari.
"""

import shutil
import tempfile
import time
from datetime import date

from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Dekanatlar, Foydalanuvchilar, Kafedralar, ilmiy_ishlari, oquvIshlari

PDF_BAYT = b"%PDF-1.4\n%test\n%%EOF\n"
TEMP_MEDIA = tempfile.mkdtemp(prefix="kafedra_edit_public_test_")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class TahrirlashOmmaviyTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.fakultet = Dekanatlar.objects.create(nomi="Kompyuter injiniringi")
        self.kafedra = Kafedralar.objects.create(nomi="Dasturiy injiniring", fakultet=self.fakultet)
        self.user = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            kafedra=self.kafedra,
            fakulteti=self.fakultet,
            ism="Sardor",
            familiya="Eshmatov",
            sharifi="Karimovich",
            gmail="sardor@univ.edu.uz",
            tugulgan_sana=date(1990, 5, 14),
            login_f="sardor_edit",
            parol=make_password("Parol123!"),
            accepted=True,
        )
        s = self.client.session
        s["user_id"] = self.user.id
        s["username"] = self.user.login_f
        s["last_activity"] = time.time()
        s.save()

    def test_01_private_patent_va_bosh_hammuallif_ilmiy_ishni_ommaviy_qilish(self):
        # 1) Avval "Hamma uchun" belgisiz ("Patent", hammuallifsiz) yuklaymiz
        create_resp = self.client.post(
            reverse("qoshish_ilmiy", kwargs={"user_id": self.user.id}),
            {
                "turi": "Patent",
                "nomi": "Shaxsiy patent ilmiy ish",
                "haqida": "Izoh matni",
                "muallif": str(self.user.id),
                "ish_mualliflari": "",
                "sana": "15/03/2026",
                "kategoriya": "Respublika",
                "fayl": SimpleUploadedFile("patent.pdf", PDF_BAYT, content_type="application/pdf"),
            },
        )
        self.assertEqual(create_resp.status_code, 302)
        ish = ilmiy_ishlari.objects.get(nomi="Shaxsiy patent ilmiy ish")
        self.assertFalse(ish.foreveryone)
        self.assertEqual(ish.turi, "patent")

        # Ommaviy sahifada hozircha ko'rinmasligi kerak
        self.assertNotContains(self.client.get(reverse("article")), "Shaxsiy patent ilmiy ish")

        # 2) Tahrirlash orqali "Hamma uchun" ni belgilab saqlaymiz (yangi fayl yuklamasdan)
        edit_url = reverse("tahrirlash_ilmiy", kwargs={"i_id": ish.id, "t_id": 1, "user_id": self.user.id})
        edit_resp = self.client.post(
            edit_url,
            {
                "turi": "patent",
                "nomi": "Shaxsiy patent ilmiy ish",
                "haqida": "Izoh matni",
                "muallif": str(self.user.id),
                "ish_mualliflari": "",
                "sana": "15/03/2026",
                "kategoriya": "Respublika",
                "foreveryone": "on",
            },
        )
        self.assertRedirects(edit_resp, reverse("ilmiy_ishlari", kwargs={"user_id": self.user.id}))

        ish.refresh_from_db()
        self.assertTrue(ish.foreveryone)
        self.assertContains(self.client.get(reverse("article")), "Shaxsiy patent ilmiy ish")
        self.assertContains(self.client.get(reverse("teacher1", kwargs={"id": self.user.id})), "Shaxsiy patent ilmiy ish")

    def test_02_private_uslubiy_ishni_tahrirlab_ommaviy_qilish(self):
        # "O‘quv qo‘llanma" (egri apostrof bilan) yuklanganda ham model bilan mos tushishi shart
        self.client.post(
            reverse("qoshish_oquv", kwargs={"user_id": self.user.id}),
            {
                "turi": "O\u2018quv qo\u2018llanma",
                "nomi": "Shaxsiy uslubiy qo'llanma",
                "haqida": "Izoh",
                "muallif": str(self.user.id),
                "ish_mualliflari": "",
                "sana": "10/04/2026",
                "betlar_soni": "45",
                "fayl": SimpleUploadedFile("qollanma.pdf", PDF_BAYT, content_type="application/pdf"),
            },
        )
        ish = oquvIshlari.objects.get(nomi="Shaxsiy uslubiy qo'llanma")
        self.assertFalse(ish.foreveryone)
        self.assertNotContains(self.client.get(reverse("book")), "Shaxsiy uslubiy qo&#x27;llanma")

        edit_url = reverse("tahrirlash_ilmiy", kwargs={"i_id": ish.id, "t_id": 0, "user_id": self.user.id})
        edit_resp = self.client.post(
            edit_url,
            {
                "turi": "O\u2018quv qo\u2018llanma",
                "nomi": "Shaxsiy uslubiy qo'llanma",
                "haqida": "Izoh",
                "muallif": str(self.user.id),
                "ish_mualliflari": "",
                "sana": "10/04/2026",
                "betlar_soni": "45",
                "foreveryone": "on",
            },
        )
        self.assertRedirects(edit_resp, reverse("oquv_ishlari", kwargs={"user_id": self.user.id}))

        ish.refresh_from_db()
        self.assertTrue(ish.foreveryone)
        self.assertContains(self.client.get(reverse("book")), "Shaxsiy uslubiy qo&#x27;llanma")

    def test_03_faylsiz_eski_ishni_tahrirlab_ommaviy_qilish_mumkin(self):
        ish = ilmiy_ishlari.objects.create(
            turi="Maqola",
            nomi="Faylsiz ilmiy maqola",
            muallif=self.user,
            ish_mualliflari="",
            sana=date(2026, 2, 1),
            kategoriya="Respublika",
            foreveryone=False,
        )
        edit_url = reverse("tahrirlash_ilmiy", kwargs={"i_id": ish.id, "t_id": 1, "user_id": self.user.id})
        resp = self.client.post(
            edit_url,
            {
                "turi": "Maqola",
                "nomi": "Faylsiz ilmiy maqola",
                "haqida": "",
                "muallif": str(self.user.id),
                "ish_mualliflari": "",
                "sana": "01/02/2026",
                "kategoriya": "Respublika",
                "foreveryone": "on",
            },
        )
        self.assertEqual(resp.status_code, 302)
        ish.refresh_from_db()
        self.assertTrue(ish.foreveryone)

    def test_04_notogri_url_kiritilsa_xato_sahifada_korinadi(self):
        ish = ilmiy_ishlari.objects.create(
            turi="Scopus",
            nomi="Notogri havolali maqola",
            muallif=self.user,
            ish_mualliflari="Sardor Eshmatov",
            sana=date(2026, 5, 1),
            kategoriya="Xalqaro",
            maqola_link="https://kjkj",
            foreveryone=False,
        )
        edit_url = reverse("tahrirlash_ilmiy", kwargs={"i_id": ish.id, "t_id": 1, "user_id": self.user.id})
        resp = self.client.post(
            edit_url,
            {
                "turi": "Scopus",
                "nomi": "Notogri havolali maqola",
                "haqida": "",
                "muallif": str(self.user.id),
                "ish_mualliflari": "Sardor Eshmatov",
                "sana": "01/05/2026",
                "kategoriya": "Xalqaro",
                "maqola_link": "https://kjkj",
                "foreveryone": "on",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "alert-danger")
        self.assertContains(resp, "URL")
