"""
Definition of forms.
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils.translation import gettext_lazy as _

class BootstrapAuthenticationForm(AuthenticationForm):
    """Authentication form which uses boostrap CSS."""
    username = forms.CharField(max_length=254,
                               widget=forms.TextInput({
                                   'class': 'form-control',
                                   'placeholder': 'User name'}))
    password = forms.CharField(label=_("Password"),
                               widget=forms.PasswordInput({
                                   'class': 'form-control',
                                   'placeholder':'Password'}))
from django import forms
from .models import ilmiy_ishlari as Ilmiy, oquvIshlari as Oquv, video_darslar as Video  

import os
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile

DANGEROUS_EXTENSIONS = {'.php', '.phtml', '.php5', '.py', '.sh', '.bat', '.exe', '.js', '.jsp', '.cgi', '.html', '.htm', '.htaccess'}

def validate_safe_document(file_obj):
    if not file_obj:
        return file_obj
    ext = os.path.splitext(file_obj.name)[1].lower()
    if ext in DANGEROUS_EXTENSIONS:
        raise ValidationError("Xavfsizlik talabi: Ushbu turdagi fayllarni yuklash taqiqlangan!")
    allowed = {'.pdf', '.doc', '.docx', '.zip', '.rar', '.ppt', '.pptx', '.xls', '.xlsx', '.txt'}
    if ext not in allowed:
        raise ValidationError(f"Faqat quyidagi turdagi fayllar qabul qilinadi: {', '.join(allowed)}")
    if file_obj.size > 50 * 1024 * 1024:
        raise ValidationError("Fayl hajmi 50 MB dan oshmasligi kerak!")
    return file_obj

def validate_safe_image(img_obj):
    if not img_obj:
        return img_obj
    ext = os.path.splitext(img_obj.name)[1].lower()
    allowed = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}
    if ext not in allowed:
        raise ValidationError("Faqat rasm fayllari (.jpg, .jpeg, .png, .webp) yuklanishi mumkin!")
    if img_obj.size > 10 * 1024 * 1024:
        raise ValidationError("Rasm hajmi 10 MB dan oshmasligi kerak!")
    return img_obj

def validate_safe_video(video_obj):
    if not video_obj:
        return video_obj
    ext = os.path.splitext(video_obj.name)[1].lower()
    allowed = {'.mp4', '.mkv', '.avi', '.mov', '.webm'}
    if ext not in allowed:
        raise ValidationError("Faqat video fayllari (.mp4, .mkv, .avi, .mov, .webm) yuklanishi mumkin!")
    if video_obj.size > 250 * 1024 * 1024:
        raise ValidationError("Video hajmi 250 MB dan oshmasligi kerak!")
    return video_obj


def _norm_ilmiy_turi(val):
    if not val:
        return val
    v = str(val).strip()
    if v.lower() == 'patent':
        return 'patent'
    return v


def _norm_oquv_turi(val):
    if not val:
        return val
    v = str(val).strip()
    for ch in ('\u2018', '\u2019', "'"):
        v = v.replace(ch, '`')
    return v


def _copy_mutable_data(args, kwargs, normalizer):
    args = list(args)
    if args and args[0] is not None:
        d = args[0].copy()
        normalizer(d)
        args[0] = d
    elif kwargs.get('data') is not None:
        d = kwargs['data'].copy()
        normalizer(d)
        kwargs['data'] = d
    return tuple(args), kwargs


class _ChekboksMixin:
    """Belgilash (checkbox) maydonlari form-control o'rniga chiroyli katakcha bo'lib chiqsin."""
    CHEKBOKS = ('foreveryone', 'yuklab_olish')

    def _uslub(self):
        if 'ish_mualliflari' in self.fields:
            self.fields['ish_mualliflari'].required = False
        if 'sana' in self.fields:
            self.fields['sana'].input_formats = ['%d/%m/%Y', '%d.%m.%Y', '%Y-%m-%d']
        if self.instance and self.instance.pk and 'fayl' in self.fields:
            self.fields['fayl'].required = False

        for name, field in self.fields.items():
            if isinstance(field, forms.FileField):
                field.max_length = None
            if name in self.CHEKBOKS:
                field.widget.attrs.update({
                    'class': 'form-check-input',
                    'style': 'width:20px; height:20px; cursor:pointer; position:static; margin:0;'
                })
            else:
                field.widget.attrs.update({
                    'class': 'form-control',
                    'style': 'border-radius:8px; padding:8px; font-size:14px;'
                })


class IlmiyForm(_ChekboksMixin, forms.ModelForm):
    class Meta:
        model = Ilmiy
        fields = ['turi', 'nomi', 'haqida', 'muallif', 'ish_mualliflari', 'sana', 'kategoriya', 'fayl', 'foreveryone', 'yuklab_olish', 'dgu_raqami', 'maqola_link']

    def clean_fayl(self):
        f = self.cleaned_data.get('fayl')
        if isinstance(f, UploadedFile):
            return validate_safe_document(f)
        return f

    def clean(self):
        cleaned = super().clean()
        turi_val = (cleaned.get('turi') or '').lower()
        if 'ehm' in turi_val or 'patent' in turi_val or 'guvohnoma' in turi_val:
            cleaned['maqola_link'] = ''
        return cleaned

    def __init__(self, *args, **kwargs):
        def _prep(d):
            if d.get('turi'):
                d['turi'] = _norm_ilmiy_turi(d.get('turi'))
            t_low = (d.get('turi') or '').lower()
            if 'ehm' in t_low or 'patent' in t_low or 'guvohnoma' in t_low:
                if 'maqola_link' in d:
                    d['maqola_link'] = ''
            elif d.get('maqola_link'):
                lnk = str(d.get('maqola_link')).strip()
                if lnk and '://' not in lnk and not lnk.startswith('/'):
                    lnk = 'https://' + lnk
                d['maqola_link'] = lnk

        args, kwargs = _copy_mutable_data(args, kwargs, _prep)
        super().__init__(*args, **kwargs)
        self._uslub()
        if self.instance and self.instance.pk and self.instance.turi:
            norm_t = _norm_ilmiy_turi(self.instance.turi)
            self.initial['turi'] = norm_t
            choices = list(self.fields['turi'].choices)
            if norm_t not in [c[0] for c in choices]:
                self.fields['turi'].choices = choices + [(norm_t, norm_t)]
        if 'dgu_raqami' in self.fields:
            self.fields['dgu_raqami'].widget.attrs.update({
                'placeholder': 'Masalan: № DGU 21495'
            })
        if 'maqola_link' in self.fields:
            self.fields['maqola_link'].widget.attrs.update({
                'placeholder': 'Masalan: https://doi.org/... yoki jurnal havolasi'
            })


class OquvForm(_ChekboksMixin, forms.ModelForm):
    class Meta:
        model = Oquv
        fields = ['turi', 'nomi', 'haqida', 'muallif', 'ish_mualliflari', 'sana', 'betlar_soni', 'fayl', 'foreveryone', 'yuklab_olish', 'image']

    def clean_fayl(self):
        f = self.cleaned_data.get('fayl')
        if isinstance(f, UploadedFile):
            return validate_safe_document(f)
        return f

    def clean_image(self):
        img = self.cleaned_data.get('image')
        if isinstance(img, UploadedFile):
            return validate_safe_image(img)
        return img

    def __init__(self, *args, **kwargs):
        def _prep(d):
            if d.get('turi'):
                d['turi'] = _norm_oquv_turi(d.get('turi'))

        args, kwargs = _copy_mutable_data(args, kwargs, _prep)
        super().__init__(*args, **kwargs)
        self._uslub()
        if self.instance and self.instance.pk and self.instance.turi:
            norm_t = _norm_oquv_turi(self.instance.turi)
            self.initial['turi'] = norm_t
            choices = list(self.fields['turi'].choices)
            if norm_t not in [c[0] for c in choices]:
                self.fields['turi'].choices = choices + [(norm_t, norm_t)]

class VideoForm(forms.ModelForm):
    class Meta:
        model = Video
        fields = ['nomi', 'muallif', 'haqida', 'video', 'video_link', 'sana', 'foreveryone']
        widgets = {
            'sana': forms.DateInput(attrs={'type': 'date'}),
            'haqida': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Video dars haqida qisqacha ma\'lumot...'}),
            'nomi': forms.TextInput(attrs={'placeholder': 'Video dars mavzusi / nomi'}),
            'video_link': forms.URLInput(attrs={'placeholder': 'Masalan: https://www.youtube.com/watch?v=... yoki https://youtu.be/...'}),
        }

    def clean_video(self):
        v = self.cleaned_data.get('video')
        if v:
            return validate_safe_video(v)
        return v

    def clean(self):
        cleaned_data = super().clean()
        video = cleaned_data.get('video')
        video_link = cleaned_data.get('video_link')
        if not video and not video_link:
            raise ValidationError("Video fayli yuklang yoki YouTube/video havolasini kiriting!")
        return cleaned_data

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'video' in self.fields:
            self.fields['video'].required = False
        if 'video_link' in self.fields:
            self.fields['video_link'].required = False
        for name, field in self.fields.items():
            if isinstance(field, forms.FileField):
                field.max_length = None
            if name == 'foreveryone':
                field.widget.attrs.update({
                    'class': 'form-check-input',
                    'style': 'width:20px; height:20px; cursor:pointer;'
                })
            else:
                field.widget.attrs.update({
                    'class': 'form-control',
                    'style': 'border-radius:8px; padding:8px; font-size:14px;'
                })




from .models import KafedraTalablari

class KafedraTalablariForm(forms.ModelForm):
    class Meta:
        model = KafedraTalablari
        fields = ['sarlavha', 'ish_turi', 'talab_miqdori', 'muddati', 'tavsif', 'faol']
        widgets = {
            'muddati': forms.DateInput(attrs={'type': 'date'}),
            'tavsif': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control',
                'style': 'border-radius:8px; padding:8px; font-size:14px;'
            })

