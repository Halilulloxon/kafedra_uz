# -*- coding: utf-8 -*-
"""
Kafedralar.uz — "Faol mualliflar" hisoblash va hammuallif/kirill-lotin moslashtirish testlari.
"""

from datetime import date

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from django.urls import reverse

from .models import (
    Dekanatlar,
    Foydalanuvchilar,
    Kafedralar,
    ilmiy_ishlari,
    oquvIshlari,
    video_darslar,
)


class FaolMualliflarTests(TestCase):
    def _user(self, ism, familiya, login, rol="oqituvchi"):
        return Foydalanuvchilar.objects.create(
            foydalanuvchi_rol=rol,
            kafedra=self.kafedra,
            fakulteti=self.fakultet,
            ism=ism,
            familiya=familiya,
            sharifi="Sharifovich",
            gmail=f"{login}@univ.edu.uz",
            tugulgan_sana=date(1988, 1, 1),
            login_f=login,
            parol=make_password("Parol123!"),
            accepted=True,
        )

    def setUp(self):
        self.fakultet = Dekanatlar.objects.create(nomi="Kompyuter injiniringi")
        self.kafedra = Kafedralar.objects.create(nomi="Dasturlash texnologiyalari", fakultet=self.fakultet)
        self.akmal = self._user("Akmal", "Aliqulov", "akmal_faol")
        self.samandar = self._user("Samandar", "Saidov", "samandar_faol")
        self.zarnigor = self._user("Zarnigor", "Raxmatova", "zarnigor_faol")
        self.ishsiz = self._user("Bekzod", "Xasanov", "bekzod_ishsiz")

    def test_01_article_faol_mualliflar_0_ishli_foydalanuvchini_korsatmaydi_va_hammualliflarni_sanaydi(self):
        # 1) Asosiy muallif Akmal, hammualliflar kirillcha va h/x varianti bilan
        ilmiy_ishlari.objects.create(
            turi="Maqola",
            nomi="Elektron hukumat va ta'lim tizimi integratsiyasi",
            muallif=self.akmal,
            ish_mualliflari="A. Aliqulov, С.М.Саидов, Z.A. Rahmatova",
            sana=date(2026, 2, 1),
            kategoriya="Respublika",
            foreveryone=True,
        )
        # 2) Xuddi shu nomdagi dublikat (Samandar ham yuklagan) — 2 marta sanalmasligi kerak
        ilmiy_ishlari.objects.create(
            turi="Maqola",
            nomi="Elektron hukumat va ta'lim tizimi integratsiyasi",
            muallif=self.samandar,
            ish_mualliflari="С.М.Саидов, A. Aliqulov",
            sana=date(2026, 2, 1),
            kategoriya="Respublika",
            foreveryone=True,
        )
        # 3) Faqat Akmalning o'ziniki
        ilmiy_ishlari.objects.create(
            turi="Tezis",
            nomi="Kredit tizimida ma'lumotlar bazasi",
            muallif=self.akmal,
            ish_mualliflari="A. Aliqulov",
            sana=date(2026, 3, 1),
            kategoriya="Respublika",
            foreveryone=True,
        )
        # 4) Yopiq (foreveryone=False) ish — sanalmasligi kerak
        ilmiy_ishlari.objects.create(
            turi="Maqola",
            nomi="Yopiq shaxsiy maqola",
            muallif=self.ishsiz,
            ish_mualliflari="B. Xasanov",
            sana=date(2026, 4, 1),
            kategoriya="Respublika",
            foreveryone=False,
        )

        resp = self.client.get(reverse("article"))
        self.assertEqual(resp.status_code, 200)
        top = resp.context["top_mualliflar"]
        sanoq = {u.id: u.maqola_soni for u in top}

        self.assertEqual(resp.context["faol_mualliflar_soni"], 3)
        self.assertContains(resp, "3 ta muallif")
        self.assertNotIn(self.ishsiz.id, sanoq)
        self.assertEqual(sanoq[self.akmal.id], 2)
        self.assertEqual(sanoq[self.samandar.id], 1)
        self.assertEqual(sanoq[self.zarnigor.id], 1)

        # /teacher1/<id>/ va /teachers/ dagi sanoq ham bir xil chiqishi kerak
        self.assertEqual(self.client.get(reverse("teacher1", kwargs={"id": self.samandar.id})).context["maqolalar_soni"], 1)
        self.assertEqual(self.client.get(reverse("teacher1", kwargs={"id": self.zarnigor.id})).context["maqolalar_soni"], 1)
        teachers_ctx = {t.id: t.maqolalar_soni for t in self.client.get(reverse("teachers")).context["teachers"]}
        self.assertEqual(teachers_ctx[self.akmal.id], 2)
        self.assertEqual(teachers_ctx[self.samandar.id], 1)
        self.assertEqual(teachers_ctx[self.zarnigor.id], 1)
        self.assertEqual(teachers_ctx[self.ishsiz.id], 0)

    def test_02_book_video_va_index_0_ishli_foydalanuvchini_korsatmaydi(self):
        oquvIshlari.objects.create(
            turi="Darslik",
            nomi="Python darsligi hammualliflikda",
            muallif=self.akmal,
            ish_mualliflari="A. Aliqulov, С.М.Саидов",
            sana=date(2026, 2, 10),
            betlar_soni=120,
            foreveryone=True,
        )
        video_darslar.objects.create(
            nomi="Django asoslari",
            muallif=self.akmal,
            video_link="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            sana=date(2026, 2, 12),
            foreveryone=True,
        )
        ilmiy_ishlari.objects.create(
            turi="Scopus",
            nomi="AI tizimlarida optimallashtirish",
            muallif=self.samandar,
            ish_mualliflari="С.М.Саидов",
            sana=date(2026, 2, 15),
            kategoriya="Xalqaro",
            foreveryone=True,
        )

        # /book/
        book_resp = self.client.get(reverse("book"))
        book_sanoq = {u.id: u.kitob_soni for u in book_resp.context["top_mualliflar"]}
        self.assertEqual(book_resp.context["faol_mualliflar_soni"], 2)
        self.assertEqual(book_sanoq, {self.akmal.id: 1, self.samandar.id: 1})
        self.assertNotIn(self.ishsiz.id, book_sanoq)

        # /video/
        vid_resp = self.client.get(reverse("video"))
        vid_ids = [u.id for u in vid_resp.context["top_mualliflar"]]
        self.assertEqual(vid_ids, [self.akmal.id])

        # / (index)
        idx_resp = self.client.get(reverse("index"))
        idx_ids = [u.id for u in idx_resp.context["faol_oqituvchilar"]]
        self.assertEqual(idx_ids, [self.samandar.id])

    def test_03_bosh_sahifada_faol_mualliflar_bor_va_profillarda_yoq(self):
        import re
        import time

        ilmiy_ishlari.objects.create(
            turi="Maqola",
            nomi="Bosh sahifa faol mualliflar maqolasi",
            muallif=self.akmal,
            ish_mualliflari="A. Aliqulov, С.М.Саидов, Z.A. Rahmatova",
            sana=date(2026, 2, 1),
            kategoriya="Respublika",
            foreveryone=True,
        )
        mudir = self._user("Odil", "Karimov", "mudir_faol", rol="kafedra mudiri")
        dekan = self._user("Salim", "Tursunov", "dekan_faol", rol="dekan")
        prorektor = self._user("Anvar", "Normatov", "prorektor_faol", rol="prorektor")

        inline_re = re.compile(r'\bon(?:click|change|submit|keyup|keydown|input|load|error)\s*=', re.IGNORECASE)

        # 1. Bosh sahifa (/ va /home/)
        for path in ("/", "/home/"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, path)
            html = resp.content.decode("utf-8")
            self.assertIn("Faol mualliflar", html, path)
            sanoq = {u.id: u.ishlar_soni for u in resp.context["faol_oqituvchilar"]}
            self.assertEqual(sanoq, {self.akmal.id: 1, self.samandar.id: 1, self.zarnigor.id: 1}, path)
            self.assertEqual(resp.context["faol_mualliflar_soni"], 3, path)
            self.assertNotIn(self.ishsiz.id, sanoq, path)
            self.assertNotIn("Bekzod Xasanov", html, path)

            csp = resp.headers.get("Content-Security-Policy", "")
            self.assertIn("'nonce-", csp, path)
            self.assertIsNone(inline_re.search(html), f"Inline handler qolgan: {path}")

        # 2. Shaxsiy profillar/dashboardlarda Faol mualliflar bo'lmasligi kerak
        for user, url_name in (
            (self.akmal, "home1"),
            (mudir, "home2"),
            (dekan, "home3"),
            (prorektor, "home4"),
        ):
            s = self.client.session
            s["user_id"] = user.id
            s["username"] = user.login_f
            s["last_activity"] = time.time()
            s.save()

            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200, url_name)
            html = resp.content.decode("utf-8")
            self.assertNotIn("Faol mualliflar", html, url_name)
            self.assertNotIn("faol_mualliflar", resp.context, url_name)

            # A+ CSP tekshiruvi: nonce bor, inline handler yo'q
            csp = resp.headers.get("Content-Security-Policy", "")
            self.assertIn("'nonce-", csp, url_name)
            self.assertIsNone(inline_re.search(html), f"Inline handler qolgan: {url_name}")
