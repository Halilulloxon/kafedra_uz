from django import forms
from django.contrib import admin
from django.contrib.auth.hashers import make_password
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.urls import reverse
from .models import Foydalanuvchilar, Kafedralar, oquvIshlari, ilmiy_ishlari, Dekanatlar, video_darslar, KafedraTalablari

# --- Site Header & Title Configuration ---
admin.site.site_header = "Kafedralar.uz — Boshqaruv Markazi"
admin.site.site_title = "Kafedralar.uz Admin"
admin.site.index_title = "Tizim ma'lumotlarini boshqarish paneli"


def make_edit_button(obj):
    url = reverse(f'admin:{obj._meta.app_label}_{obj._meta.model_name}_change', args=[obj.pk])
    return format_html(
        '<a href="{}" class="admin-edit-btn">'
        '<i class="fas fa-edit"></i> Tahrirlash'
        '</a>',
        url
    )


class FoydalanuvchilarAdminForm(forms.ModelForm):
    yangi_parol = forms.CharField(
        label="Yangi parol o'rnatish",
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': "O'zgartirmaslik uchun bo'sh qoldiring...",
            'autocomplete': 'new-password',
        }),
        help_text="Foydalanuvchi parolini yangilash uchun shu yerga yangi parol kiriting — tizim uni avtomatik xavfsiz xeshlab saqlaydi.",
    )

    class Meta:
        model = Foydalanuvchilar
        exclude = ('parol', 'parol_shifrlangan')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._legacy_ilmiy_daraja = None
        if 'image' in self.fields:
            self.fields['image'].max_length = None
        if not (self.instance and self.instance.pk):
            self.fields['yangi_parol'].required = True
            self.fields['yangi_parol'].widget.attrs['placeholder'] = "Yangi foydalanuvchi uchun parol kiriting"
        if self.instance and self.instance.pk and self.instance.ilmiy_daraja:
            choices = list(self.fields['ilmiy_daraja'].choices)
            if self.instance.ilmiy_daraja not in [c[0] for c in choices]:
                self._legacy_ilmiy_daraja = self.instance.ilmiy_daraja
                self.fields['ilmiy_daraja'].choices = choices + [
                    (self.instance.ilmiy_daraja, f"{self.instance.ilmiy_daraja} (eski qiymat)")
                ]

    def _get_validation_exclusions(self):
        exclude = super()._get_validation_exclusions()
        if self._legacy_ilmiy_daraja and self.cleaned_data.get('ilmiy_daraja') == self._legacy_ilmiy_daraja:
            exclude.add('ilmiy_daraja')
        return exclude


