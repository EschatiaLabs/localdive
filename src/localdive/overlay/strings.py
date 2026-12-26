"""Static overlay copy keyed by the product's supported UI locales."""

from __future__ import annotations

from PySide6.QtCore import QLocale, Qt

DEFAULT_LOCALE = "en"
PRODUCT_NAME = "localdive"

UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "mic": "Mic",
        "status_idle": "Ready",
        "status_listening": "Listening",
        "status_thinking": "Thinking",
        "status_acting": "Acting",
        "status_paused": "Paused",
        "status_speaking": "Speaking",
        "status_error": "Error",
        "takeover_paused": "Paused (you are in control)",
        "input_placeholder": "Type a request",
        "route_act": "Action",
        "route_answer": "Answer",
        "route_ask": "Question",
        "route_show": "Guidance",
        "route_error": "Error",
        "route_failed": "Failed",
        "history_you": "You",
        "show_bar": "Show bar",
        "show_localdive": "Show localdive",
        "mute_microphone": "Mute microphone",
        "unmute_microphone": "Unmute microphone",
        "action_accessible": "Action: {label}",
        "reply_accessible": "localdive reply. Open recent exchanges",
        "session_state_accessible": "Session state",
        "live_transcript_accessible": "Live transcript",
        "message_accessible": "Message localdive",
        "reply_voice": "Reply voice",
        "voice_replies": "Voice replies",
        "close": "Close",
        "close_localdive": "Close localdive",
        "stop_task": "Stop task",
        "confirm_request_accessible": "Confirmation request",
        "confirm_prompt_accessible": "Confirmation prompt",
        "allow": "Allow",
        "deny": "Deny",
        "start_at_login": "Start at login",
        "settings_models": "Model settings",
        "settings_title": "Settings",
        "settings_profile": "Profile",
        "settings_profile_desc": "Preset model combinations sized for your computer's memory.",
        "settings_profile_tiny_desc": (
            "Lightweight CPU/8 GB RAM setup; keeps memory usage minimal."
        ),
        "settings_profile_balanced_desc": (
            "Balanced 16 GB RAM setup for everyday desktop tasks."
        ),
        "settings_profile_max_desc": (
            "Large 24 GB GPU or 32 GB Apple Silicon setup for highest accuracy."
        ),
        "settings_profile_hermes_desc": (
            "Hermes language model paired with dedicated vision and decision models."
        ),
        "settings_hardware_rec": "Recommended for this computer: {profile}",
        "settings_profile_too_large": (
            "{profile} may exceed this computer's memory. Recommended: {recommended}."
        ),
        "settings_brain": "Language model",
        "settings_brain_desc": "Handles chat, planning, and tool instructions.",
        "settings_eyes": "Screen and game model",
        "settings_eyes_desc": "Vision model that locates buttons and reads screen content.",
        "settings_decider": "Action decision model",
        "settings_decider_desc": (
            "Fast scorer that verifies and picks the right action; "
            "can reuse the language model to save memory."
        ),
        "settings_decider_reuse": "Same as language model (saves memory)",
        "settings_adapter": "Output format",
        "settings_adapter_desc": "Coordinate format expected by the screen model.",
        "settings_group_recommended_installed": "Recommended (installed)",
        "settings_group_installed": "Installed in {runtime}",
        "settings_group_recommended_missing": "Recommended (not installed)",
        "settings_detecting": "Scanning local runtimes...",
        "settings_refresh": "Refresh",
        "settings_no_runtime": "No local runtime detected",
        "settings_runtime_found": "Detected: {summary}",
        "settings_hint": (
            "Choose models already installed in your local runtime. "
            "Restart localdive to apply changes."
        ),
        "settings_not_installed": (
            "This model is not listed by the selected runtime. "
            "Install it there before use."
        ),
        "settings_save": "Save",
        "settings_cancel": "Cancel",
        "settings_test": "Test models",
        "settings_test_hint": (
            "Tests your current selections without changing your saved configuration."
        ),
        "settings_check": "Save and check",
        "settings_check_title": "Quick model check",
        "settings_check_hint": (
            "Checks each model locally once and reports answer time and memory. "
            "It does not interact with your desktop."
        ),
        "settings_check_running": "Checking models...",
        "settings_check_passed": "All models passed",
        "settings_check_failed": "Model check failed",
        "settings_check_cancelled": "Check cancelled",
        "settings_check_stop": "Stop",
        "settings_saved": "Settings saved. Restart localdive to apply the model changes.",
        "quit": "Quit",
        "unknown_error": "Unknown error",
    },
    "ar": {
        "mic": "الميكروفون",
        "status_idle": "جاهز",
        "status_listening": "يستمع",
        "status_thinking": "يفكر",
        "status_acting": "ينفذ",
        "status_paused": "متوقف مؤقتًا",
        "status_speaking": "يتحدث",
        "status_error": "خطأ",
        "takeover_paused": "متوقف مؤقتًا (أنت تتحكم الآن)",
        "input_placeholder": "اكتب طلبًا",
        "route_act": "إجراء",
        "route_answer": "إجابة",
        "route_ask": "سؤال",
        "route_show": "إرشاد",
        "route_error": "خطأ",
        "route_failed": "فشل",
        "history_you": "أنت",
        "show_bar": "إظهار الشريط",
        "show_localdive": "إظهار localdive",
        "mute_microphone": "كتم الميكروفون",
        "unmute_microphone": "إلغاء كتم الميكروفون",
        "action_accessible": "إجراء: {label}",
        "reply_accessible": "رد localdive. فتح المحادثات الأخيرة",
        "session_state_accessible": "حالة الجلسة",
        "live_transcript_accessible": "النص المباشر",
        "message_accessible": "مراسلة localdive",
        "reply_voice": "الرد الصوتي",
        "voice_replies": "الردود الصوتية",
        "close": "إغلاق",
        "close_localdive": "إغلاق localdive",
        "stop_task": "إيقاف المهمة",
        "confirm_request_accessible": "طلب تأكيد",
        "confirm_prompt_accessible": "رسالة التأكيد",
        "allow": "السماح",
        "deny": "رفض",
        "start_at_login": "التشغيل عند تسجيل الدخول",
        "settings_models": "إعدادات النماذج",
        "settings_title": "الإعدادات",
        "settings_profile": "الملف",
        "settings_profile_desc": "مجموعات نماذج جاهزة مناسبة لحجم ذاكرة جهازك.",
        "settings_profile_tiny_desc": "إعداد خفيف للمعالج و8 غيغابايت رام بأقل استهلاك للذاكرة.",
        "settings_profile_balanced_desc": (
            "إعداد متوازن لـ 16 غيغابايت رام لمهام سطح المكتب اليومية."
        ),
        "settings_profile_max_desc": (
            "إعداد كبير لبطاقة رسوميات 24 غيغابايت أو Apple Silicon "
            "بذاكرة 32 غيغابايت لأعلى دقة."
        ),
        "settings_profile_hermes_desc": "نموذج لغة Hermes مقترن بنموذجي رؤية واتخاذ قرار مخصصين.",
        "settings_hardware_rec": "الموصى به لهذا الجهاز: {profile}",
        "settings_profile_too_large": (
            "قد يتجاوز {profile} ذاكرة هذا الجهاز. الموصى به: {recommended}."
        ),
        "settings_brain": "نموذج اللغة",
        "settings_brain_desc": "يتولى المحادثة والتخطيط وتعليمات الأدوات.",
        "settings_eyes": "نموذج الشاشة والألعاب",
        "settings_eyes_desc": "نموذج رؤية يحدد مواقع الأزرار ويقرأ محتوى الشاشة.",
        "settings_decider": "نموذج اتخاذ القرار",
        "settings_decider_desc": (
            "نموذج سريع يتحقق من الإجراء الصحيح ويختاره؛ "
            "يمكنه إعادة استخدام نموذج اللغة لتوفير الذاكرة."
        ),
        "settings_decider_reuse": "نفس نموذج اللغة (يوفر الذاكرة)",
        "settings_adapter": "تنسيق الإخراج",
        "settings_adapter_desc": "تنسيق الإحداثيات الذي يتوقعه نموذج الشاشة.",
        "settings_group_recommended_installed": "موصى به (مثبّت)",
        "settings_group_installed": "مثبّت في {runtime}",
        "settings_group_recommended_missing": "موصى به (غير مثبّت)",
        "settings_detecting": "جارٍ البحث عن بيئات التشغيل المحلية...",
        "settings_refresh": "تحديث",
        "settings_no_runtime": "لم يتم العثور على بيئة تشغيل محلية",
        "settings_runtime_found": "تم العثور على: {summary}",
        "settings_hint": (
            "اختر نماذج مثبّتة في بيئة التشغيل المحلية. "
            "أعد تشغيل localdive لتطبيق التغييرات."
        ),
        "settings_not_installed": (
            "هذا النموذج غير موجود في قائمة بيئة التشغيل المحددة. "
            "ثبّته قبل الاستخدام."
        ),
        "settings_save": "حفظ",
        "settings_cancel": "إلغاء",
        "settings_test": "اختبار النماذج",
        "settings_test_hint": "يختبر اختياراتك الحالية دون تغيير الإعدادات المحفوظة.",
        "settings_check": "حفظ وفحص",
        "settings_check_title": "فحص سريع للنماذج",
        "settings_check_hint": (
            "يفحص كل نموذج محليًا مرة واحدة ويعرض زمن الاستجابة والذاكرة. "
            "لا يتفاعل مع سطح المكتب."
        ),
        "settings_check_running": "جارٍ فحص النماذج...",
        "settings_check_passed": "نجحت جميع النماذج",
        "settings_check_failed": "فشل فحص النماذج",
        "settings_check_cancelled": "تم إلغاء الفحص",
        "settings_check_stop": "إيقاف",
        "settings_saved": "تم حفظ الإعدادات. أعد تشغيل localdive لتطبيق تغييرات النماذج.",
        "quit": "إنهاء",
        "unknown_error": "خطأ غير معروف",
    },
    "bn": {
        "mic": "মাইক",
        "status_idle": "প্রস্তুত",
        "status_listening": "শুনছে",
        "status_thinking": "ভাবছে",
        "status_acting": "কাজ করছে",
        "status_paused": "বিরতিতে",
        "status_speaking": "বলছে",
        "status_error": "ত্রুটি",
        "takeover_paused": "বিরতিতে (নিয়ন্ত্রণ আপনার হাতে)",
        "input_placeholder": "অনুরোধ লিখুন",
        "route_act": "কাজ",
        "route_answer": "উত্তর",
        "route_ask": "প্রশ্ন",
        "route_show": "নির্দেশনা",
        "route_error": "ত্রুটি",
        "route_failed": "ব্যর্থ",
        "history_you": "আপনি",
        "show_bar": "বার দেখান",
        "show_localdive": "localdive দেখান",
        "mute_microphone": "মাইক মিউট করুন",
        "unmute_microphone": "মাইক আনমিউট করুন",
        "action_accessible": "কাজ: {label}",
        "reply_accessible": "localdive-এর উত্তর। সাম্প্রতিক কথোপকথন খুলুন",
        "session_state_accessible": "সেশনের অবস্থা",
        "live_transcript_accessible": "লাইভ ট্রান্সক্রিপ্ট",
        "message_accessible": "localdive-কে বার্তা দিন",
        "reply_voice": "ভয়েস উত্তর",
        "voice_replies": "ভয়েস উত্তর",
        "close": "বন্ধ করুন",
        "close_localdive": "localdive বন্ধ করুন",
        "stop_task": "কাজ থামান",
        "confirm_request_accessible": "নিশ্চিতকরণের অনুরোধ",
        "confirm_prompt_accessible": "নিশ্চিতকরণের বার্তা",
        "allow": "অনুমতি দিন",
        "deny": "প্রত্যাখ্যান করুন",
        "start_at_login": "লগইনে চালু করুন",
        "settings_models": "মডেল সেটিংস",
        "settings_title": "সেটিংস",
        "settings_profile": "প্রোফাইল",
        "settings_profile_desc": "আপনার কম্পিউটারের মেমরি অনুযায়ী পূর্বনির্ধারিত মডেলের সমন্বয়।",
        "settings_profile_tiny_desc": "হালকা CPU ও 8 GB RAM সেটআপ; কম মেমরি ব্যবহার করে।",
        "settings_profile_balanced_desc": "দৈনন্দিন ডেস্কটপ কাজের জন্য 16 GB RAM ভারসাম্যপূর্ণ সেটআপ।",
        "settings_profile_max_desc": "সর্বোচ্চ নির্ভুলতার জন্য 24 GB GPU বা 32 GB Apple Silicon সেটআপ।",
        "settings_profile_hermes_desc": "আলাদা ভিশন ও সিদ্ধান্ত মডেলের সাথে Hermes ভাষার মডেল।",
        "settings_hardware_rec": "এই কম্পিউটারের জন্য প্রস্তাবিত: {profile}",
        "settings_profile_too_large": (
            "{profile} এই কম্পিউটারের মেমরি ছাড়িয়ে যেতে পারে। প্রস্তাবিত: {recommended}।"
        ),
        "settings_brain": "ভাষার মডেল",
        "settings_brain_desc": "কথোপকথন, পরিকল্পনা এবং টুল নির্দেশনা পরিচালনা করে।",
        "settings_eyes": "স্ক্রিন ও গেম মডেল",
        "settings_eyes_desc": "ভিশন মডেল যা বোতাম খুঁজে বের করে এবং স্ক্রিনের বিষয়বস্তু পড়ে।",
        "settings_decider": "কাজের সিদ্ধান্তের মডেল",
        "settings_decider_desc": (
            "দ্রুত মূল্যায়নকারী যা সঠিক কাজটি যাচাই ও নির্বাচন করে; "
            "মেমরি বাঁচাতে ভাষার মডেল পুনরায় ব্যবহার করতে পারে।"
        ),
        "settings_decider_reuse": "ভাষার মডেলের মতোই (মেমরি বাঁচায়)",
        "settings_adapter": "আউটপুট ফরম্যাট",
        "settings_adapter_desc": "স্ক্রিন মডেলের প্রত্যাশিত স্থানাঙ্ক ফরম্যাট।",
        "settings_group_recommended_installed": "প্রস্তাবিত (ইনস্টল করা)",
        "settings_group_installed": "{runtime}-এ ইনস্টল করা",
        "settings_group_recommended_missing": "প্রস্তাবিত (ইনস্টল করা নেই)",
        "settings_detecting": "স্থানীয় রানটাইম খোঁজা হচ্ছে...",
        "settings_refresh": "রিফ্রেশ",
        "settings_no_runtime": "কোনো স্থানীয় রানটাইম পাওয়া যায়নি",
        "settings_runtime_found": "পাওয়া গেছে: {summary}",
        "settings_hint": (
            "আপনার স্থানীয় রানটাইমে ইনস্টল করা মডেল বেছে নিন। "
            "পরিবর্তন প্রয়োগ করতে localdive পুনরায় চালু করুন।"
        ),
        "settings_not_installed": "এই মডেলটি নির্বাচিত রানটাইমে নেই। ব্যবহারের আগে সেখানে ইনস্টল করুন।",
        "settings_save": "সংরক্ষণ",
        "settings_cancel": "বাতিল",
        "settings_test": "মডেল পরীক্ষা",
        "settings_test_hint": "সংরক্ষিত কনফিগারেশন পরিবর্তন না করেই বর্তমান নির্বাচন পরীক্ষা করে।",
        "settings_check": "সংরক্ষণ ও পরীক্ষা",
        "settings_check_title": "মডেলের দ্রুত পরীক্ষা",
        "settings_check_hint": (
            "প্রতিটি মডেল একবার স্থানীয়ভাবে পরীক্ষা করে উত্তর দেওয়ার সময় ও মেমরির তথ্য দেখায়। "
            "ডেস্কটপে কোনো কাজ করে না।"
        ),
        "settings_check_running": "মডেল পরীক্ষা চলছে...",
        "settings_check_passed": "সব মডেল সফল হয়েছে",
        "settings_check_failed": "মডেল পরীক্ষা ব্যর্থ হয়েছে",
        "settings_check_cancelled": "পরীক্ষা বাতিল হয়েছে",
        "settings_check_stop": "থামান",
        "settings_saved": "সেটিংস সংরক্ষিত হয়েছে। মডেল পরিবর্তন প্রয়োগ করতে localdive পুনরায় চালু করুন।",
        "quit": "প্রস্থান করুন",
        "unknown_error": "অজানা ত্রুটি",
    },
    "de": {
        "mic": "Mikrofon",
        "status_idle": "Bereit",
        "status_listening": "Hört zu",
        "status_thinking": "Denkt nach",
        "status_acting": "Führt aus",
        "status_paused": "Pausiert",
        "status_speaking": "Spricht",
        "status_error": "Fehler",
        "takeover_paused": "Pausiert (Sie haben die Kontrolle)",
        "input_placeholder": "Anfrage eingeben",
        "route_act": "Aktion",
        "route_answer": "Antwort",
        "route_ask": "Frage",
        "route_show": "Anleitung",
        "route_error": "Fehler",
        "route_failed": "Fehlgeschlagen",
        "history_you": "Sie",
        "show_bar": "Leiste anzeigen",
        "show_localdive": "localdive anzeigen",
        "mute_microphone": "Mikrofon stummschalten",
        "unmute_microphone": "Stummschaltung aufheben",
        "action_accessible": "Aktion: {label}",
        "reply_accessible": "localdive-Antwort. Letzte Unterhaltungen öffnen",
        "session_state_accessible": "Sitzungsstatus",
        "live_transcript_accessible": "Live-Transkript",
        "message_accessible": "Nachricht an localdive",
        "reply_voice": "Sprachantwort",
        "voice_replies": "Sprachantworten",
        "close": "Schließen",
        "close_localdive": "localdive schließen",
        "stop_task": "Aufgabe stoppen",
        "confirm_request_accessible": "Bestätigungsanfrage",
        "confirm_prompt_accessible": "Bestätigungsfrage",
        "allow": "Zulassen",
        "deny": "Ablehnen",
        "start_at_login": "Bei Anmeldung starten",
        "settings_models": "Modelleinstellungen",
        "settings_title": "Einstellungen",
        "settings_profile": "Profil",
        "settings_profile_desc": (
            "Vorkonfigurierte Modellkombinationen passend zum Speicher deines Computers."
        ),
        "settings_profile_tiny_desc": (
            "Leichtes CPU-/8-GB-RAM-Profil mit geringem Speicherbedarf."
        ),
        "settings_profile_balanced_desc": (
            "Ausgewogenes 16-GB-RAM-Profil für alltägliche Desktop-Aufgaben."
        ),
        "settings_profile_max_desc": (
            "Großes Profil für 24-GB-GPU oder 32-GB-Apple-Silicon mit höchster Genauigkeit."
        ),
        "settings_profile_hermes_desc": (
            "Hermes-Sprachmodell kombiniert mit eigenem Bild- und Entscheidungsmodell."
        ),
        "settings_hardware_rec": "Empfohlen für diesen Computer: {profile}",
        "settings_profile_too_large": (
            "{profile} benötigt mehr Speicher als verfügbar. Empfohlen: {recommended}."
        ),
        "settings_brain": "Sprachmodell",
        "settings_brain_desc": "Übernimmt Chat, Planung und Werkzeuganweisungen.",
        "settings_eyes": "Bildschirm- und Spielmodell",
        "settings_eyes_desc": (
            "Vision-Modell, das Schaltflächen findet und Bildschirminhalte liest."
        ),
        "settings_decider": "Entscheidungsmodell",
        "settings_decider_desc": (
            "Schnelles Prüfmodell zur Auswahl der richtigen Aktion; "
            "kann das Sprachmodell mitnutzen, um Speicher zu sparen."
        ),
        "settings_decider_reuse": "Wie Sprachmodell (spart Speicher)",
        "settings_adapter": "Ausgabeformat",
        "settings_adapter_desc": "Koordinatenformat, das vom Bildschirmmodell erwartet wird.",
        "settings_group_recommended_installed": "Empfohlen (installiert)",
        "settings_group_installed": "Installiert in {runtime}",
        "settings_group_recommended_missing": "Empfohlen (nicht installiert)",
        "settings_detecting": "Suche lokale Laufzeiten...",
        "settings_refresh": "Aktualisieren",
        "settings_no_runtime": "Keine lokale Laufzeit erkannt",
        "settings_runtime_found": "Erkannt: {summary}",
        "settings_hint": (
            "Wähle Modelle, die in deiner lokalen Laufzeit installiert sind. "
            "Starte localdive neu, um Änderungen anzuwenden."
        ),
        "settings_not_installed": (
            "Dieses Modell ist in der ausgewählten Laufzeit nicht vorhanden. "
            "Installiere es vor der Verwendung."
        ),
        "settings_save": "Speichern",
        "settings_cancel": "Abbrechen",
        "settings_test": "Modelle testen",
        "settings_test_hint": (
            "Testet die aktuelle Auswahl, ohne deine gespeicherte Konfiguration zu ändern."
        ),
        "settings_check": "Speichern und prüfen",
        "settings_check_title": "Schnelltest der Modelle",
        "settings_check_hint": (
            "Prüft jedes Modell einmal lokal und zeigt Antwortzeit und Speicherbelegung. "
            "Es werden keine Desktop-Aktionen ausgeführt."
        ),
        "settings_check_running": "Modelle werden geprüft...",
        "settings_check_passed": "Alle Modelle bestanden",
        "settings_check_failed": "Modellprüfung fehlgeschlagen",
        "settings_check_cancelled": "Prüfung abgebrochen",
        "settings_check_stop": "Stoppen",
        "settings_saved": (
            "Einstellungen gespeichert. Starte localdive neu, "
            "um die Modelländerungen anzuwenden."
        ),
        "quit": "Beenden",
        "unknown_error": "Unbekannter Fehler",
    },
    "es": {
        "mic": "Micrófono",
        "status_idle": "Listo",
        "status_listening": "Escuchando",
        "status_thinking": "Pensando",
        "status_acting": "Actuando",
        "status_paused": "En pausa",
        "status_speaking": "Hablando",
        "status_error": "Error",
        "takeover_paused": "En pausa (tienes el control)",
        "input_placeholder": "Escriba una solicitud",
        "route_act": "Acción",
        "route_answer": "Respuesta",
        "route_ask": "Pregunta",
        "route_show": "Guía",
        "route_error": "Error",
        "route_failed": "Fallido",
        "history_you": "Tú",
        "show_bar": "Mostrar barra",
        "show_localdive": "Mostrar localdive",
        "mute_microphone": "Silenciar micrófono",
        "unmute_microphone": "Activar micrófono",
        "action_accessible": "Acción: {label}",
        "reply_accessible": "Respuesta de localdive. Abrir conversaciones recientes",
        "session_state_accessible": "Estado de la sesión",
        "live_transcript_accessible": "Transcripción en directo",
        "message_accessible": "Escribir a localdive",
        "reply_voice": "Respuesta de voz",
        "voice_replies": "Respuestas de voz",
        "close": "Cerrar",
        "close_localdive": "Cerrar localdive",
        "stop_task": "Detener la tarea",
        "confirm_request_accessible": "Solicitud de confirmación",
        "confirm_prompt_accessible": "Mensaje de confirmación",
        "allow": "Permitir",
        "deny": "Denegar",
        "start_at_login": "Iniciar al abrir sesión",
        "settings_models": "Configuración de modelos",
        "settings_title": "Configuración",
        "settings_profile": "Perfil",
        "settings_profile_desc": (
            "Combinaciones predefinidas de modelos adaptadas a la memoria del equipo."
        ),
        "settings_profile_tiny_desc": (
            "Configuración ligera para CPU y 8 GB de RAM con uso mínimo de memoria."
        ),
        "settings_profile_balanced_desc": (
            "Configuración equilibrada de 16 GB de RAM para tareas diarias."
        ),
        "settings_profile_max_desc": (
            "Configuración grande para GPU de 24 GB o Apple Silicon de 32 GB para máxima precisión."
        ),
        "settings_profile_hermes_desc": (
            "Modelo de lenguaje Hermes junto con modelos dedicados de visión y decisión."
        ),
        "settings_hardware_rec": "Recomendado para este equipo: {profile}",
        "settings_profile_too_large": (
            "{profile} puede superar la memoria de este equipo. Recomendado: {recommended}."
        ),
        "settings_brain": "Modelo de lenguaje",
        "settings_brain_desc": "Gestiona la conversación, la planificación y las herramientas.",
        "settings_eyes": "Modelo de pantalla y juegos",
        "settings_eyes_desc": (
            "Modelo de visión que localiza botones y lee el contenido en pantalla."
        ),
        "settings_decider": "Modelo de decisión de acciones",
        "settings_decider_desc": (
            "Evaluador rápido que verifica y elige la acción correcta; "
            "puede reutilizar el modelo de lenguaje para ahorrar memoria."
        ),
        "settings_decider_reuse": "Igual que el modelo de lenguaje (ahorra memoria)",
        "settings_adapter": "Formato de salida",
        "settings_adapter_desc": "Formato de coordenadas esperado por el modelo de pantalla.",
        "settings_group_recommended_installed": "Recomendados (instalados)",
        "settings_group_installed": "Instalados en {runtime}",
        "settings_group_recommended_missing": "Recomendados (no instalados)",
        "settings_detecting": "Buscando entornos locales...",
        "settings_refresh": "Actualizar",
        "settings_no_runtime": "No se detectó ningún entorno local",
        "settings_runtime_found": "Detectado: {summary}",
        "settings_hint": (
            "Elige modelos instalados en tu entorno local. "
            "Reinicia localdive para aplicar los cambios."
        ),
        "settings_not_installed": (
            "Este modelo no aparece en el entorno seleccionado. "
            "Instálalo antes de usarlo."
        ),
        "settings_save": "Guardar",
        "settings_cancel": "Cancelar",
        "settings_test": "Probar modelos",
        "settings_test_hint": (
            "Prueba tu selección actual sin modificar la configuración guardada."
        ),
        "settings_check": "Guardar y comprobar",
        "settings_check_title": "Comprobación rápida de modelos",
        "settings_check_hint": (
            "Prueba cada modelo local una vez e informa del tiempo de respuesta y la memoria. "
            "No realiza acciones en el escritorio."
        ),
        "settings_check_running": "Comprobando modelos...",
        "settings_check_passed": "Todos los modelos pasaron",
        "settings_check_failed": "Error en la comprobación de modelos",
        "settings_check_cancelled": "Comprobación cancelada",
        "settings_check_stop": "Detener",
        "settings_saved": (
            "Se guardó la configuración. Reinicia localdive "
            "para aplicar los cambios de modelo."
        ),
        "quit": "Salir",
        "unknown_error": "Error desconocido",
    },
    "fr": {
        "mic": "Micro",
        "status_idle": "Prêt",
        "status_listening": "Écoute",
        "status_thinking": "Réflexion",
        "status_acting": "Exécution",
        "status_paused": "En pause",
        "status_speaking": "Parle",
        "status_error": "Erreur",
        "takeover_paused": "En pause (vous avez le contrôle)",
        "input_placeholder": "Saisissez une demande",
        "route_act": "Action",
        "route_answer": "Réponse",
        "route_ask": "Question",
        "route_show": "Guide",
        "route_error": "Erreur",
        "route_failed": "Échec",
        "history_you": "Vous",
        "show_bar": "Afficher la barre",
        "show_localdive": "Afficher localdive",
        "mute_microphone": "Couper le micro",
        "unmute_microphone": "Réactiver le micro",
        "action_accessible": "Action : {label}",
        "reply_accessible": "Réponse de localdive. Ouvrir les échanges récents",
        "session_state_accessible": "État de la session",
        "live_transcript_accessible": "Transcription en direct",
        "message_accessible": "Écrire à localdive",
        "reply_voice": "Réponse vocale",
        "voice_replies": "Réponses vocales",
        "close": "Fermer",
        "close_localdive": "Fermer localdive",
        "stop_task": "Arrêter la tâche",
        "confirm_request_accessible": "Demande de confirmation",
        "confirm_prompt_accessible": "Message de confirmation",
        "allow": "Autoriser",
        "deny": "Refuser",
        "start_at_login": "Lancer à l’ouverture de session",
        "settings_models": "Paramètres des modèles",
        "settings_title": "Paramètres",
        "settings_profile": "Profil",
        "settings_profile_desc": (
            "Combinaisons prédéfinies de modèles adaptées à la mémoire de votre ordinateur."
        ),
        "settings_profile_tiny_desc": (
            "Configuration légère CPU / 8 Go de RAM à faible empreinte mémoire."
        ),
        "settings_profile_balanced_desc": (
            "Configuration équilibrée pour 16 Go de RAM au quotidien."
        ),
        "settings_profile_max_desc": (
            "Grande configuration pour GPU 24 Go ou Apple Silicon 32 Go "
            "pour une précision maximale."
        ),
        "settings_profile_hermes_desc": (
            "Modèle de langage Hermes associé à des modèles dédiés de vision et de décision."
        ),
        "settings_hardware_rec": "Recommandé pour cet ordinateur : {profile}",
        "settings_profile_too_large": (
            "{profile} peut dépasser la mémoire de cet ordinateur. Recommandé : {recommended}."
        ),
        "settings_brain": "Modèle de langage",
        "settings_brain_desc": "Gère la discussion, la planification et les appels d'outils.",
        "settings_eyes": "Modèle d’écran et de jeu",
        "settings_eyes_desc": (
            "Modèle de vision qui repère les boutons et lit le contenu de l'écran."
        ),
        "settings_decider": "Modèle de décision des actions",
        "settings_decider_desc": (
            "Évaluateur rapide qui vérifie et choisit la bonne action ; "
            "peut réutiliser le modèle de langage pour économiser la mémoire."
        ),
        "settings_decider_reuse": "Identique au modèle de langage (économise la mémoire)",
        "settings_adapter": "Format de sortie",
        "settings_adapter_desc": "Format de coordonnées attendu par le modèle d'écran.",
        "settings_group_recommended_installed": "Recommandés (installés)",
        "settings_group_installed": "Installés dans {runtime}",
        "settings_group_recommended_missing": "Recommandés (non installés)",
        "settings_detecting": "Recherche des moteurs locaux...",
        "settings_refresh": "Actualiser",
        "settings_no_runtime": "Aucun moteur local détecté",
        "settings_runtime_found": "Détecté : {summary}",
        "settings_hint": (
            "Choisissez des modèles installés dans votre moteur local. "
            "Redémarrez localdive pour appliquer les changements."
        ),
        "settings_not_installed": (
            "Ce modèle n’est pas répertorié par le moteur sélectionné. "
            "Installez-le avant de l’utiliser."
        ),
        "settings_save": "Enregistrer",
        "settings_cancel": "Annuler",
        "settings_test": "Tester les modèles",
        "settings_test_hint": (
            "Teste votre sélection actuelle sans modifier la configuration enregistrée."
        ),
        "settings_check": "Enregistrer et vérifier",
        "settings_check_title": "Vérification rapide des modèles",
        "settings_check_hint": (
            "Teste chaque modèle local une fois et indique le temps de réponse et la mémoire. "
            "Aucune action sur le bureau."
        ),
        "settings_check_running": "Vérification des modèles...",
        "settings_check_passed": "Tous les modèles ont réussi",
        "settings_check_failed": "Échec de la vérification des modèles",
        "settings_check_cancelled": "Vérification annulée",
        "settings_check_stop": "Arrêter",
        "settings_saved": (
            "Paramètres enregistrés. Redémarrez localdive "
            "pour appliquer les changements de modèle."
        ),
        "quit": "Quitter",
        "unknown_error": "Erreur inconnue",
    },
    "hi": {
        "mic": "माइक",
        "status_idle": "तैयार",
        "status_listening": "सुन रहा है",
        "status_thinking": "सोच रहा है",
        "status_acting": "काम कर रहा है",
        "status_paused": "रुका हुआ",
        "status_speaking": "बोल रहा है",
        "status_error": "त्रुटि",
        "takeover_paused": "रुका हुआ (नियंत्रण आपके पास है)",
        "input_placeholder": "अनुरोध लिखें",
        "route_act": "कार्रवाई",
        "route_answer": "जवाब",
        "route_ask": "सवाल",
        "route_show": "मार्गदर्शन",
        "route_error": "त्रुटि",
        "route_failed": "विफल",
        "history_you": "आप",
        "show_bar": "बार दिखाएँ",
        "show_localdive": "localdive दिखाएँ",
        "mute_microphone": "माइक म्यूट करें",
        "unmute_microphone": "माइक अनम्यूट करें",
        "action_accessible": "कार्रवाई: {label}",
        "reply_accessible": "localdive का जवाब। हाल की बातचीत खोलें",
        "session_state_accessible": "सत्र की स्थिति",
        "live_transcript_accessible": "लाइव ट्रांसक्रिप्ट",
        "message_accessible": "localdive को संदेश भेजें",
        "reply_voice": "आवाज़ में जवाब",
        "voice_replies": "आवाज़ में जवाब",
        "close": "बंद करें",
        "close_localdive": "localdive बंद करें",
        "stop_task": "कार्य रोकें",
        "confirm_request_accessible": "पुष्टि का अनुरोध",
        "confirm_prompt_accessible": "पुष्टि संदेश",
        "allow": "अनुमति दें",
        "deny": "अस्वीकार करें",
        "start_at_login": "लॉगिन पर शुरू करें",
        "settings_models": "मॉडल सेटिंग",
        "settings_title": "सेटिंग",
        "settings_profile": "प्रोफ़ाइल",
        "settings_profile_desc": "आपके कंप्यूटर की मेमोरी के अनुसार पूर्व-निर्धारित मॉडल संयोजन।",
        "settings_profile_tiny_desc": "हल्का CPU और 8 GB RAM सेटअप; न्यूनतम मेमोरी उपयोग।",
        "settings_profile_balanced_desc": "रोज़मर्रा के डेस्कटॉप कार्यों के लिए संतुलित 16 GB RAM सेटअप।",
        "settings_profile_max_desc": (
            "उच्चतम सटीकता के लिए 24 GB GPU या 32 GB Apple Silicon सेटअप।"
        ),
        "settings_profile_hermes_desc": (
            "अलग विज़न और निर्णय मॉडल के साथ Hermes भाषा मॉडल।"
        ),
        "settings_hardware_rec": "इस कंप्यूटर के लिए अनुशंसित: {profile}",
        "settings_profile_too_large": (
            "{profile} इस कंप्यूटर की मेमोरी से अधिक हो सकता है। अनुशंसित: {recommended}।"
        ),
        "settings_brain": "भाषा मॉडल",
        "settings_brain_desc": "बातचीत, योजना और टूल निर्देश संभालता है।",
        "settings_eyes": "स्क्रीन और गेम मॉडल",
        "settings_eyes_desc": "विज़न मॉडल जो बटन ढूँढता है और स्क्रीन सामग्री पढ़ता है।",
        "settings_decider": "कार्रवाई निर्णय मॉडल",
        "settings_decider_desc": (
            "तेज़ स्कोरर जो सही कार्रवाई चुनता है; मेमोरी बचाने के लिए "
            "भाषा मॉडल का पुनः उपयोग कर सकता है।"
        ),
        "settings_decider_reuse": "भाषा मॉडल जैसा ही (मेमोरी बचाता है)",
        "settings_adapter": "आउटपुट प्रारूप",
        "settings_adapter_desc": "स्क्रीन मॉडल द्वारा अपेक्षित निर्देशांक प्रारूप।",
        "settings_group_recommended_installed": "अनुशंसित (इंस्टॉल किया गया)",
        "settings_group_installed": "{runtime} में इंस्टॉल किया गया",
        "settings_group_recommended_missing": "अनुशंसित (इंस्टॉल नहीं)",
        "settings_detecting": "स्थानीय रनटाइम खोजे जा रहे हैं...",
        "settings_refresh": "ताज़ा करें",
        "settings_no_runtime": "कोई स्थानीय रनटाइम नहीं मिला",
        "settings_runtime_found": "मिला: {summary}",
        "settings_hint": (
            "अपने स्थानीय रनटाइम में इंस्टॉल किए गए मॉडल चुनें। "
            "बदलाव लागू करने के लिए localdive पुनः शुरू करें।"
        ),
        "settings_not_installed": "यह मॉडल चुने गए रनटाइम में सूचीबद्ध नहीं है। उपयोग से पहले इसे इंस्टॉल करें।",
        "settings_save": "सहेजें",
        "settings_cancel": "रद्द करें",
        "settings_test": "मॉडल जाँचें",
        "settings_test_hint": "सहेजी गई सेटिंग बदले बिना वर्तमान चयन का परीक्षण करता है।",
        "settings_check": "सहेजें और जाँचें",
        "settings_check_title": "मॉडल की त्वरित जाँच",
        "settings_check_hint": (
            "हर मॉडल को एक बार स्थानीय रूप से जाँचता है और उत्तर का समय व मेमोरी दिखाता है। "
            "डेस्कटॉप पर कोई कार्रवाई नहीं करता।"
        ),
        "settings_check_running": "मॉडल जाँचे जा रहे हैं...",
        "settings_check_passed": "सभी मॉडल सफल हुए",
        "settings_check_failed": "मॉडल जाँच विफल रही",
        "settings_check_cancelled": "जाँच रद्द की गई",
        "settings_check_stop": "रोकें",
        "settings_saved": "सेटिंग सहेजी गई। मॉडल बदलाव लागू करने के लिए localdive पुनः शुरू करें।",
        "quit": "बाहर निकलें",
        "unknown_error": "अज्ञात त्रुटि",
    },
    "it": {
        "mic": "Microfono",
        "status_idle": "Pronto",
        "status_listening": "In ascolto",
        "status_thinking": "Elaborazione",
        "status_acting": "In esecuzione",
        "status_paused": "In pausa",
        "status_speaking": "Riproduzione vocale",
        "status_error": "Errore",
        "takeover_paused": "In pausa (hai il controllo)",
        "input_placeholder": "Scrivi una richiesta",
        "route_act": "Azione",
        "route_answer": "Risposta",
        "route_ask": "Domanda",
        "route_show": "Guida",
        "route_error": "Errore",
        "route_failed": "Non riuscito",
        "history_you": "Tu",
        "show_bar": "Mostra barra",
        "show_localdive": "Mostra localdive",
        "mute_microphone": "Disattiva microfono",
        "unmute_microphone": "Attiva microfono",
        "action_accessible": "Azione: {label}",
        "reply_accessible": "Risposta di localdive. Apri le conversazioni recenti",
        "session_state_accessible": "Stato della sessione",
        "live_transcript_accessible": "Trascrizione in tempo reale",
        "message_accessible": "Scrivi a localdive",
        "reply_voice": "Risposta vocale",
        "voice_replies": "Risposte vocali",
        "close": "Chiudi",
        "close_localdive": "Chiudi localdive",
        "stop_task": "Ferma attività",
        "confirm_request_accessible": "Richiesta di conferma",
        "confirm_prompt_accessible": "Messaggio di conferma",
        "allow": "Consenti",
        "deny": "Nega",
        "start_at_login": "Avvia all’accesso",
        "settings_models": "Impostazioni modelli",
        "settings_title": "Impostazioni",
        "settings_profile": "Profilo",
        "settings_profile_desc": (
            "Combinazioni predefinite di modelli dimensionate per la memoria del computer."
        ),
        "settings_profile_tiny_desc": (
            "Configurazione leggera per CPU e 8 GB di RAM con uso minimo di memoria."
        ),
        "settings_profile_balanced_desc": (
            "Configurazione bilanciata da 16 GB di RAM per le attività quotidiane."
        ),
        "settings_profile_max_desc": (
            "Configurazione ampia per GPU da 24 GB o Apple Silicon da 32 GB per massima precisione."
        ),
        "settings_profile_hermes_desc": (
            "Modello linguistico Hermes abbinato a modelli dedicati di visione e decisione."
        ),
        "settings_hardware_rec": "Consigliato per questo computer: {profile}",
        "settings_profile_too_large": (
            "{profile} potrebbe superare la memoria disponibile. Consigliato: {recommended}."
        ),
        "settings_brain": "Modello linguistico",
        "settings_brain_desc": (
            "Gestisce conversazione, pianificazione e istruzioni degli strumenti."
        ),
        "settings_eyes": "Modello per schermo e giochi",
        "settings_eyes_desc": "Modello visivo che individua i pulsanti e legge lo schermo.",
        "settings_decider": "Modello per le decisioni",
        "settings_decider_desc": (
            "Valutatore rapido che verifica e sceglie l'azione giusta; "
            "può riutilizzare il modello linguistico per risparmiare memoria."
        ),
        "settings_decider_reuse": "Uguale al modello linguistico (risparmia memoria)",
        "settings_adapter": "Formato di output",
        "settings_adapter_desc": "Formato delle coordinate atteso dal modello dello schermo.",
        "settings_group_recommended_installed": "Consigliati (installati)",
        "settings_group_installed": "Installati in {runtime}",
        "settings_group_recommended_missing": "Consigliati (non installati)",
        "settings_detecting": "Ricerca dei runtime locali...",
        "settings_refresh": "Aggiorna",
        "settings_no_runtime": "Nessun runtime locale rilevato",
        "settings_runtime_found": "Rilevato: {summary}",
        "settings_hint": (
            "Scegli modelli installati nel runtime locale. "
            "Riavvia localdive per applicare le modifiche."
        ),
        "settings_not_installed": (
            "Questo modello non è presente nel runtime selezionato. "
            "Installalo prima di usarlo."
        ),
        "settings_save": "Salva",
        "settings_cancel": "Annulla",
        "settings_test": "Testa modelli",
        "settings_test_hint": (
            "Verifica le scelte correnti senza modificare la configurazione salvata."
        ),
        "settings_check": "Salva e verifica",
        "settings_check_title": "Controllo rapido dei modelli",
        "settings_check_hint": (
            "Prova ogni modello locale una volta e mostra il tempo di risposta e la memoria. "
            "Non interagisce con il desktop."
        ),
        "settings_check_running": "Verifica dei modelli...",
        "settings_check_passed": "Tutti i modelli superati",
        "settings_check_failed": "Verifica dei modelli non riuscita",
        "settings_check_cancelled": "Verifica annullata",
        "settings_check_stop": "Ferma",
        "settings_saved": (
            "Impostazioni salvate. Riavvia localdive "
            "per applicare le modifiche ai modelli."
        ),
        "quit": "Esci",
        "unknown_error": "Errore sconosciuto",
    },
    "ja": {
        "mic": "マイク",
        "status_idle": "準備完了",
        "status_listening": "聞き取り中",
        "status_thinking": "考えています",
        "status_acting": "操作中",
        "status_paused": "一時停止",
        "status_speaking": "応答中",
        "status_error": "エラー",
        "takeover_paused": "一時停止中（操作できます）",
        "input_placeholder": "依頼を入力",
        "route_act": "操作",
        "route_answer": "回答",
        "route_ask": "質問",
        "route_show": "案内",
        "route_error": "エラー",
        "route_failed": "失敗",
        "history_you": "あなた",
        "show_bar": "バーを表示",
        "show_localdive": "localdive を表示",
        "mute_microphone": "マイクをミュート",
        "unmute_microphone": "マイクのミュートを解除",
        "action_accessible": "操作：{label}",
        "reply_accessible": "localdive の回答。最近のやり取りを開く",
        "session_state_accessible": "セッションの状態",
        "live_transcript_accessible": "ライブ文字起こし",
        "message_accessible": "localdive にメッセージ",
        "reply_voice": "音声回答",
        "voice_replies": "音声回答",
        "close": "閉じる",
        "close_localdive": "localdive を閉じる",
        "stop_task": "タスクを停止",
        "confirm_request_accessible": "確認リクエスト",
        "confirm_prompt_accessible": "確認メッセージ",
        "allow": "許可",
        "deny": "拒否",
        "start_at_login": "ログイン時に起動",
        "settings_models": "モデル設定",
        "settings_title": "設定",
        "settings_profile": "プロファイル",
        "settings_profile_desc": "PCのメモリ容量に合わせたモデル構成のプリセットです。",
        "settings_profile_tiny_desc": (
            "CPUおよび8 GB RAM向けの軽量構成。メモリ消費を最小限に抑えます。"
        ),
        "settings_profile_balanced_desc": (
            "日常的なデスクトップ作業に適した16 GB RAM向けのバランス構成。"
        ),
        "settings_profile_max_desc": (
            "最高精度向けの24 GB GPUまたは32 GB Apple Silicon向け大規模構成。"
        ),
        "settings_profile_hermes_desc": "Hermes言語モデルと専用の視覚・判断モデルの組み合わせ。",
        "settings_hardware_rec": "このPCへの推奨: {profile}",
        "settings_profile_too_large": (
            "{profile}はこのPCのメモリを超える可能性があります。推奨: {recommended}。"
        ),
        "settings_brain": "言語モデル",
        "settings_brain_desc": "会話、計画立案、ツール呼び出しの指示を担当します。",
        "settings_eyes": "画面・ゲームモデル",
        "settings_eyes_desc": "ボタンの位置特定や画面内容の読み取りを行う視覚モデルです。",
        "settings_decider": "操作決定モデル",
        "settings_decider_desc": (
            "適切な操作を素早く検証・選択します。メモリ節約のため言語モデルを共有できます。"
        ),
        "settings_decider_reuse": "言語モデルと同じ (メモリ節約)",
        "settings_adapter": "出力形式",
        "settings_adapter_desc": "画面モデルが使用する座標フォーマットです。",
        "settings_group_recommended_installed": "推奨 (インストール済み)",
        "settings_group_installed": "{runtime}にインストール済み",
        "settings_group_recommended_missing": "推奨 (未インストール)",
        "settings_detecting": "ローカルランタイムを検索中...",
        "settings_refresh": "更新",
        "settings_no_runtime": "ローカルランタイムが見つかりません",
        "settings_runtime_found": "検出済み: {summary}",
        "settings_hint": (
            "ローカルランタイムにインストール済みのモデルを選択してください。"
            "変更の適用にはlocaldiveの再起動が必要です。"
        ),
        "settings_not_installed": (
            "選択したランタイムにこのモデルはありません。"
            "使用前にインストールしてください。"
        ),
        "settings_save": "保存",
        "settings_cancel": "キャンセル",
        "settings_test": "モデルをテスト",
        "settings_test_hint": "保存済みの設定を変更せずに現在の選択をテストします。",
        "settings_check": "保存して確認",
        "settings_check_title": "モデルのクイックチェック",
        "settings_check_hint": (
            "各モデルをローカルで1回ずつ確認し、応答時間とメモリ使用量を表示します。"
            "デスクトップは操作しません。"
        ),
        "settings_check_running": "モデルを確認中...",
        "settings_check_passed": "すべてのモデルが正常です",
        "settings_check_failed": "モデルの確認に失敗しました",
        "settings_check_cancelled": "確認をキャンセルしました",
        "settings_check_stop": "停止",
        "settings_saved": (
            "設定を保存しました。モデルの変更を適用するには"
            "localdiveを再起動してください。"
        ),
        "quit": "終了",
        "unknown_error": "不明なエラー",
    },
    "ko": {
        "mic": "마이크",
        "status_idle": "준비됨",
        "status_listening": "듣는 중",
        "status_thinking": "생각하는 중",
        "status_acting": "작업 중",
        "status_paused": "일시 중지",
        "status_speaking": "말하는 중",
        "status_error": "오류",
        "takeover_paused": "일시 중지됨 (직접 제어 중)",
        "input_placeholder": "요청 입력",
        "route_act": "작업",
        "route_answer": "답변",
        "route_ask": "질문",
        "route_show": "안내",
        "route_error": "오류",
        "route_failed": "실패",
        "history_you": "사용자",
        "show_bar": "바 표시",
        "show_localdive": "localdive 표시",
        "mute_microphone": "마이크 음소거",
        "unmute_microphone": "마이크 음소거 해제",
        "action_accessible": "작업: {label}",
        "reply_accessible": "localdive 답변. 최근 대화 열기",
        "session_state_accessible": "세션 상태",
        "live_transcript_accessible": "실시간 받아쓰기",
        "message_accessible": "localdive에 메시지 보내기",
        "reply_voice": "음성 답변",
        "voice_replies": "음성 답변",
        "close": "닫기",
        "close_localdive": "localdive 닫기",
        "stop_task": "작업 중지",
        "confirm_request_accessible": "확인 요청",
        "confirm_prompt_accessible": "확인 메시지",
        "allow": "허용",
        "deny": "거부",
        "start_at_login": "로그인할 때 시작",
        "settings_models": "모델 설정",
        "settings_title": "설정",
        "settings_profile": "프로필",
        "settings_profile_desc": "컴퓨터 메모리에 맞춘 사전 모델 조합입니다.",
        "settings_profile_tiny_desc": "메모리 사용을 최소화하는 CPU 및 8 GB RAM용 경량 구성입니다.",
        "settings_profile_balanced_desc": (
            "일상적인 데스크톱 작업에 적합한 16 GB RAM 균형 구성입니다."
        ),
        "settings_profile_max_desc": (
            "최고 정확도를 위한 24 GB GPU 또는 32 GB Apple Silicon 대형 구성입니다."
        ),
        "settings_profile_hermes_desc": "전용 비전 및 결정 모델과 결합된 Hermes 언어 모델입니다.",
        "settings_hardware_rec": "이 컴퓨터 권장 프로필: {profile}",
        "settings_profile_too_large": (
            "{profile}은(는) 이 컴퓨터 메모리를 초과할 수 있습니다. 권장: {recommended}."
        ),
        "settings_brain": "언어 모델",
        "settings_brain_desc": "대화, 계획 수립 및 도구 지시를 처리합니다.",
        "settings_eyes": "화면 및 게임 모델",
        "settings_eyes_desc": "버튼 위치를 찾고 화면 내용을 읽는 비전 모델입니다.",
        "settings_decider": "동작 결정 모델",
        "settings_decider_desc": (
            "올바른 동작을 빠르게 검증하고 선택하며 메모리 절약을 위해 "
            "언어 모델을 공유할 수 있습니다."
        ),
        "settings_decider_reuse": "언어 모델과 동일 (메모리 절약)",
        "settings_adapter": "출력 형식",
        "settings_adapter_desc": "화면 모델이 사용하는 좌표 형식입니다.",
        "settings_group_recommended_installed": "추천 (설치됨)",
        "settings_group_installed": "{runtime}에 설치됨",
        "settings_group_recommended_missing": "추천 (미설치)",
        "settings_detecting": "로컬 런타임 검색 중...",
        "settings_refresh": "새로고침",
        "settings_no_runtime": "로컬 런타임이 감지되지 않음",
        "settings_runtime_found": "감지됨: {summary}",
        "settings_hint": (
            "로컬 런타임에 설치된 모델을 선택하세요. "
            "변경 사항을 적용하려면 localdive를 다시 시작하세요."
        ),
        "settings_not_installed": "선택한 런타임에 이 모델이 없습니다. 사용하기 전에 설치하세요.",
        "settings_save": "저장",
        "settings_cancel": "취소",
        "settings_test": "모델 테스트",
        "settings_test_hint": "저장된 구성을 변경하지 않고 현재 선택을 테스트합니다.",
        "settings_check": "저장 후 확인",
        "settings_check_title": "모델 빠른 확인",
        "settings_check_hint": (
            "각 모델을 로컬에서 한 번씩 확인하고 응답 시간과 메모리 사용량을 표시합니다. "
            "데스크톱은 조작하지 않습니다."
        ),
        "settings_check_running": "모델 확인 중...",
        "settings_check_passed": "모든 모델 통과",
        "settings_check_failed": "모델 확인 실패",
        "settings_check_cancelled": "확인 취소됨",
        "settings_check_stop": "중지",
        "settings_saved": (
            "설정을 저장했습니다. 모델 변경 사항을 적용하려면 "
            "localdive를 다시 시작하세요."
        ),
        "quit": "종료",
        "unknown_error": "알 수 없는 오류",
    },
    "pt-BR": {
        "mic": "Microfone",
        "status_idle": "Pronto",
        "status_listening": "Ouvindo",
        "status_thinking": "Pensando",
        "status_acting": "Executando",
        "status_paused": "Pausado",
        "status_speaking": "Falando",
        "status_error": "Erro",
        "takeover_paused": "Pausado (você está no controle)",
        "input_placeholder": "Digite uma solicitação",
        "route_act": "Ação",
        "route_answer": "Resposta",
        "route_ask": "Pergunta",
        "route_show": "Orientação",
        "route_error": "Erro",
        "route_failed": "Falhou",
        "history_you": "Você",
        "show_bar": "Mostrar barra",
        "show_localdive": "Mostrar localdive",
        "mute_microphone": "Desativar microfone",
        "unmute_microphone": "Ativar microfone",
        "action_accessible": "Ação: {label}",
        "reply_accessible": "Resposta do localdive. Abrir conversas recentes",
        "session_state_accessible": "Estado da sessão",
        "live_transcript_accessible": "Transcrição ao vivo",
        "message_accessible": "Enviar mensagem ao localdive",
        "reply_voice": "Resposta por voz",
        "voice_replies": "Respostas por voz",
        "close": "Fechar",
        "close_localdive": "Fechar localdive",
        "stop_task": "Parar tarefa",
        "confirm_request_accessible": "Solicitação de confirmação",
        "confirm_prompt_accessible": "Mensagem de confirmação",
        "allow": "Permitir",
        "deny": "Negar",
        "start_at_login": "Iniciar ao entrar",
        "settings_models": "Configurações de modelos",
        "settings_title": "Configurações",
        "settings_profile": "Perfil",
        "settings_profile_desc": (
            "Combinações predefinidas de modelos dimensionadas para a memória do computador."
        ),
        "settings_profile_tiny_desc": (
            "Configuração leve para CPU e 8 GB de RAM com uso mínimo de memória."
        ),
        "settings_profile_balanced_desc": (
            "Configuração equilibrada de 16 GB de RAM para tarefas diárias."
        ),
        "settings_profile_max_desc": (
            "Configuração grande para GPU de 24 GB ou Apple Silicon de 32 GB para máxima precisão."
        ),
        "settings_profile_hermes_desc": (
            "Modelo de linguagem Hermes combinado com modelos dedicados de visão e decisão."
        ),
        "settings_hardware_rec": "Recomendado para este computador: {profile}",
        "settings_profile_too_large": (
            "{profile} pode exceder a memória deste computador. Recomendado: {recommended}."
        ),
        "settings_brain": "Modelo de linguagem",
        "settings_brain_desc": "Cuida de conversa, planejamento e instruções de ferramentas.",
        "settings_eyes": "Modelo de tela e jogos",
        "settings_eyes_desc": "Modelo de visão que localiza botões e lê o conteúdo da tela.",
        "settings_decider": "Modelo de decisão de ações",
        "settings_decider_desc": (
            "Avaliador rápido que verifica e escolhe a ação certa; "
            "pode reutilizar o modelo de linguagem para economizar memória."
        ),
        "settings_decider_reuse": "Mesmo que o modelo de linguagem (economiza memória)",
        "settings_adapter": "Formato de saída",
        "settings_adapter_desc": "Formato de coordenadas esperado pelo modelo de tela.",
        "settings_group_recommended_installed": "Recomendados (instalados)",
        "settings_group_installed": "Instalados em {runtime}",
        "settings_group_recommended_missing": "Recomendados (não instalados)",
        "settings_detecting": "Procurando runtimes locais...",
        "settings_refresh": "Atualizar",
        "settings_no_runtime": "Nenhum runtime local detectado",
        "settings_runtime_found": "Detectado: {summary}",
        "settings_hint": (
            "Escolha modelos instalados no runtime local. "
            "Reinicie o localdive para aplicar as alterações."
        ),
        "settings_not_installed": (
            "Este modelo não está listado no runtime selecionado. "
            "Instale-o antes de usar."
        ),
        "settings_save": "Salvar",
        "settings_cancel": "Cancelar",
        "settings_test": "Testar modelos",
        "settings_test_hint": (
            "Testa suas escolhas atuais sem alterar a configuração salva."
        ),
        "settings_check": "Salvar e verificar",
        "settings_check_title": "Verificação rápida dos modelos",
        "settings_check_hint": (
            "Testa cada modelo local uma vez e informa o tempo de resposta e a memória. "
            "Não interage com a área de trabalho."
        ),
        "settings_check_running": "Verificando modelos...",
        "settings_check_passed": "Todos os modelos passaram",
        "settings_check_failed": "Falha na verificação dos modelos",
        "settings_check_cancelled": "Verificação cancelada",
        "settings_check_stop": "Parar",
        "settings_saved": (
            "Configurações salvas. Reinicie o localdive "
            "para aplicar as alterações de modelo."
        ),
        "quit": "Sair",
        "unknown_error": "Erro desconhecido",
    },
    "sw": {
        "mic": "Maikrofoni",
        "status_idle": "Tayari",
        "status_listening": "Inasikiliza",
        "status_thinking": "Inafikiria",
        "status_acting": "Inatekeleza",
        "status_paused": "Imesimama",
        "status_speaking": "Inazungumza",
        "status_error": "Hitilafu",
        "takeover_paused": "Imesimama (una udhibiti)",
        "input_placeholder": "Andika ombi",
        "route_act": "Kitendo",
        "route_answer": "Jibu",
        "route_ask": "Swali",
        "route_show": "Mwongozo",
        "route_error": "Hitilafu",
        "route_failed": "Imeshindwa",
        "history_you": "Wewe",
        "show_bar": "Onyesha upau",
        "show_localdive": "Onyesha localdive",
        "mute_microphone": "Nyamazisha maikrofoni",
        "unmute_microphone": "Washa sauti ya maikrofoni",
        "action_accessible": "Kitendo: {label}",
        "reply_accessible": "Jibu la localdive. Fungua mazungumzo ya hivi karibuni",
        "session_state_accessible": "Hali ya kipindi",
        "live_transcript_accessible": "Nakala ya moja kwa moja",
        "message_accessible": "Tuma ujumbe kwa localdive",
        "reply_voice": "Jibu la sauti",
        "voice_replies": "Majibu ya sauti",
        "close": "Funga",
        "close_localdive": "Funga localdive",
        "stop_task": "Simamisha kazi",
        "confirm_request_accessible": "Ombi la uthibitisho",
        "confirm_prompt_accessible": "Ujumbe wa uthibitisho",
        "allow": "Ruhusu",
        "deny": "Kataa",
        "start_at_login": "Anza unapoingia",
        "settings_models": "Mipangilio ya modeli",
        "settings_title": "Mipangilio",
        "settings_profile": "Wasifu",
        "settings_profile_desc": (
            "Michanganyiko ya modeli iliyopangwa kulingana na kumbukumbu ya kompyuta yako."
        ),
        "settings_profile_tiny_desc": (
            "Mpangilio mwepesi wa CPU na RAM ya 8 GB unaotumia kumbukumbu ndogo."
        ),
        "settings_profile_balanced_desc": (
            "Mpangilio wenye uwiano wa RAM ya 16 GB kwa kazi za kila siku."
        ),
        "settings_profile_max_desc": (
            "Mpangilio mkubwa wa GPU ya 24 GB au Apple Silicon ya 32 GB kwa usahihi wa juu."
        ),
        "settings_profile_hermes_desc": (
            "Modeli ya lugha ya Hermes pamoja na modeli maalum za kuona na maamuzi."
        ),
        "settings_hardware_rec": "Inayopendekezwa kwa kompyuta hii: {profile}",
        "settings_profile_too_large": (
            "{profile} inaweza kuzidi kumbukumbu ya kompyuta hii. Pendekezo: {recommended}."
        ),
        "settings_brain": "Modeli ya lugha",
        "settings_brain_desc": "Hushughulikia mazungumzo, mipango na maagizo ya zana.",
        "settings_eyes": "Modeli ya skrini na michezo",
        "settings_eyes_desc": "Modeli ya maono inayopata vitufe na kusoma yaliyomo skrinini.",
        "settings_decider": "Modeli ya maamuzi ya vitendo",
        "settings_decider_desc": (
            "Mkadiriaji wa haraka anayethibitisha na kuchagua kitendo sahihi; "
            "anaweza kutumia tena modeli ya lugha kuokoa kumbukumbu."
        ),
        "settings_decider_reuse": "Sawa na modeli ya lugha (huokoa kumbukumbu)",
        "settings_adapter": "Muundo wa matokeo",
        "settings_adapter_desc": "Muundo wa majira unaotarajiwa na modeli ya skrini.",
        "settings_group_recommended_installed": "Zinazopendekezwa (zimesakinishwa)",
        "settings_group_installed": "Zimesakinishwa kwenye {runtime}",
        "settings_group_recommended_missing": "Zinazopendekezwa (hazijasakinishwa)",
        "settings_detecting": "Inatafuta runtime za ndani...",
        "settings_refresh": "Onyesha upya",
        "settings_no_runtime": "Hakuna runtime ya ndani iliyogunduliwa",
        "settings_runtime_found": "Imegunduliwa: {summary}",
        "settings_hint": (
            "Chagua modeli zilizosakinishwa kwenye runtime yako ya ndani. "
            "Anzisha upya localdive ili kutumia mabadiliko."
        ),
        "settings_not_installed": (
            "Modeli hii haijaorodheshwa kwenye runtime iliyochaguliwa. "
            "Isakinishe kabla ya kuitumia."
        ),
        "settings_save": "Hifadhi",
        "settings_cancel": "Ghairi",
        "settings_test": "Jaribu modeli",
        "settings_test_hint": (
            "Hujaribu chaguo zako za sasa bila kubadilisha mipangilio iliyohifadhiwa."
        ),
        "settings_check": "Hifadhi na kagua",
        "settings_check_title": "Ukaguzi wa haraka wa modeli",
        "settings_check_hint": (
            "Hukagua kila modeli ya ndani mara moja na kuonyesha muda wa kujibu na kumbukumbu. "
            "Haiingiliani na eneo-kazi."
        ),
        "settings_check_running": "Inakagua modeli...",
        "settings_check_passed": "Modeli zote zimefaulu",
        "settings_check_failed": "Ukaguzi wa modeli umeshindwa",
        "settings_check_cancelled": "Ukaguzi umeghairiwa",
        "settings_check_stop": "Simamisha",
        "settings_saved": (
            "Mipangilio imehifadhiwa. Anzisha upya localdive "
            "ili kutumia mabadiliko ya modeli."
        ),
        "quit": "Ondoka",
        "unknown_error": "Hitilafu isiyojulikana",
    },
    "tr": {
        "mic": "Mikrofon",
        "status_idle": "Hazır",
        "status_listening": "Dinliyor",
        "status_thinking": "Düşünüyor",
        "status_acting": "Uyguluyor",
        "status_paused": "Duraklatıldı",
        "status_speaking": "Konuşuyor",
        "status_error": "Hata",
        "takeover_paused": "Duraklatıldı (kontrol sizde)",
        "input_placeholder": "Bir istek yazın",
        "route_act": "Eylem",
        "route_answer": "Yanıt",
        "route_ask": "Soru",
        "route_show": "Yönlendirme",
        "route_error": "Hata",
        "route_failed": "Başarısız",
        "history_you": "Siz",
        "show_bar": "Çubuğu göster",
        "show_localdive": "localdive'ı göster",
        "mute_microphone": "Mikrofonu sessize al",
        "unmute_microphone": "Mikrofonun sesini aç",
        "action_accessible": "Eylem: {label}",
        "reply_accessible": "localdive yanıtı. Son konuşmaları açın",
        "session_state_accessible": "Oturum durumu",
        "live_transcript_accessible": "Canlı döküm",
        "message_accessible": "localdive'a mesaj yazın",
        "reply_voice": "Sesli yanıt",
        "voice_replies": "Sesli yanıtlar",
        "close": "Kapat",
        "close_localdive": "localdive'ı kapat",
        "stop_task": "Görevi durdur",
        "confirm_request_accessible": "Onay isteği",
        "confirm_prompt_accessible": "Onay sorusu",
        "allow": "İzin ver",
        "deny": "Reddet",
        "start_at_login": "Oturum açılışında başlat",
        "settings_models": "Model ayarları",
        "settings_title": "Ayarlar",
        "settings_profile": "Profil",
        "settings_profile_desc": (
            "Bilgisayarınızın belleğine göre boyutlandırılmış hazır model kombinasyonları."
        ),
        "settings_profile_tiny_desc": (
            "En düşük bellek kullanımı için hafif CPU ve 8 GB RAM kurulumu."
        ),
        "settings_profile_balanced_desc": (
            "Günlük masaüstü görevleri için dengeli 16 GB RAM kurulumu."
        ),
        "settings_profile_max_desc": (
            "En yüksek doğruluk için 24 GB GPU veya 32 GB Apple Silicon kurulumu."
        ),
        "settings_profile_hermes_desc": (
            "Özel görüntü ve karar modelleriyle eşleştirilmiş Hermes dil modeli."
        ),
        "settings_hardware_rec": "Bu bilgisayar için önerilen: {profile}",
        "settings_profile_too_large": (
            "{profile} bu bilgisayarın belleğini aşabilir. Önerilen: {recommended}."
        ),
        "settings_brain": "Dil modeli",
        "settings_brain_desc": "Sohbet, planlama ve araç talimatlarını yönetir.",
        "settings_eyes": "Ekran ve oyun modeli",
        "settings_eyes_desc": "Düğmeleri bulan ve ekran içeriğini okuyan görüntü modeli.",
        "settings_decider": "Eylem karar modeli",
        "settings_decider_desc": (
            "Doğru eylemi hızlıca doğrulayıp seçer; bellek tasarrufu için "
            "dil modelini yeniden kullanabilir."
        ),
        "settings_decider_reuse": "Dil modeli ile aynı (bellek tasarrufu)",
        "settings_adapter": "Çıktı biçimi",
        "settings_adapter_desc": "Ekran modelinin beklediği koordinat biçimi.",
        "settings_group_recommended_installed": "Önerilen (kurulu)",
        "settings_group_installed": "{runtime} içinde kurulu",
        "settings_group_recommended_missing": "Önerilen (kurulu değil)",
        "settings_detecting": "Yerel çalışma ortamları taranıyor...",
        "settings_refresh": "Yenile",
        "settings_no_runtime": "Yerel çalışma ortamı bulunamadı",
        "settings_runtime_found": "Algılandı: {summary}",
        "settings_hint": (
            "Yerel çalışma ortamınızda kurulu modelleri seçin. "
            "Değişiklikleri uygulamak için localdive'ı yeniden başlatın."
        ),
        "settings_not_installed": (
            "Bu model seçili çalışma ortamında bulunamadı. "
            "Kullanmadan önce yükleyin."
        ),
        "settings_save": "Kaydet",
        "settings_cancel": "İptal",
        "settings_test": "Modelleri test et",
        "settings_test_hint": (
            "Kayıtlı yapılandırmanızı değiştirmeden mevcut seçiminizi test eder."
        ),
        "settings_check": "Kaydet ve kontrol et",
        "settings_check_title": "Hızlı model kontrolü",
        "settings_check_hint": (
            "Her modeli yerel olarak bir kez test eder; yanıt süresini ve "
            "bellek kullanımını gösterir. "
            "Masaüstünde işlem yapmaz."
        ),
        "settings_check_running": "Modeller kontrol ediliyor...",
        "settings_check_passed": "Tüm modeller başarılı",
        "settings_check_failed": "Model kontrolü başarısız",
        "settings_check_cancelled": "Kontrol iptal edildi",
        "settings_check_stop": "Durdur",
        "settings_saved": (
            "Ayarlar kaydedildi. Model değişikliklerini uygulamak için "
            "localdive'ı yeniden başlatın."
        ),
        "quit": "Çıkış",
        "unknown_error": "Bilinmeyen hata",
    },
    "zh-CN": {
        "mic": "麦克风",
        "status_idle": "就绪",
        "status_listening": "正在聆听",
        "status_thinking": "正在思考",
        "status_acting": "正在操作",
        "status_paused": "已暂停",
        "status_speaking": "正在回复",
        "status_error": "错误",
        "takeover_paused": "已暂停（由你控制）",
        "input_placeholder": "输入请求",
        "route_act": "操作",
        "route_answer": "回答",
        "route_ask": "提问",
        "route_show": "指引",
        "route_error": "错误",
        "route_failed": "失败",
        "history_you": "你",
        "show_bar": "显示栏",
        "show_localdive": "显示 localdive",
        "mute_microphone": "麦克风静音",
        "unmute_microphone": "取消麦克风静音",
        "action_accessible": "操作：{label}",
        "reply_accessible": "localdive 回复。打开最近的对话",
        "session_state_accessible": "会话状态",
        "live_transcript_accessible": "实时转写",
        "message_accessible": "给 localdive 发消息",
        "reply_voice": "语音回复",
        "voice_replies": "语音回复",
        "close": "关闭",
        "close_localdive": "关闭 localdive",
        "stop_task": "停止任务",
        "confirm_request_accessible": "确认请求",
        "confirm_prompt_accessible": "确认提示",
        "allow": "允许",
        "deny": "拒绝",
        "start_at_login": "登录时启动",
        "settings_models": "模型设置",
        "settings_title": "设置",
        "settings_profile": "配置",
        "settings_profile_desc": "根据电脑内存容量预设的模型组合。",
        "settings_profile_tiny_desc": "适用于 CPU 和 8 GB 内存的轻量配置，尽量减少内存占用。",
        "settings_profile_balanced_desc": "适用于 16 GB 内存日常桌面任务的均衡配置。",
        "settings_profile_max_desc": (
            "适用于 24 GB 显存 GPU 或 32 GB Apple Silicon 的高精度大型配置。"
        ),
        "settings_profile_hermes_desc": "Hermes 语言模型搭配专用视觉与决策模型。",
        "settings_hardware_rec": "推荐此电脑使用：{profile}",
        "settings_profile_too_large": "{profile} 可能超出此电脑内存。推荐：{recommended}。",
        "settings_brain": "语言模型",
        "settings_brain_desc": "负责对话、任务规划与工具调用指令。",
        "settings_eyes": "屏幕和游戏模型",
        "settings_eyes_desc": "用于定位按钮并读取屏幕内容的视觉模型。",
        "settings_decider": "操作决策模型",
        "settings_decider_desc": "快速验证并选择正确操作，可复用语言模型以节省内存。",
        "settings_decider_reuse": "与语言模型相同（节省内存）",
        "settings_adapter": "输出格式",
        "settings_adapter_desc": "屏幕模型所需的坐标输出格式。",
        "settings_group_recommended_installed": "推荐（已安装）",
        "settings_group_installed": "{runtime} 中已安装",
        "settings_group_recommended_missing": "推荐（未安装）",
        "settings_detecting": "正在扫描本地运行环境...",
        "settings_refresh": "刷新",
        "settings_no_runtime": "未检测到本地运行环境",
        "settings_runtime_found": "已检测到：{summary}",
        "settings_hint": "请选择本地运行环境中已安装的模型。重启 localdive 后应用更改。",
        "settings_not_installed": "所选运行环境中未列出此模型。请先安装再使用。",
        "settings_save": "保存",
        "settings_cancel": "取消",
        "settings_test": "测试模型",
        "settings_test_hint": "在不更改已保存配置的情况下测试当前所选模型。",
        "settings_check": "保存并检查",
        "settings_check_title": "模型快速检查",
        "settings_check_hint": "每个模型在本地测试一次，并显示响应时间和内存使用情况。不操作桌面。",
        "settings_check_running": "正在检查模型...",
        "settings_check_passed": "所有模型均已通过",
        "settings_check_failed": "模型检查失败",
        "settings_check_cancelled": "检查已取消",
        "settings_check_stop": "停止",
        "settings_saved": "设置已保存。重启 localdive 后应用模型更改。",
        "quit": "退出",
        "unknown_error": "未知错误",
    },
}

