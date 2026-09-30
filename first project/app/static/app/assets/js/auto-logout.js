/**
 * Kafedralar.uz - Avtomatik Sessiyani Yakunlash (Auto-Logout)
 * Foydalanuvchi 30 daqiqa (1800 soniya) davomida saytdan foydalanmasa,
 * xavfsizlik maqsadida profilidan avtomatik ravishda chiqib ketadi.
 */
(function () {
    const TIMEOUT_MS = 30 * 60 * 1000; // 30 daqiqa = 1,800,000 ms
    const STORAGE_KEY = 'kafedralar_user_last_active';
    const THROTTLE_MS = 10 * 1000;      // Harakatlarni 10 soniyada bir marta saqlash

    let lastRecorded = 0;

    // Faollik vaqtini yangilash (localStorage orqali barcha ochiq vkladkalar sinxronlanadi)
    function recordActivity() {
        const now = Date.now();
        if (now - lastRecorded > THROTTLE_MS) {
            lastRecorded = now;
            try {
                localStorage.setItem(STORAGE_KEY, now.toString());
            } catch (e) {
                // localStorage xatolik berishi mumkin bo'lgan holatlar (incognito maxsus rejim)
            }
        }
    }

    // Sahifa birinchi marta ochilganda
    const initialNow = Date.now();
    let stored = null;
    try {
        stored = localStorage.getItem(STORAGE_KEY);
    } catch (e) {}

    if (!stored || initialNow - parseInt(stored, 10) > TIMEOUT_MS) {
        recordActivity();
    } else {
        lastRecorded = parseInt(stored, 10);
    }

    // Foydalanuvchi harakatlarini kuzatish
    const events = ['mousedown', 'mousemove', 'keydown', 'scroll', 'touchstart', 'click'];
    events.forEach(function (eventName) {
        window.addEventListener(eventName, recordActivity, { passive: true });
    });

    // Har 10 soniyada tekshirib turish
    setInterval(function () {
        let lastActive = lastRecorded;
        try {
            const currentStored = localStorage.getItem(STORAGE_KEY);
            if (currentStored) {
                lastActive = parseInt(currentStored, 10);
            }
        } catch (e) {}

        const elapsed = Date.now() - lastActive;

        if (elapsed >= TIMEOUT_MS) {
            // 30 daqiqa o'tdi — sessiyadan chiqaramiz
            try {
                localStorage.removeItem(STORAGE_KEY);
            } catch (e) {}

            window.location.href = '/logout/?reason=inactivity';
        }
    }, 10 * 1000);
})();