class FoydalanuvchilarAdmin(admin.ModelAdmin):
    form = FoydalanuvchilarAdminForm
    readonly_fields = ('parol_korinishi', 'parol_holati',)
    # Ustunlar ro'yxatga sig'ishi uchun email ism ostida, kafedra bilan
    # fakultet esa bitta ustunda ko'rsatiladi.
    list_display = ('id', 'full_name_display', 'login_f', 'parol_korinishi', 'role_badge', 'joylashuv', 'accepted_status', 'tahrirlash_tugmasi')
    list_display_links = ('id', 'full_name_display')
    search_fields = ('ism', 'familiya', 'sharifi', 'login_f', 'gmail')
    list_filter = ('foydalanuvchi_rol', 'accepted', 'kafedra', 'fakulteti')
    list_per_page = 25
    actions = ['tasdiqlash', 'bekor_qilish']

    @admin.display(description="Parol")
    def parol_korinishi(self, obj):
        ochiq = obj.admin_parol_ol() if obj and obj.pk else ''
        if ochiq:
            return format_html(
                '<code style="background:#f1f5f9; color:#0f172a; padding:3px 8px; border-radius:6px; font-weight:700; font-size:13px;">{}</code>',
                ochiq,
            )
        return mark_safe(
            '<span style="color:#64748b; font-size:12px;">'
            "Hali saqlanmagan (foydalanuvchi kirganda yoki yangi parol o'rnatilganda ko'rinadi)"
            '</span>'
        )

    @admin.display(description="Parol holati")
    def parol_holati(self, obj):
        if not obj or not obj.pk or not obj.parol:
            return mark_safe('<span style="color:#64748b;">Belgilanmagan</span>')
        if obj.parol.startswith(('pbkdf2_', 'argon2', 'scrypt', 'bcrypt')):
            return mark_safe(
                '<span style="color:#15803d; font-weight:600;">'
                '🔒 Xavfsiz xeshlangan (PBKDF2 — qaytarib bo\'lmaydi)'
                '</span>'
            )
        return mark_safe('<span style="color:#b45309; font-weight:600;">⚠️ Hali xeshlanmagan</span>')

    def save_model(self, request, obj, form, change):
        yangi_parol = (form.cleaned_data.get('yangi_parol') or '').strip()
        if yangi_parol:
            obj.parol_ornat(yangi_parol)
        super().save_model(request, obj, form, change)

    @admin.display(description="Amallar")
    def tahrirlash_tugmasi(self, obj):
        return make_edit_button(obj)

    @admin.display(description="Kafedra / Fakultet")
    def joylashuv(self, obj):
        return format_html(
            '<div style="line-height:1.45;">{}<br><span style="color:#94a3b8; font-size:11.5px;">{}</span></div>',
            obj.kafedra or "Kafedra yo'q",
            obj.fakulteti or "Fakultet yo'q",
        )

    @admin.display(description="F.I.SH", ordering='familiya')
    def full_name_display(self, obj):
        return format_html(
            '<div style="line-height:1.45;"><span style="font-weight:600;">{}</span>'
            '<br><span style="color:#94a3b8; font-size:11.5px;">{}</span></div>',
            f"{obj.familiya} {obj.ism} {obj.sharifi or ''}".strip(),
            obj.gmail or "email yo'q",
        )

    @admin.display(description="Rol")
    def role_badge(self, obj):
        colors = {
            'oqituvchi': ('#dbeafe', '#1d4ed8'),
            'kafedra mudiri': ('#fef3c7', '#b45309'),
            'dekan': ('#f3e8ff', '#7e22ce'),
            'prorektor': ('#fee2e2', '#b91c1c'),
        }
        bg, fg = colors.get(obj.foydalanuvchi_rol, ('#f1f5f9', '#475569'))
        label = obj.get_foydalanuvchi_rol_display() if hasattr(obj, 'get_foydalanuvchi_rol_display') else (obj.foydalanuvchi_rol or "Belgilanmagan")
        return format_html(
            '<span style="background:{}; color:{}; padding:3px 10px; border-radius:12px; font-weight:600; font-size:11.5px; white-space:nowrap; display:inline-block;">{}</span>',
            bg, fg, label
        )

    @admin.display(description="Status")
    def accepted_status(self, obj):
        if obj.accepted:
            return mark_safe('<span style="color:#16a34a; font-weight:700; white-space:nowrap;"><i class="fas fa-check-circle"></i> Tasdiqlangan</span>')
        return mark_safe('<span style="color:#dc2626; font-weight:700; white-space:nowrap;"><i class="fas fa-clock"></i> Kutilmoqda</span>')

    @admin.action(description="Tanlangan foydalanuvchilarni tasdiqlash")
    def tasdiqlash(self, request, queryset):
        queryset.update(accepted=True)
        self.message_user(request, f"{queryset.count()} ta foydalanuvchi tasdiqlandi.")

    @admin.action(description="Tanlangan foydalanuvchilarni tasdiqdan chiqarish")
    def bekor_qilish(self, request, queryset):
        queryset.update(accepted=False)
        self.message_user(request, f"{queryset.count()} ta foydalanuvchi tasdig'i bekor qilindi.")


class _UzunFaylAdminMixin:
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if isinstance(formfield, forms.FileField):
            formfield.max_length = None
        return formfield


