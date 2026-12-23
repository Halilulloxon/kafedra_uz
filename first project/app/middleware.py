import re
import secrets
import time
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout as auth_logout
from django.http import JsonResponse
from django.shortcuts import redirect

_SCRIPT_TAG_RE = re.compile(rb'<script(?![^>]*\bnonce\s*=)(?=[\s>])', re.IGNORECASE)


class SecurityHeadersMiddleware:
    """MDN HTTP Observatory A+ darajasi uchun CSP (nonce), HSTS va xavfsizlik sarlavhalarini qo'shadi."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        nonce = secrets.token_urlsafe(16)
        request.csp_nonce = nonce

        response = self.get_response(request)

        is_https = (
            request.is_secure()
            or request.META.get('HTTP_X_FORWARDED_PROTO', '').split(',')[0].strip().lower() == 'https'
        )
        path = request.path_info or request.path

        if path.startswith('/admin/') or path.startswith('/ux-baholash'):
            script_src = (
                f"'self' 'nonce-{nonce}' 'unsafe-inline' "
                "https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://unpkg.com"
            )
        else:
            script_src = (
                f"'self' 'nonce-{nonce}' "
                "https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://unpkg.com"
            )

        directives = [
            "default-src 'self'",
            f"script-src {script_src}",
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com https://cdn.jsdelivr.net",
            "img-src 'self' data: blob: https:",
            "font-src 'self' data: https://fonts.gstatic.com https://cdnjs.cloudflare.com",
            "connect-src 'self' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net",
            "media-src 'self' blob:",
            "worker-src 'self' blob: https://cdnjs.cloudflare.com",
            "frame-src 'self' https://www.youtube.com https://www.youtube-nocookie.com",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self' https://accounts.google.com",
            "frame-ancestors 'self'",
        ]
        if is_https:
            directives.append("upgrade-insecure-requests")

        content_type = (response.get('Content-Type') or '').lower()
        if (
            not getattr(response, 'streaming', False)
            and 'text/html' in content_type
            and getattr(response, 'content', None)
        ):
            response.content = _SCRIPT_TAG_RE.sub(
                f'<script nonce="{nonce}"'.encode('ascii'),
                response.content,
            )
            if 'Content-Length' in response:
                response['Content-Length'] = str(len(response.content))

        response.setdefault('Content-Security-Policy', '; '.join(directives))
        response.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.setdefault('X-Content-Type-Options', 'nosniff')
        response.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.setdefault('Cross-Origin-Opener-Policy', 'same-origin')
        response.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()')

        if is_https and not settings.DEBUG:
            response.setdefault(
                'Strict-Transport-Security',
                'max-age=31536000; includeSubDomains; preload',
            )

        return response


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
            or path.startswith('/admin/login')
            or path.startswith('/admin/logout')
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
