# -*- coding: utf-8 -*-
"""
Kafedralar.uz — MDN HTTP Observatory A+ xavfsizlik sarlavhalari va tezlik testlari.
"""

import re
from datetime import date

from django.contrib.auth.hashers import make_password
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from .models import Dekanatlar, Foydalanuvchilar, Kafedralar, ilmiy_ishlari, oquvIshlari

SCRIPT_OPEN_RE = re.compile(r'<script\b([^>]*)>', re.IGNORECASE)
INLINE_HANDLER_RE = re.compile(r'\bon(?:click|change|submit|keyup|keydown|input|load|error)\s*=', re.IGNORECASE)


class XavfsizlikAPlusTests(TestCase):
    def setUp(self):
        self.fakultet = Dekanatlar.objects.create(nomi="Kompyuter injiniringi")
        self.kafedra = Kafedralar.objects.create(nomi="Dasturlash texnologiyalari", fakultet=self.fakultet)
        self.t1 = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi", kafedra=self.kafedra, fakulteti=self.fakultet,
            ism="Akmal", familiya="Aliqulov", sharifi="Xushmuratovich",
            gmail="akmal@univ.edu.uz", tugulgan_sana=date(1985, 1, 1),
            login_f="akmal_sec", parol=make_password("Parol123!"), accepted=True,
        )
        self.t2 = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi", kafedra=self.kafedra, fakulteti=self.fakultet,
            ism="Samandar", familiya="Saidov", sharifi="Muzaffarovich",
            gmail="samandar@univ.edu.uz", tugulgan_sana=date(1990, 2, 2),
            login_f="samandar_sec", parol=make_password("Parol123!"), accepted=True,
        )
        self.t3 = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi", kafedra=self.kafedra, fakulteti=self.fakultet,
            ism="Zarnigor", familiya="Raxmatova", sharifi="Alisherovna",
            gmail="zarnigor@univ.edu.uz", tugulgan_sana=date(1992, 3, 3),
            login_f="zarnigor_sec", parol=make_password("Parol123!"), accepted=True,
        )
        ilmiy_ishlari.objects.create(
            turi="Maqola", nomi="Test ilmiy maqola", muallif=self.t1,
            ish_mualliflari="A. Aliqulov, С.М.Саидов", sana=date(2026, 2, 1),
            kategoriya="Respublika", foreveryone=True,
        )
        oquvIshlari.objects.create(
            turi="Darslik", nomi="Test darslik", muallif=self.t2,
            ish_mualliflari="S. Saidov", sana=date(2026, 2, 2),
            betlar_soni=100, foreveryone=True,
        )

    def test_01_barcha_ommaviy_sahifalarda_qat_iy_csp_nonce_va_inline_handlersiz(self):
        for url in ('/', '/article/', '/book/', '/video/', '/teachers/', '/login/', '/parolni-tiklash/', '/registratsiya/'):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, url)
            csp = resp.headers.get('Content-Security-Policy', '')
            self.assertIn("object-src 'none'", csp, url)
            self.assertIn("frame-ancestors 'self'", csp, url)
            self.assertIn("base-uri 'self'", csp, url)

            m = re.search(r"script-src\s+([^;]+)", csp)
            self.assertIsNotNone(m, url)
            script_src = m.group(1)
            self.assertNotIn("'unsafe-inline'", script_src, url)
            self.assertNotIn("'unsafe-eval'", script_src, url)

            nm = re.search(r"'nonce-([^']+)'", script_src)
            self.assertIsNotNone(nm, url)
            nonce = nm.group(1)

            html = resp.content.decode('utf-8')
            for sm in SCRIPT_OPEN_RE.finditer(html):
                self.assertIn(f'nonce="{nonce}"', sm.group(1), f"nonce yetishmayapti: {url} {sm.group(0)}")
            self.assertIsNone(INLINE_HANDLER_RE.search(html), f"inline handler qolgan: {url}")

            self.assertEqual(resp.headers.get('X-Content-Type-Options'), 'nosniff')
            self.assertEqual(resp.headers.get('X-Frame-Options'), 'SAMEORIGIN')
            self.assertEqual(resp.headers.get('Referrer-Policy'), 'strict-origin-when-cross-origin')
            self.assertEqual(resp.headers.get('Cross-Origin-Opener-Policy'), 'same-origin')
            self.assertIn('camera=()', resp.headers.get('Permissions-Policy', ''))

    @override_settings(DEBUG=False)
    def test_02_hsts_faqat_https_productionda_qoshiladi(self):
        https_resp = self.client.get('/', HTTP_X_FORWARDED_PROTO='https')
        hsts = https_resp.headers.get('Strict-Transport-Security', '')
        self.assertIn('max-age=31536000', hsts)
        self.assertIn('includeSubDomains', hsts)
        self.assertIn('upgrade-insecure-requests', https_resp.headers.get('Content-Security-Policy', ''))

    @override_settings(DEBUG=True)
    def test_03_debug_http_da_hsts_yuborilmaydi(self):
        resp = self.client.get('/')
        self.assertNotIn('Strict-Transport-Security', resp.headers)

    def test_04_gzip_siqish_va_teachers_n_plus_1_yoq(self):
        gz_resp = self.client.get('/', HTTP_ACCEPT_ENCODING='gzip')
        self.assertEqual(gz_resp.status_code, 200)
        self.assertEqual(gz_resp.headers.get('Content-Encoding'), 'gzip')

        with CaptureQueriesContext(connection) as ctx:
            t_resp = self.client.get('/teachers/')
        self.assertEqual(t_resp.status_code, 200)
        self.assertLessEqual(len(ctx), 10, f"Juda ko'p SQL so'rov: {len(ctx)}")