class oquvIshlariAdmin(_UzunFaylAdminMixin, admin.ModelAdmin):
    # Ish turi va betlar soni nom ostida ko'rsatiladi — shunda jadval
    # ekranga sig'adi (ikkalasi ham o'ng tomondagi filtrda bor).
    list_display = ('id', 'nomi_display', 'muallif', 'sana', 'file_preview', 'public_badge', 'tahrirlash_tugmasi')
    list_display_links = ('id', 'nomi_display')
    search_fields = ('nomi', 'haqida', 'muallif__ism', 'muallif__familiya')
    list_filter = ('turi', 'sana', 'foreveryone', 'yuklab_olish')
    date_hierarchy = 'sana'
    list_per_page = 25

    @admin.display(description="Amallar")
    def tahrirlash_tugmasi(self, obj):
        return make_edit_button(obj)

    @admin.display(description="Ish nomi", ordering='nomi')
    def nomi_display(self, obj):
        qismlar = [obj.turi or "Turi ko'rsatilmagan"]
        if obj.betlar_soni:
            qismlar.append("%s bet" % obj.betlar_soni)
        return format_html(
            '<div style="line-height:1.45;"><span style="font-weight:600;">{}</span>'
            '<br><span style="color:#94a3b8; font-size:11.5px;">{}</span></div>',
            obj.nomi, " · ".join(qismlar),
        )

    @admin.display(description="Fayl")
    def file_preview(self, obj):
        if obj.fayl:
            return format_html('<a href="{}" target="_blank" style="color:#2563eb; font-weight:600;"><i class="fas fa-file-pdf"></i> Ochish</a>', obj.get_fayl_url)
        return mark_safe('<span style="color:#94a3b8;">Fayl yo\'q</span>')

    @admin.display(description="Ommaviylik")
    def public_badge(self, obj):
        if obj.foreveryone:
            return mark_safe('<span style="background:#dcfce7; color:#15803d; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Ommaviy</span>')
        return mark_safe('<span style="background:#f1f5f9; color:#64748b; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Shaxsiy</span>')


class ilmiy_ishlariAdmin(_UzunFaylAdminMixin, admin.ModelAdmin):
    # Ish turi va kategoriya nom ostida — jadval ekranga sig'ishi uchun.
    list_display = ('id', 'nomi_display', 'muallif', 'sana', 'file_preview', 'public_badge', 'tahrirlash_tugmasi')
    list_display_links = ('id', 'nomi_display')
    search_fields = ('nomi', 'haqida', 'muallif__ism', 'muallif__familiya', 'dgu_raqami', 'maqola_link')
    list_filter = ('turi', 'kategoriya', 'sana', 'foreveryone', 'yuklab_olish')
    date_hierarchy = 'sana'
    list_per_page = 25

    @admin.display(description="Amallar")
    def tahrirlash_tugmasi(self, obj):
        return make_edit_button(obj)

    @admin.display(description="Ish nomi", ordering='nomi')
    def nomi_display(self, obj):
        qismlar = [q for q in (obj.turi, obj.kategoriya) if q]
        if obj.dgu_raqami:
            qismlar.append(f"📌 {obj.dgu_raqami}")
        return format_html(
            '<div style="line-height:1.45;"><span style="font-weight:600;">{}</span>'
            '<br><span style="color:#94a3b8; font-size:11.5px;">{}</span></div>',
            obj.nomi, " · ".join(qismlar) or "Turi ko'rsatilmagan",
        )

    @admin.display(description="Fayl / Link")
    def file_preview(self, obj):
        links = []
        if obj.fayl:
            links.append(format_html('<a href="{}" target="_blank" style="color:#2563eb; font-weight:600;"><i class="fas fa-file-alt"></i> Fayl</a>', obj.get_fayl_url))
        if obj.maqola_link:
            links.append(format_html('<a href="{}" target="_blank" style="color:#059669; font-weight:600; margin-left:6px;"><i class="fas fa-external-link-alt"></i> Havola</a>', obj.maqola_link))
        if links:
            return mark_safe(" ".join(links))
        return mark_safe('<span style="color:#94a3b8;">Yo\'q</span>')

    @admin.display(description="Ommaviylik")
    def public_badge(self, obj):
        if obj.foreveryone:
            return mark_safe('<span style="background:#dcfce7; color:#15803d; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Ommaviy</span>')
        return mark_safe('<span style="background:#f1f5f9; color:#64748b; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Shaxsiy</span>')


