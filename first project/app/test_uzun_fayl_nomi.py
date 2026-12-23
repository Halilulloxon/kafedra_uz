# -*- coding: utf-8 -*-
"""
Kafedralar.uz — Juda uzun fayl nomlarini avtomatik qisqartirish testlari.
"""

import os
import shutil
import tempfile
import time
from datetime import date

from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (
    Dekanatlar,
    Foydalanuvchilar,
    Kafedralar,
    ilmiy_ishlari,
    oquvIshlari,
    qisqartir_fayl_nomi,
)

PDF_BAYT = b"%PDF-1.4\n%test\n%%EOF\n"
TEMP_MEDIA = tempfile.mkdtemp(prefix="kafedra_long_name_test_")

SCREENSHOT_FILENAME = (
    "Maqola_TATU_2019_27-28-fevral1-maqola-"
    "_Ядгаров_Т_Г._Х.Алиқулов_А._Разработка_базы_данных_"
    "teachers_db_в_системе_credit_systems_методика_использования_данных.pdf"
)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class UzunFaylNomiTests(TestCase):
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
            ism="Akmal",
            familiya="Aliqulov",
            sharifi="Rustamovich",
            gmail="akmal@univ.edu.uz",
            tugulgan_sana=date(1988, 4, 10),
            login_f="akmal_longfile",
            parol=make_password("Parol123!"),
            accepted=True,
        )
        s = self.client.session
        s["user_id"] = self.user.id
        s["username"] = self.user.login_f
        s["last_activity"] = time.time()
        s.save()

    def test_01_skrinshotdagi_uzun_nom_ilmiy_ishga_saqlanadi(self):
        self.assertGreater(len(SCREENSHOT_FILENAME), 140)
        resp = self.client.post(
            reverse("qoshish_ilmiy", kwargs={"user_id": self.user.id}),
            {
                "turi": "Maqola",
                "nomi": "TATU 2019 maqola",
                "haqida": "Kirill va lotin aralash uzun fayl nomi testi",
                "muallif": str(self.user.id),
                "ish_mualliflari": "Yadgarov T.G., Aliqulov A.",
                "sana": "27/02/2019",
                "kategoriya": "Respublika",
                "fayl": SimpleUploadedFile(SCREENSHOT_FILENAME, PDF_BAYT, content_type="application/pdf"),
            },
        )
        self.assertEqual(resp.status_code, 302)
        ish = ilmiy_ishlari.objects.get(nomi="TATU 2019 maqola")
        self.assertTrue(ish.fayl.name.startswith("ilmiy_ishlari/"))
        self.assertTrue(ish.fayl.name.endswith(".pdf"))
        self.assertLessEqual(len(ish.fayl.name), 100)
        self.assertTrue(os.path.exists(ish.fayl.path))

    def test_02_bir_xil_uzun_nom_ikki_marta_yuklanganda_xato_bermaydi(self):
        for idx in (1, 2):
            resp = self.client.post(
                reverse("qoshish_ilmiy", kwargs={"user_id": self.user.id}),
                {
                    "turi": "Maqola",
                    "nomi": f"Takroriy uzun fayl {idx}",
                    "haqida": "",
                    "muallif": str(self.user.id),
                    "ish_mualliflari": "",
                    "sana": "10/03/2026",
                    "kategoriya": "Respublika",
                    "fayl": SimpleUploadedFile(SCREENSHOT_FILENAME, PDF_BAYT, content_type="application/pdf"),
                },
            )
            self.assertEqual(resp.status_code, 302)

        ish1 = ilmiy_ishlari.objects.get(nomi="Takroriy uzun fayl 1")
        ish2 = ilmiy_ishlari.objects.get(nomi="Takroriy uzun fayl 2")
        self.assertNotEqual(ish1.fayl.name, ish2.fayl.name)
        self.assertTrue(ish1.fayl.name.endswith(".pdf"))
        self.assertTrue(ish2.fayl.name.endswith(".pdf"))
        self.assertTrue(os.path.exists(ish1.fayl.path))
        self.assertTrue(os.path.exists(ish2.fayl.path))

    def test_03_280_belgili_nom_tahrirlash_va_uslubiy_ishda_ham_ishlaydi(self):
        juda_uzun = ("Ilmiy_uslubiy_fayl_Разработка_" * 10) + ".pdf"
        self.assertGreaterEqual(len(juda_uzun), 280)

        # Uslubiy ish qo'shish (OquvForm)
        resp_oquv = self.client.post(
            reverse("qoshish_oquv", kwargs={"user_id": self.user.id}),
            {
                "turi": "Darslik",
                "nomi": "Juda uzun faylli darslik",
                "haqida": "",
                "muallif": str(self.user.id),
                "ish_mualliflari": "",
                "sana": "12/05/2026",
                "betlar_soni": "120",
                "fayl": SimpleUploadedFile(juda_uzun, PDF_BAYT, content_type="application/pdf"),
            },
        )
        self.assertEqual(resp_oquv.status_code, 302)
        oq = oquvIshlari.objects.get(nomi="Juda uzun faylli darslik")
        self.assertTrue(oq.fayl.name.startswith("oquv_ishlari/"))
        self.assertTrue(oq.fayl.name.endswith(".pdf"))
        self.assertLessEqual(len(oq.fayl.name), 100)
        self.assertTrue(os.path.exists(oq.fayl.path))

        # Ilmiy ishni tahrirlashda yangi 280+ belgili fayl yuklash (IlmiyForm)
        ish = ilmiy_ishlari.objects.create(
            turi="Scopus",
            nomi="Tahrirlanadigan uzun fayl",
            muallif=self.user,
            ish_mualliflari="",
            sana=date(2026, 5, 1),
            kategoriya="Xalqaro",
            foreveryone=False,
        )
        resp_edit = self.client.post(
            reverse("tahrirlash_ilmiy", kwargs={"i_id": ish.id, "t_id": 1, "user_id": self.user.id}),
            {
                "turi": "Scopus",
                "nomi": "Tahrirlanadigan uzun fayl",
                "haqida": "",
                "muallif": str(self.user.id),
                "ish_mualliflari": "",
                "sana": "01/05/2026",
                "kategoriya": "Xalqaro",
                "fayl": SimpleUploadedFile(juda_uzun, PDF_BAYT, content_type="application/pdf"),
            },
        )
        self.assertEqual(resp_edit.status_code, 302)
        ish.refresh_from_db()
        self.assertTrue(ish.fayl.name.startswith("ilmiy_ishlari/"))
        self.assertTrue(ish.fayl.name.endswith(".pdf"))
        self.assertLessEqual(len(ish.fayl.name), 100)
        self.assertTrue(os.path.exists(ish.fayl.path))

    def test_04_qisqartir_fayl_nomi_chegara_holatlari(self):
        self.assertEqual(qisqartir_fayl_nomi("short.pdf"), "short.pdf")
        self.assertEqual(qisqartir_fayl_nomi(""), "fayl")
        qisqa = qisqartir_fayl_nomi("a" * 120 + ".docx", max_stem=60)
        self.assertEqual(qisqa, "a" * 60 + ".docx")
