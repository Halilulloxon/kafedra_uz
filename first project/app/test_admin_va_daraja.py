# -*- coding: utf-8 -*-
"""
Kafedralar.uz — Ilmiy daraja tanlov ro'yxati, admin parol boshqaruvi
va admin chiqish / oddiy profil kirish sessiyasi testlari.
"""

import html
import time
from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.test import TestCase
from django.urls import reverse

from .admin import FoydalanuvchilarAdmin, FoydalanuvchilarAdminForm
from .models import Dekanatlar, Foydalanuvchilar, Kafedralar


class AdminVaIlmiyDarajaTests(TestCase):
    def setUp(self):
        self.fakultet = Dekanatlar.objects.create(nomi="Dasturiy injiniring")
        self.kafedra = Kafedralar.objects.create(nomi="Dasturlash texnologiyalari", fakultet=self.fakultet)
        self.eski_parol = "EskiParol123!"
        self.user = Foydalanuvchilar.objects.create(
            foydalanuvchi_rol="oqituvchi",
            kafedra=self.kafedra,
            fakulteti=self.fakultet,
            ism="Akmal",
            familiya="Aliqulov",
            sharifi="Rustamovich",
            ilmiy_daraja="PhD",  # Eski qiymat saqlanib qolishini tekshiramiz
            gmail="akmal@univ.edu.uz",
            tugulgan_sana=date(1992, 5, 10),
            login_f="akmal_test",
            parol=make_password(self.eski_parol),
            accepted=True,
        )
        User = get_user_model()
        self.admin_user = User.objects.create_superuser(
            username="superadmin_test",
            email="admin@univ.edu.uz",
            password="AdminParol123!",
        )

    def test_01_ilmiy_daraja_tanlov_royxati_barcha_sahifalarda_chiqadi(self):
        kutilgan = [
            "Stajyor o'qituvchi",
            "Assistent",
            "Katta o'qituvchi",
            "Dotsent",
            "Professor",
        ]
        self.assertEqual([k for k, _ in Foydalanuvchilar.ILMIY_DARAJALAR], kutilgan)

        # Ro'yxatdan o'tish sahifasida select va barcha 5 ta variant bor
        reg_resp = self.client.get(reverse("registratsiya"))
        self.assertEqual(reg_resp.status_code, 200)
        self.assertContains(reg_resp, '<select id="ilmiy_daraja" name="ilmiy_daraja">')
        for qiymat in kutilgan:
            self.assertContains(reg_resp, html.escape(qiymat))

        # Profil tahrirlash sahifasida select, 5 ta variant va eski 'PhD' qiymat saqlanadi
        s = self.client.session
        s["user_id"] = self.user.id
        s["username"] = self.user.login_f
        s["last_activity"] = time.time()
        s.save()

        prof_resp = self.client.get(reverse("profil_tahrirlash", kwargs={"user_id": self.user.id}))
        self.assertEqual(prof_resp.status_code, 200)
        self.assertContains(prof_resp, '<select id="ilmiy_daraja" name="ilmiy_daraja"')
        for qiymat in kutilgan:
            self.assertContains(prof_resp, html.escape(qiymat))
        self.assertContains(prof_resp, '<option value="PhD" selected>PhD</option>')

    def test_02_admin_forma_xesh_parolni_korsatmaydi_va_yangi_parolni_xeshlaydi(self):
        eski_xesh = self.user.parol
        form = FoydalanuvchilarAdminForm(instance=self.user)
        self.assertNotIn("parol", form.fields)
        self.assertIn("yangi_parol", form.fields)

        # Bo'sh yangi_parol bilan saqlanganda eski xesh o'zgarmasligi kerak
        # va eski 'PhD' ilmiy darajasi validatsiyadan o'tishi kerak
        data = {
            "foydalanuvchi_rol": self.user.foydalanuvchi_rol,
            "kafedra": str(self.kafedra.id),
            "fakulteti": str(self.fakultet.id),
            "ism": self.user.ism,
            "familiya": self.user.familiya,
            "sharifi": self.user.sharifi,
            "ilmiy_daraja": "PhD",
            "gmail": self.user.gmail,
            "haqida": "",
            "tugulgan_sana": "10/05/1992",
            "login_f": self.user.login_f,
            "accepted": "on",
            "yangi_parol": "",
        }
        edit_form = FoydalanuvchilarAdminForm(data, instance=self.user)
        self.assertTrue(edit_form.is_valid(), edit_form.errors)

        from django.contrib.admin.sites import AdminSite
        ma = FoydalanuvchilarAdmin(Foydalanuvchilar, AdminSite())
        obj = edit_form.save(commit=False)
        ma.save_model(None, obj, edit_form, change=True)
        self.user.refresh_from_db()
        self.assertEqual(self.user.parol, eski_xesh)

        # Admin yangi parol o'rnatsa — u avtomatik xeshlanib + shifrlanib saqlanadi
        data["ilmiy_daraja"] = "Dotsent"
        data["yangi_parol"] = "Yangi<Parol>&2026"
        edit_form2 = FoydalanuvchilarAdminForm(data, instance=self.user)
        self.assertTrue(edit_form2.is_valid(), edit_form2.errors)
        obj2 = edit_form2.save(commit=False)
        ma.save_model(None, obj2, edit_form2, change=True)
        self.user.refresh_from_db()
        self.assertEqual(self.user.ilmiy_daraja, "Dotsent")
        self.assertTrue(check_password("Yangi<Parol>&2026", self.user.parol))
        self.assertNotEqual(self.user.parol, "Yangi<Parol>&2026")
        self.assertTrue(bool(self.user.parol_shifrlangan))
        self.assertNotIn("Yangi<Parol>&2026", self.user.parol_shifrlangan)
        self.assertEqual(self.user.admin_parol_ol(), "Yangi<Parol>&2026")

        # Parol holati xavfsiz xeshlangan deb ko'rsatilishi va parol_korinishi escaped ko'rinishi kerak
        self.assertIn("Xavfsiz xeshlangan", str(ma.parol_holati(self.user)))
        self.assertIn(html.escape("Yangi<Parol>&2026"), str(ma.parol_korinishi(self.user)))

        # Admin ro'yxati va tahrirlash sahifasida ham parol ko'rinadi, pbkdf2_sha256$ chiqmaydi
        self.client.force_login(self.admin_user)
        changelist = self.client.get(reverse("admin:app_foydalanuvchilar_changelist"))
        self.assertEqual(changelist.status_code, 200)
        self.assertContains(changelist, html.escape("Yangi<Parol>&2026"))
        self.assertNotContains(changelist, "pbkdf2_sha256$")

        change_page = self.client.get(reverse("admin:app_foydalanuvchilar_change", args=[self.user.id]))
        self.assertEqual(change_page.status_code, 200)
        self.assertContains(change_page, html.escape("Yangi<Parol>&2026"))
        self.assertNotContains(change_page, "pbkdf2_sha256$")

    def test_03_admin_logout_va_oddiy_profilga_kirish_muammosiz_ishlaydi(self):
        # 1) /admin/login/ sahifasida oddiy foydalanuvchilar uchun havola bor
        admin_login_page = self.client.get("/admin/login/")
        self.assertEqual(admin_login_page.status_code, 200)
        self.assertContains(admin_login_page, "O'qituvchi / Mudir / Dekan sifatida kirish")
        self.assertContains(admin_login_page, reverse("login"))

        # 2) Admin sifatida kirish
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

        # 3) Admin'dan chiqish -> /login/ ga yo'naltiriladi va admin sessiyasi tozalanadi
        logout_resp = self.client.post("/admin/logout/")
        self.assertRedirects(logout_resp, reverse("login"))
        self.assertFalse(self.client.session.get("_auth_user_id"))

        # 4) Darhol oddiy o'qituvchi profili bilan /login/ orqali kirish
        login_resp = self.client.post(
            reverse("login"),
            {"login_f": "akmal_test", "password": self.eski_parol},
        )
        self.assertRedirects(login_resp, reverse("home1"))
        self.assertEqual(self.client.session.get("user_id"), self.user.id)
        self.assertIsNone(self.client.session.get("_auth_user_id"))

        # 5) Eski faqat xeshlangan foydalanuvchi tizimga kirishi bilanoq admin uchun shifrlangan nusxa saqlanadi
        self.user.refresh_from_db()
        self.assertEqual(self.user.admin_parol_ol(), self.eski_parol)
        self.assertNotEqual(self.user.parol_shifrlangan, self.eski_parol)

    def test_04_royxatdan_otish_tiklash_va_profil_paroli_admin_uchun_saqlanadi(self):
        from .password_reset import yaratish_tiklash_token

        # 1) Ro'yxatdan o'tish
        reg_resp = self.client.post(
            reverse("registratsiya"),
            {
                "ism": "Dilshod",
                "familiya": "Karimov",
                "otasining_ismi": "Azizovich",
                "tugulgan_sana": "01/02/1995",
                "ilmiy_daraja": "Assistent",
                "foydalanuvchi_rol": "oqituvchi",
                "fakulteti": str(self.fakultet.id),
                "kafedra": str(self.kafedra.id),
                "gmail": "dilshod@univ.edu.uz",
                "login_f": "dilshod_reg",
                "parol": "RegParol!2026",
                "parolni_tasdiqlang": "RegParol!2026",
            },
        )
        self.assertEqual(reg_resp.status_code, 302)
        dilshod = Foydalanuvchilar.objects.get(login_f="dilshod_reg")
        self.assertEqual(dilshod.admin_parol_ol(), "RegParol!2026")
        self.assertNotEqual(dilshod.parol_shifrlangan, "RegParol!2026")

        # 2) Parolni tiklash
        token = yaratish_tiklash_token(dilshod)
        reset_resp = self.client.post(
            reverse("parol_tiklash_tasdiq", kwargs={"token": token}),
            {"parol": "ResetParol#99", "parolni_tasdiqlang": "ResetParol#99"},
        )
        self.assertEqual(reset_resp.status_code, 302)
        dilshod.refresh_from_db()
        self.assertEqual(dilshod.admin_parol_ol(), "ResetParol#99")

        # 3) Profil tahrirlash orqali parol almashtirish
        dilshod.accepted = True
        dilshod.save(update_fields=["accepted"])
        s = self.client.session
        s["user_id"] = dilshod.id
        s["username"] = dilshod.login_f
        s["last_activity"] = time.time()
        s.save()
        edit_resp = self.client.post(
            reverse("profillarni_tahrirlash", kwargs={"user_id": dilshod.id}),
            {
                "ism": dilshod.ism,
                "familiya": dilshod.familiya,
                "otasining_ismi": dilshod.sharifi,
                "ilmiy_daraja": dilshod.ilmiy_daraja,
                "gmail": dilshod.gmail,
                "haqida": "",
                "tugulgan_sana": "01/02/1995",
                "fakulteti": str(self.fakultet.id),
                "kafedra": str(self.kafedra.id),
                "login_f": dilshod.login_f,
                "parol": "ProfParol$77",
                "parolni_tasdiqlang": "ProfParol$77",
            },
        )
        self.assertEqual(edit_resp.status_code, 302)
        dilshod.refresh_from_db()
        self.assertEqual(dilshod.admin_parol_ol(), "ProfParol$77")