class video_darslarAdmin(_UzunFaylAdminMixin, admin.ModelAdmin):
    list_display = ('id', 'nomi', 'muallif', 'sana', 'video_preview', 'public_badge', 'tahrirlash_tugmasi')
    search_fields = ('nomi', 'haqida', 'muallif__ism', 'muallif__familiya', 'video_link')
    list_filter = ('sana', 'foreveryone')
    date_hierarchy = 'sana'
    list_per_page = 25

    @admin.display(description="Amallar")
    def tahrirlash_tugmasi(self, obj):
        return make_edit_button(obj)

    @admin.display(description="Video / Link")
    def video_preview(self, obj):
        links = []
        if obj.video:
            links.append(format_html('<a href="{}" target="_blank" style="color:#2563eb; font-weight:600;"><i class="fas fa-play-circle"></i> Fayl</a>', obj.get_video_url))
        if obj.video_link:
            if obj.is_youtube:
                links.append(format_html('<a href="{}" target="_blank" style="color:#e11d48; font-weight:600; margin-left:6px;"><i class="fab fa-youtube"></i> YouTube</a>', obj.video_link))
            else:
                links.append(format_html('<a href="{}" target="_blank" style="color:#059669; font-weight:600; margin-left:6px;"><i class="fas fa-external-link-alt"></i> Havola</a>', obj.video_link))
        if links:
            return mark_safe(" ".join(links))
        return mark_safe('<span style="color:#94a3b8;">Yo\'q</span>')

    @admin.display(description="Ommaviylik")
    def public_badge(self, obj):
        if obj.foreveryone:
            return mark_safe('<span style="background:#dcfce7; color:#15803d; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Ommaviy</span>')
        return mark_safe('<span style="background:#f1f5f9; color:#64748b; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Shaxsiy</span>')


class KafedraTalablariAdmin(admin.ModelAdmin):
    list_display = ('id', 'sarlavha', 'kafedra', 'mudir', 'ish_turi', 'talab_miqdori', 'muddati', 'status_badge', 'tahrirlash_tugmasi')
    search_fields = ('sarlavha', 'kafedra__nomi', 'mudir__ism', 'mudir__familiya')
    list_filter = ('ish_turi', 'faol', 'kafedra')
    date_hierarchy = 'muddati'
    list_per_page = 25

    @admin.display(description="Amallar")
    def tahrirlash_tugmasi(self, obj):
        return make_edit_button(obj)

    @admin.display(description="Faollik")
    def status_badge(self, obj):
        if obj.faol:
            return mark_safe('<span style="background:#dcfce7; color:#15803d; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Faol</span>')
        return mark_safe('<span style="background:#fee2e2; color:#b91c1c; padding:3px 10px; border-radius:10px; font-size:11px; font-weight:600; white-space:nowrap; display:inline-block;">Nofaol</span>')


class KafedralarAdmin(admin.ModelAdmin):
    list_display = ('id', 'nomi', 'mudir', 'fakultet', 'tahrirlash_tugmasi')
    search_fields = ('nomi', 'mudir__ism', 'mudir__familiya', 'fakultet__nomi')
    list_filter = ('fakultet',)
    list_per_page = 25

    @admin.display(description="Amallar")
    def tahrirlash_tugmasi(self, obj):
        return make_edit_button(obj)


class DekanatlarAdmin(admin.ModelAdmin):
    list_display = ('id', 'nomi', 'dekan', 'tahrirlash_tugmasi')
    search_fields = ('nomi', 'dekan__ism', 'dekan__familiya')
    list_filter = ('nomi',)
    list_per_page = 25

    @admin.display(description="Amallar")
    def tahrirlash_tugmasi(self, obj):
        return make_edit_button(obj)


# --- Register ---
admin.site.register(Foydalanuvchilar, FoydalanuvchilarAdmin)
admin.site.register(Kafedralar, KafedralarAdmin)
admin.site.register(oquvIshlari, oquvIshlariAdmin)
admin.site.register(ilmiy_ishlari, ilmiy_ishlariAdmin)
admin.site.register(Dekanatlar, DekanatlarAdmin)
admin.site.register(video_darslar, video_darslarAdmin)
admin.site.register(KafedraTalablari, KafedraTalablariAdmin)
