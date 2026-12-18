import time
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout as auth_logout
from django.http import JsonResponse
from django.shortcuts import redirect


class AutoLogoutIdleMiddleware:
    """Foydalanuvchi 30 daqiqa davomida saytdan foydalanmasa (inactivity / harakatsizlik),

    uning profilidan avtomatik ravishda chiqib ketishini ta'minlovchi middleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        # Sukut bo'yicha 30 daqiqa = 1800 soniya
        self.idle_timeout = getattr(settings, 'AUTO_LOGOUT_IDLE_TIMEOUT', 1800)

    def __call__(self, request):
        path = request.path_info or request.path

        # Statik va media fayllarga tegmaymiz
        if (
            path.startswith('/static/')
            or path.startswith('/media/')
            or path == '/favicon.ico'
        ):
            return self.get_response(request)

        # Login/logout sahifalarida tekshirmaymiz
        if (
            path.startswith('/login')
            or path.startswith('/logout')
            or path.startswith('/google/')
            or path.startswith('/registratsiya')
            or path.startswith('/parolni-tiklash')
        ):
            return self.get_response(request)

        # Foydalanuvchi tizimga kirganmi?
        user_id = request.session.get('user_id')
        is_authenticated = bool(
            hasattr(request, 'user') and request.user.is_authenticated
        )

        if user_id or is_authenticated:
            now = time.time()
            last_activity = request.session.get('last_activity')

            if last_activity is not None:
                try:
                    elapsed = now - float(last_activity)
                except (ValueError, TypeError):
                    elapsed = 0

                if elapsed > self.idle_timeout:
                    # 30 daqiqadan ko'p vaqt o'tgan — sessiyani bekor qilamiz
                    if hasattr(request, 'user') and request.user.is_authenticated:
                        auth_logout(request)
                    request.session.flush()

                    # AJAX yoki fetch so'rov bo'lsa
                    is_ajax = (
                        request.headers.get('x-requested-with') == 'XMLHttpRequest'
                        or request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest'
                        or 'application/json' in request.headers.get('accept', '').lower()
                        or 'application/json' in request.META.get('HTTP_ACCEPT', '').lower()
                        or path.startswith('/api/')
                    )
                    if is_ajax:
                        return JsonResponse(
                            {
                                'error': 'session_expired',
                                'message': (
                                    "Siz 30 daqiqa davomida saytdan foydalanmadingiz. "
                                    "Xavfsizlik maqsadida profilingizdan chiqildi."
                                ),
                                'redirect': '/login/?reason=inactivity',
                            },
                            status=401,
                        )

                    messages.warning(
                        request,
                        "Siz 30 daqiqa davomida saytdan foydalanmadingiz. "
                        "Xavfsizlik maqsadida profilingizdan chiqildi.",
                    )
                    return redirect('/login/?reason=inactivity')

            # Har bir so'rovda oxirgi faollik vaqtini yangilaymiz
            request.session['last_activity'] = now

        return self.get_response(request)