SUPPORTED_LOCALES = tuple(UI_STRINGS)
STRING_KEYS = frozenset(UI_STRINGS[DEFAULT_LOCALE])
MIC_LABELS = {locale: values["mic"] for locale, values in UI_STRINGS.items()}


# Bare language codes (as set by the `language` config key) for languages the
# overlay ships only in one regional variant. Only the bare code maps here:
# other regions such as pt_PT or zh_TW keep falling back to English.
_BARE_LANGUAGE_LOCALES = {"pt": "pt-BR", "zh": "zh-CN"}


def resolve_locale(locale: str) -> str:
    """Map an OS locale name to one of the overlay's shipped locales."""
    normalized = str(locale).split(".", 1)[0].split("@", 1)[0].replace("_", "-")
    exact = {code.casefold(): code for code in SUPPORTED_LOCALES}
    if normalized.casefold() in exact:
        return exact[normalized.casefold()]
    if normalized.casefold() in _BARE_LANGUAGE_LOCALES:
        return _BARE_LANGUAGE_LOCALES[normalized.casefold()]
    language = normalized.split("-", 1)[0].casefold()
    return exact.get(language, DEFAULT_LOCALE)


def system_locale() -> str:
    """Resolve the locale Qt selected from the current operating system environment."""
    return resolve_locale(QLocale.system().name())


def layout_direction(locale: str) -> Qt.LayoutDirection:
    """Return the reading direction for one resolved overlay locale."""
    return QLocale(resolve_locale(locale)).textDirection()


def text(locale: str, key: str) -> str:
    """Return one localized overlay string."""
    return UI_STRINGS[resolve_locale(locale)][key]


def format_text(locale: str, key: str, **values: str) -> str:
    """Return one localized overlay string with named placeholders filled."""
    return text(locale, key).format(**values)


def mic_label(locale: str) -> str:
    """Return the mic chip label for a locale name."""
    return text(locale, "mic")
