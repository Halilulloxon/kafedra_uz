# -*- coding: utf-8 -*-
"""
Kafedralar.uz — "Yuklab olishga ruxsat" (faylni faqat o'qish) himoyasi testlari.
"""

import base64
import io
import os
import shutil
import tempfile
import time
import zipfile
from datetime import date

from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Dekanatlar, Foydalanuvchilar, Kafedralar, ilmiy_ishlari, oquvIshlari

PDF_BAYT = b"%PDF-1.4\n%maxfiy-mazmun-12345\n%%EOF\n"
TEMP_MEDIA = tempfile.mkdtemp(prefix="kafedra_media_test_")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class YuklabOlishRuxsatiTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def _user(self, login, rol="oqituvchi", kafedra=None, fam="Test"):
        return Foydalanuvchilar.objects.create(
            foydalanuvchi_rol=rol, kafedra=kafedra, fakulteti=self.fakultet,
            ism="Ism", familiya=fam + login, sharifi="Sharif",
            gmail=f"{login}@univ.edu.uz", tugulgan_sana=date(1990, 1, 1),
            login_f=login, parol=make_password("Parol123!"), accepted=True,
        )

    def setUp(self):
        self.fakultet = Dekanatlar.objects.create(nomi="Fakultet A")
        self.kafedra = Kafedralar.objects.create(nomi="Kafedra A", fakultet=self.fakultet)
        self.kafedra_b = Kafedralar.objects.create(nomi="Kafedra B", fakultet=self.fakultet)
        self.muallif = self._user("muallif", kafedra=self.kafedra, fam="Muallifov")
        self.begona = self._user("begona", kafedra=self.kafedra_b, fam="Begonaov")
        self.mudir = self._user("mudir", rol="kafedra mudiri", kafedra=self.kafedra, fam="Mudirov")

        self.yopiq = ilmiy_ishlari.objects.create(
            turi="Maqola", nomi="Yuklab olish taqiqlangan maqola", muallif=self.muallif,
            ish_mualliflari="Muallifov", sana=date(2026, 1, 1), kategoriya="Respublika",
            fayl=SimpleUploadedFile("yopiq.pdf", PDF_BAYT, content_type="application/pdf"),
            foreveryone=True, yuklab_olish=False,
        )
        self.ochiq = ilmiy_ishlari.objects.create(
            turi="Maqola", nomi="Yuklab olish ruxsat etilgan maqola", muallif=self.muallif,
            ish_mualliflari="Muallifov", sana=date(2026, 1, 1), kategoriya="Respublika",
            fayl=SimpleUploadedFile("ochiq.pdf", PDF_BAYT, content_type="application/pdf"),
            foreveryone=True, yuklab_olish=True,
        )

    def _kirish(self, user):
        s = self.client.session
        s["user_id"] = user.id
        s["username"] = user.login_f
        s["last_activity"] = time.time()
        s.save()

    @staticmethod
    def _bayt(resp):
        return b"".join(resp.streaming_content) if resp.streaming else resp.content

    def test_01_ruxsatsiz_fayl_togridan_togri_ochilganda_oqish_sahifasi_chiqadi(self):
        for sarlavhalar in ({}, {"HTTP_SEC_FETCH_DEST": "document", "HTTP_SEC_FETCH_SITE": "none"}):
            resp = self.client.get(self.yopiq.fayl.url, **sarlavhalar)
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp["X-Yuklab-Ruxsat"], "0")
            self.assertIn("text/html", resp["Content-Type"])
            self.assertNotIn(b"maxfiy-mazmun", self._bayt(resp))
            self.assertContains(resp, "Faqat o'qish uchun")

    def test_02_ruxsatsiz_fayl_faqat_sayt_ichidagi_oynada_korsatiladi(self):
        resp = self.client.get(self.yopiq.fayl.url, HTTP_SEC_FETCH_DEST="object", HTTP_SEC_FETCH_SITE="same-origin")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertEqual(resp["Content-Disposition"], "inline")
        self.assertIn(b"maxfiy-mazmun", self._bayt(resp))

        # Sayt ichidagi Canvas o'quvchi (X-Kafedra-Reader: 1, same-origin) ham inline PDF oladi
        canvas_ok = self.client.get(
            self.yopiq.fayl.url,
            HTTP_SEC_FETCH_DEST="empty",
            HTTP_SEC_FETCH_SITE="same-origin",
            HTTP_X_KAFEDRA_READER="1",
        )
        self.assertEqual(canvas_ok.status_code, 200)
        self.assertEqual(canvas_ok["Content-Type"], "application/pdf")
        self.assertIn(b"maxfiy-mazmun", self._bayt(canvas_ok))

        # Boshqa saytdan joylashtirish (cross-site) yoki oddiy fetch/yuklab olish so'rovi rad etiladi
        tashqi = self.client.get(self.yopiq.fayl.url, HTTP_SEC_FETCH_DEST="object", HTTP_SEC_FETCH_SITE="cross-site")
        self.assertNotIn(b"maxfiy-mazmun", self._bayt(tashqi))
        tashqi_reader = self.client.get(
            self.yopiq.fayl.url,
            HTTP_SEC_FETCH_DEST="empty",
            HTTP_SEC_FETCH_SITE="cross-site",
            HTTP_X_KAFEDRA_READER="1",
        )
        self.assertEqual(tashqi_reader.status_code, 403)
        fetch = self.client.get(self.yopiq.fayl.url, HTTP_SEC_FETCH_DEST="empty", HTTP_SEC_FETCH_SITE="same-origin")
        self.assertEqual(fetch.status_code, 403)
        self.assertNotIn(b"maxfiy-mazmun", self._bayt(fetch))

    def test_03_ruxsat_berilgan_fayl_yuklab_olinadi(self):
        resp = self.client.get(self.ochiq.fayl.url, HTTP_SEC_FETCH_DEST="document")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["X-Yuklab-Ruxsat"], "1")
        self.assertIn(b"maxfiy-mazmun", self._bayt(resp))

    def test_04_yuklab_olish_checkboxi_hamma_joyda_bir_xil_ishlaydi(self):
        # Muallifning o'zi kirgan bo'lsa ham checkbox belgilanmagan ish yuklab olinmaydi
        self._kirish(self.muallif)
        resp = self.client.get(self.yopiq.fayl.url, HTTP_SEC_FETCH_DEST="document")
        self.assertEqual(resp["X-Yuklab-Ruxsat"], "0")
        self.assertNotIn(b"maxfiy-mazmun", self._bayt(resp))

        # Checkbox belgilangan ish esa yuklab olinadi
        resp_ok = self.client.get(self.ochiq.fayl.url, HTTP_SEC_FETCH_DEST="document")
        self.assertEqual(resp_ok["X-Yuklab-Ruxsat"], "1")
        self.assertIn(b"maxfiy-mazmun", self._bayt(resp_ok))

        # /article/ va /teacher1/<id>/ sahifalarida yopiq ishda download tugmasi chiqmaydi
        for url in (reverse("article"), reverse("teacher1", kwargs={"id": self.muallif.id})):
            html = self.client.get(url).content.decode("utf-8")
            self.assertNotIn(f'href="{self.yopiq.get_fayl_url}" download', html)
            self.assertIn(f'href="{self.ochiq.get_fayl_url}" download', html)

        # /book/ sahifasi va eski (yuklab_olish berilmagan) yozuvlar: default=False bo'ladi
        eski_kitob = oquvIshlari.objects.create(
            turi="Darslik", nomi="Eski kitob", muallif=self.muallif,
            ish_mualliflari="Muallifov", sana=date(2025, 1, 1), betlar_soni=50,
            fayl=SimpleUploadedFile("eski_kitob.pdf", PDF_BAYT, content_type="application/pdf"),
            foreveryone=True,
        )
        self.assertFalse(eski_kitob.yuklab_olish)
        ochiq_kitob = oquvIshlari.objects.create(
            turi="Darslik", nomi="Ochiq kitob", muallif=self.muallif,
            ish_mualliflari="Muallifov", sana=date(2025, 1, 2), betlar_soni=60,
            fayl=SimpleUploadedFile("ochiq_kitob.pdf", PDF_BAYT, content_type="application/pdf"),
            foreveryone=True, yuklab_olish=True,
        )
        book_html = self.client.get(reverse("book")).content.decode("utf-8")
        self.assertNotIn(f'href="{eski_kitob.get_fayl_url}" download', book_html)
        self.assertIn(f'href="{ochiq_kitob.get_fayl_url}" download', book_html)

        # Kabinetdagi /ilmiy_ishlari/ va /oquv_ishlari/ sahifalarida data-yuklab va tugma yozuvi checkboxga bog'liq
        ilmiy_html = self.client.get(reverse("ilmiy_ishlari", kwargs={"user_id": self.muallif.id})).content.decode("utf-8")
        self.assertIn(f'href="{self.yopiq.get_fayl_url}"', ilmiy_html)
        self.assertIn('data-yuklab="0"', ilmiy_html)
        self.assertIn('data-yuklab="1"', ilmiy_html)
        self.assertIn("Ko'rish", ilmiy_html)
        self.assertIn("Yuklab olish", ilmiy_html)

        oquv_html = self.client.get(reverse("oquv_ishlari", kwargs={"user_id": self.muallif.id})).content.decode("utf-8")
        self.assertIn(f'href="{eski_kitob.get_fayl_url}"', oquv_html)
        self.assertIn('data-yuklab="0"', oquv_html)
        self.assertIn('data-yuklab="1"', oquv_html)
        self.assertIn("Ko'rish", oquv_html)
        self.assertIn("Yuklab olish", oquv_html)

        # Boshqa foydalanuvchiga ham yopiq ish yuklab olinmaydi
        self.client.logout()
        self._kirish(self.begona)
        resp_begona = self.client.get(self.yopiq.fayl.url, HTTP_SEC_FETCH_DEST="document")
        self.assertEqual(resp_begona["X-Yuklab-Ruxsat"], "0")
        self.assertNotIn(b"maxfiy-mazmun", self._bayt(resp_begona))

    def test_05_yopiq_ish_faylini_faqat_muallif_va_rahbariyat_koradi(self):
        yashirin = ilmiy_ishlari.objects.create(
            turi="Maqola", nomi="Shaxsiy ish", muallif=self.muallif, ish_mualliflari="Muallifov",
            sana=date(2026, 1, 1), kategoriya="Respublika",
            fayl=SimpleUploadedFile("shaxsiy.pdf", PDF_BAYT), foreveryone=False, yuklab_olish=True,
        )
        # Tizimga kirmagan va boshqa kafedra xodimi ko'ra olmaydi
        self.assertEqual(self.client.get(yashirin.fayl.url).status_code, 403)
        self._kirish(self.begona)
        self.assertEqual(self.client.get(yashirin.fayl.url).status_code, 403)
        # O'z kafedrasi mudiri ko'ra oladi
        self.client.logout()
        self._kirish(self.mudir)
        self.assertEqual(self.client.get(yashirin.fayl.url).status_code, 200)

    def test_06_pdf_bolmagan_fayl_ruxsatsiz_ochilmaydi(self):
        docx = oquvIshlari.objects.create(
            turi="Darslik", nomi="Word darslik", muallif=self.muallif, ish_mualliflari="Muallifov",
            sana=date(2026, 1, 1), betlar_soni=10, foreveryone=True, yuklab_olish=False,
            fayl=SimpleUploadedFile("darslik.docx", b"PK-maxfiy-docx"),
        )
        for dest in ("document", "object", "empty"):
            resp = self.client.get(docx.fayl.url, HTTP_SEC_FETCH_DEST=dest, HTTP_SEC_FETCH_SITE="same-origin")
            self.assertNotIn(b"maxfiy-docx", self._bayt(resp))

    def test_07_head_sorov_ruxsat_holatini_bildiradi(self):
        self.assertEqual(self.client.head(self.yopiq.fayl.url)["X-Yuklab-Ruxsat"], "0")
        self.assertEqual(self.client.head(self.ochiq.fayl.url)["X-Yuklab-Ruxsat"], "1")

    def test_08_zip_ga_faqat_ruxsat_berilgan_fayllar_qoshiladi(self):
        excel = base64.b64encode(b"excel").decode()
        resp = self.client.post(
            reverse("download_zip"),
            data={"excel": excel, "files": [self.yopiq.fayl.name, self.ochiq.fayl.name]},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        nomlar = zipfile.ZipFile(io.BytesIO(resp.content)).namelist()
        ochiq_nom = os.path.basename(self.ochiq.fayl.name)
        yopiq_nom = os.path.basename(self.yopiq.fayl.name)
        self.assertIn(ochiq_nom, " ".join(nomlar))
        self.assertNotIn(yopiq_nom, " ".join(nomlar))

    def test_09_yangi_ish_qoshilganda_chekbox_saqlanadi(self):
        self._kirish(self.muallif)
        resp = self.client.post(
            reverse("qoshish_oquv", kwargs={"user_id": self.muallif.id}),
            {
                "turi": "Darslik", "nomi": "Yangi uslubiy ish nomi", "sana": "01/02/2026",
                "betlar_soni": "20", "ish_mualliflari": "Muallifov", "yuklab_olish": "on",
                "fayl": SimpleUploadedFile("yangi.pdf", PDF_BAYT),
            },
        )
        self.assertEqual(resp.status_code, 302)
        ish = oquvIshlari.objects.get(nomi="Yangi uslubiy ish nomi")
        self.assertTrue(ish.yuklab_olish)
        self.assertFalse(ish.foreveryone)

        # Belgilanmasa — taqiqlangan holatda qoladi
        self.client.post(
            reverse("qoshish_oquv", kwargs={"user_id": self.muallif.id}),
            {
                "turi": "Darslik", "nomi": "Ikkinchi uslubiy ish nomi", "sana": "01/02/2026",
                "betlar_soni": "20", "ish_mualliflari": "Muallifov",
                "fayl": SimpleUploadedFile("ikkinchi.pdf", PDF_BAYT),
            },
        )
        self.assertFalse(oquvIshlari.objects.get(nomi="Ikkinchi uslubiy ish nomi").yuklab_olish)
