/* ==========================================================================
   Kafedralar.uz — PDF ni sayt ichida ko'rsatuvchi modal oyna
   Har qanday .pdf havolasi (yuklab olish havolasidan tashqari) shu oynada
   ochiladi. Agar muallif yuklab olishga ruxsat bermagan bo'lsa
   (X-Yuklab-Ruxsat: 0), fayl faqat himoyalangan Canvas ko'rinishida
   (yuklab olish, chop etish va saqlash tugmalariz) ko'rsatiladi.
   ========================================================================== */
(function () {
    'use strict';

    var oyna = null;
    var ramka = null;
    var sarlavha = null;
    var ruxsatNishon = null;
    var yuklashTugmasi = null;
    var yangiOynaTugmasi = null;
    var oxirgiFokus = null;
    var himoyalanganRejim = false;
    var pdfjsYuklanmoqda = null;

    var PDFJS_CDN = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js';
    var PDFJS_WORKER = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';

    function pdfMi(havola) {
        var manzil = (havola.getAttribute('href') || '').split('?')[0].split('#')[0];
        return /\.pdf$/i.test(manzil);
    }

    function pdfjsYukla() {
        if (window.pdfjsLib) {
            window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
            return Promise.resolve(window.pdfjsLib);
        }
        if (pdfjsYuklanmoqda) return pdfjsYuklanmoqda;
        pdfjsYuklanmoqda = new Promise(function (resolve, reject) {
            var s = document.createElement('script');
            s.src = PDFJS_CDN;
            s.crossOrigin = 'anonymous';
            s.onload = function () {
                if (window.pdfjsLib) {
                    window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
                    resolve(window.pdfjsLib);
                } else {
                    reject(new Error('pdfjsLib topilmadi'));
                }
            };
            s.onerror = reject;
            document.head.appendChild(s);
        });
        return pdfjsYuklanmoqda;
    }

    function yarat() {
        if (oyna) return;

        oyna = document.createElement('div');
        oyna.className = 'pdfm-overlay';
        oyna.setAttribute('role', 'dialog');
        oyna.setAttribute('aria-modal', 'true');
        oyna.innerHTML =
            '<div class="pdfm">' +
                '<div class="pdfm-head">' +
                    '<div class="pdfm-title"><i class="fas fa-file-pdf"></i> <span></span></div>' +
                    '<span class="pdfm-readonly-badge" style="display:none;"><i class="fas fa-lock"></i> Faqat o\'qish</span>' +
                    '<div class="pdfm-tools">' +
                        '<a class="pdfm-btn pdfm-new" target="_blank" rel="noopener" title="Yangi oynada ochish">' +
                            '<i class="fas fa-up-right-from-square"></i></a>' +
                        '<a class="pdfm-btn pdfm-download" download title="Yuklab olish">' +
                            '<i class="fas fa-download"></i></a>' +
                        '<button type="button" class="pdfm-btn pdfm-close" title="Yopish" aria-label="Yopish">' +
                            '<i class="fas fa-xmark"></i></button>' +
                    '</div>' +
                '</div>' +
                '<div class="pdfm-body"></div>' +
            '</div>';

        document.body.appendChild(oyna);

        ramka = oyna.querySelector('.pdfm-body');
        sarlavha = oyna.querySelector('.pdfm-title span');
        ruxsatNishon = oyna.querySelector('.pdfm-readonly-badge');
        yuklashTugmasi = oyna.querySelector('.pdfm-download');
        yangiOynaTugmasi = oyna.querySelector('.pdfm-new');

        oyna.querySelector('.pdfm-close').addEventListener('click', yop);
        oyna.addEventListener('click', function (e) {
            if (e.target === oyna) yop();
        });
        oyna.addEventListener('contextmenu', function (e) {
            if (himoyalanganRejim) e.preventDefault();
        });
        oyna.addEventListener('dragstart', function (e) {
            if (himoyalanganRejim) e.preventDefault();
        });
    }

    function ruxsatniBil(manzil) {
        return fetch(manzil, { method: 'HEAD', credentials: 'same-origin' })
            .then(function (r) { return r.headers.get('X-Yuklab-Ruxsat') !== '0'; })
            .catch(function () { return true; });
    }

    function himoyalanganCanvasKorsat(manzil) {
        ramka.innerHTML =
            '<div class="pdfm-canvas-wrap">' +
                '<div class="pdfm-canvas-bar">' +
                    '<button type="button" class="pdfm-zbtn" data-z="-0.25" aria-label="Kichiklashtirish">&minus;</button>' +
                    '<span class="pdfm-zlabel">120%</span>' +
                    '<button type="button" class="pdfm-zbtn" data-z="0.25" aria-label="Kattalashtirish">+</button>' +
                    '<span class="pdfm-pcount"></span>' +
                '</div>' +
                '<div class="pdfm-canvas-pages"><div class="pdfm-loading">Hujjat ochilmoqda...</div></div>' +
            '</div>';

        var pagesEl = ramka.querySelector('.pdfm-canvas-pages');
        var zLabel = ramka.querySelector('.pdfm-zlabel');
        var pCount = ramka.querySelector('.pdfm-pcount');
        var pdfDoc = null;
        var scale = 1.2;

        function zaxiraObyekt() {
            ramka.innerHTML =
                '<object data="' + manzil + '#toolbar=0&navpanes=0&scrollbar=1" type="application/pdf">' +
                    '<div class="pdfm-fallback">' +
                        '<i class="fas fa-file-pdf"></i>' +
                        '<strong>Hujjatni shu oynada ko\'rsatib bo\'lmadi</strong>' +
                        '<span>Muallif yuklab olishga ruxsat bermagan.</span>' +
                        '<div class="pdfm-fallback-btns">' +
                            '<a class="read-btn" data-no-modal target="_blank" rel="noopener" href="' + manzil + '">' +
                                '<i class="fas fa-up-right-from-square"></i> Yangi oynada o\'qish</a>' +
                        '</div>' +
                    '</div>' +
                '</object>';
        }

        function chiz() {
            if (!pdfDoc || !oyna.classList.contains('is-open')) return;
            zLabel.textContent = Math.round(scale * 100) + '%';
            pagesEl.innerHTML = '';
            var dpr = Math.min(window.devicePixelRatio || 1, 2);
            var chain = Promise.resolve();
            for (var n = 1; n <= pdfDoc.numPages; n++) {
                (function (num) {
                    chain = chain.then(function () {
                        if (!oyna.classList.contains('is-open')) return;
                        return pdfDoc.getPage(num).then(function (page) {
                            var vp = page.getViewport({ scale: scale });
                            var c = document.createElement('canvas');
                            c.width = Math.floor(vp.width * dpr);
                            c.height = Math.floor(vp.height * dpr);
                            c.style.width = Math.floor(vp.width) + 'px';
                            pagesEl.appendChild(c);
                            var ctx = c.getContext('2d');
                            ctx.scale(dpr, dpr);
                            return page.render({ canvasContext: ctx, viewport: vp }).promise;
                        });
                    });
                })(n);
            }
        }

        ramka.querySelectorAll('.pdfm-zbtn').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var delta = parseFloat(btn.getAttribute('data-z'));
                var next = Math.round((scale + delta) * 100) / 100;
                if (next >= 0.7 && next <= 2.4) {
                    scale = next;
                    chiz();
                }
            });
        });

        Promise.all([
            pdfjsYukla(),
            fetch(manzil, { credentials: 'same-origin', headers: { 'X-Kafedra-Reader': '1' } })
                .then(function (r) {
                    if (!r.ok) throw new Error('HTTP ' + r.status);
                    return r.arrayBuffer();
                })
        ]).then(function (res) {
            return res[0].getDocument({ data: res[1] }).promise;
        }).then(function (doc) {
            pdfDoc = doc;
            pCount.textContent = doc.numPages + ' bet';
            chiz();
        }).catch(zaxiraObyekt);
    }

    function och(manzil, nom) {
        yarat();
        oxirgiFokus = document.activeElement;
        ruxsatniBil(manzil).then(function (yuklashMumkin) {
            korsat(manzil, nom, yuklashMumkin);
        });
    }

    function korsat(manzil, nom, yuklashMumkin) {
        himoyalanganRejim = !yuklashMumkin;
        sarlavha.textContent = nom || 'Hujjat';
        yuklashTugmasi.setAttribute('href', manzil);
        yuklashTugmasi.style.display = yuklashMumkin ? '' : 'none';
        ruxsatNishon.style.display = yuklashMumkin ? 'none' : 'inline-flex';
        yangiOynaTugmasi.setAttribute('href', manzil);

        document.body.classList.toggle('pdfm-protected', himoyalanganRejim);
        oyna.classList.add('is-open');
        document.body.classList.add('pdfm-lock');
        oyna.querySelector('.pdfm-close').focus();

        if (!yuklashMumkin) {
            himoyalanganCanvasKorsat(manzil);
            return;
        }

        ramka.innerHTML =
            '<object data="' + manzil + '" type="application/pdf">' +
                '<div class="pdfm-fallback">' +
                    '<i class="fas fa-file-pdf"></i>' +
                    '<strong>Hujjatni shu oynada ko\'rsatib bo\'lmadi</strong>' +
                    '<span>Brauzeringiz PDF ni sayt ichida ochmayapti. Quyidagilardan birini tanlang:</span>' +
                    '<div class="pdfm-fallback-btns">' +
                        '<a class="read-btn" data-no-modal target="_blank" rel="noopener" href="' + manzil + '">' +
                            '<i class="fas fa-up-right-from-square"></i> Yangi oynada ochish</a>' +
                        '<a class="download-btn" download href="' + manzil + '">' +
                            '<i class="fas fa-download"></i> Yuklab olish</a>' +
                    '</div>' +
                '</div>' +
            '</object>';
    }

    function yop() {
        if (!oyna) return;
        himoyalanganRejim = false;
        oyna.classList.remove('is-open');
        document.body.classList.remove('pdfm-lock', 'pdfm-protected');
        ramka.innerHTML = '';
        if (oxirgiFokus && oxirgiFokus.focus) oxirgiFokus.focus();
    }

    document.addEventListener('click', function (e) {
        var havola = e.target.closest ? e.target.closest('a[href]') : null;
        if (!havola) return;
        if (havola.hasAttribute('download')) return;
        if (havola.dataset.noModal !== undefined) return;
        if (!pdfMi(havola)) return;

        if (havola.host && havola.host !== window.location.host) return;

        e.preventDefault();
        var nom = (havola.closest('.pp-card, .pp-row, .tp-card, .tp-row, article') || {}).querySelector
            ? (havola.closest('.pp-card, .pp-row, .tp-card, .tp-row, article').querySelector('h3, h4, .pp-title, .pp-card-title') || {}).textContent
            : '';
        och(havola.getAttribute('href'), (nom || havola.textContent || '').trim());
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') yop();
        if (himoyalanganRejim && (e.ctrlKey || e.metaKey) && ['s', 'p', 'u'].indexOf(e.key.toLowerCase()) !== -1) {
            e.preventDefault();
        }
    });

    window.pdfModalOch = och;
    window.pdfModalYop = yop;
})();
