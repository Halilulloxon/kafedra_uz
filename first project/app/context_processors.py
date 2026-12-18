"""Barcha shablonlarga uzatiladigan umumiy qiymatlar."""

from . import google_oauth
from .models import Foydalanuvchilar, Kafedralar


def google_sozlamalari(request):
    """"Google bilan davom etish" bayrog'i va Kafedra mudiri uchun kutayotgan o'qituvchilar soni."""
    kontekst = {
        'google_yoqilgan': google_oauth.sozlangan(),
        'kutilayotgan_oqituvchilar_soni': 0,
    }
    user_id = request.session.get('user_id') if hasattr(request, 'session') else None
    if user_id:
        foydalanuvchi = (
            Foydalanuvchilar.objects.select_related('kafedra')
            .filter(id=user_id)
            .first()
        )
        if foydalanuvchi and foydalanuvchi.foydalanuvchi_rol == 'kafedra mudiri':
            kafedra = foydalanuvchi.kafedra or Kafedralar.objects.filter(mudir=foydalanuvchi).first()
            if kafedra:
                kontekst['kutilayotgan_oqituvchilar_soni'] = Foydalanuvchilar.objects.filter(
                    kafedra=kafedra,
                    foydalanuvchi_rol='oqituvchi',
                    accepted=False,
                ).count()
    return kontekst
