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

        # Admin yangi parol o'rnatsa — u avtomatik xeshlanib saqlanadi
        data["ilmiy_daraja"] = "Dotsent"
        data["yangi_parol"] = "YangiAdminParol77!"
        edit_form2 = FoydalanuvchilarAdminForm(data, instance=self.user)
        self.assertTrue(edit_form2.is_valid(), edit_form2.errors)
        obj2 = edit_form2.save(commit=False)
        ma.save_model(None, obj2, edit_form2, change=True)
        self.user.refresh_from_db()
        self.assertEqual(self.user.ilmiy_daraja, "Dotsent")
        self.assertTrue(check_password("YangiAdminParol77!", self.user.parol))
        self.assertNotEqual(self.user.parol, "YangiAdminParol77!")

        # Parol holati xavfsiz xeshlangan deb ko'rsatilishi kerak
        self.assertIn("Xavfsiz xeshlangan", str(ma.parol_holati(self.user)))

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
