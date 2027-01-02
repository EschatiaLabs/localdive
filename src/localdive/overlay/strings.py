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
        "settings_profile_balanced_desc": ("Balanced 16 GB RAM setup for everyday desktop tasks."),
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
        "settings_group_favorites": "Favorites",
        "settings_favorite_add": "Pin model to favorites",
        "settings_favorite_remove": "Remove model from favorites",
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
            "This model is not listed by the selected runtime. Install it there before use."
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
        "settings_tab_models": "Models",
        "settings_tab_audio": "Audio & Microphone",
        "audio_section_devices": "Devices and Microphone Test",
        "audio_section_processing": "Listening and Signal Processing",
        "audio_input_device": "Microphone (input)",
        "audio_input_device_desc": (
            "Choose which microphone localdive listens to. "
            "System default follows your operating system."
        ),
        "audio_output_device": "Speaker (output)",
        "audio_output_device_desc": (
            "Choose which speaker plays spoken replies. "
            "System default follows your operating system."
        ),
        "audio_system_default": "System default",
        "audio_refresh_devices": "Refresh devices",
        "audio_devices_unavailable": "Audio devices could not be listed; using system default.",
        "audio_mic_test": "Test microphone",
        "audio_mic_test_stop": "Stop test",
        "audio_mic_level": "Input level",
        "audio_mic_test_idle": "Click Test microphone and speak to check input level.",
        "audio_mic_test_running": "Listening... Speak into your microphone.",
        "audio_mic_test_signal": "Signal detected",
        "audio_mic_test_no_signal": "No signal (check microphone or volume)",
        "audio_mic_test_error": "Microphone test failed: {reason}",
        "audio_vad_idle": "Quiet",
        "audio_vad_speech": "Speech detected",
        "audio_listen_mode": "Listen mode",
        "audio_listen_mode_desc": (
            "Always listens continuously, push to talk listens while holding the shortcut, "
            "and off disables microphone input."
        ),
        "audio_listen_always": "Always listening",
        "audio_listen_ptt": "Push to talk",
        "audio_listen_off": "Off",
        "audio_barge_in": "Barge-in",
        "audio_barge_in_desc": (
            "Controls whether speaking interrupts spoken replies: auto filters speaker echo, "
            "always interrupts at once, and off waits until replies finish."
        ),
        "audio_barge_in_auto": "Auto (recommended)",
        "audio_barge_in_always": "Always",
        "audio_barge_in_off": "Off",
        "audio_reply_voice": "Spoken replies",
        "audio_reply_voice_desc": "Read replies aloud with the configured speech voice.",
        "audio_agc": "Automatic Gain Control (AGC)",
        "audio_agc_desc": "Automatically boosts quiet voices while keeping background silence low.",
        "audio_input_gain": "Input gain (dB)",
        "audio_input_gain_desc": (
            "Manual microphone gain from -12 dB to +24 dB applied before speech detection."
        ),
        "audio_vad_threshold": "Voice sensitivity (VAD threshold)",
        "audio_vad_threshold_desc": (
            "Lower values are more sensitive to quiet speech; "
            "higher values reduce false triggers from background noise."
        ),
        "audio_aec": "Echo cancellation (AEC)",
        "audio_aec_desc": (
            "Removes localdive's spoken replies from the microphone signal "
            "so playback does not re-trigger listening."
        ),
        "audio_speaker_test": "Test speaker",
        "audio_speaker_test_running": "Playing test tone...",
        "audio_speaker_test_done": "Test tone finished.",
        "audio_speaker_test_error": "Speaker test failed: {reason}",
        "audio_language": "Language",
        "audio_language_desc": (
            "Interface, speech recognition, and reply voice language. System default uses "
            "English voice models."
        ),
        "audio_wake_word": "Wake word",
        "audio_wake_word_placeholder": "e.g. hey computer (empty = off)",
        "audio_wake_word_desc": (
            "Optional phrase required before listening in Always mode. Leave empty to disable."
        ),
        "audio_ptt_hotkey": "Push-to-talk key",
        "audio_ptt_hotkey_desc": (
            "Hold this shortcut or single key (such as f13 for a foot pedal) to talk."
        ),
        "audio_ptt_record": "Record key",
        "audio_ptt_recording": "Press a key...",
        "audio_ptt_invalid": "Invalid shortcut. Example: ctrl+alt+space or f13.",
        "settings_api_section": "API & provider endpoints",
        "settings_api_provider": "Provider",
        "settings_api_provider_local": "Local runtime (default)",
        "settings_api_provider_custom": "Custom OpenAI-compatible API",
        "settings_api_base_url": "API base URL",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API key environment variable",
        "settings_api_key_env_placeholder": "e.g. OLLAMA_API_KEY or HF_TOKEN",
        "settings_api_key_env_desc": (
            "Stores only the environment variable name in config.toml, never the secret key."
        ),
        "settings_api_key_set": "Environment variable is set",
        "settings_api_key_missing": "Environment variable is not set",
        "settings_trace_opening": "Opening Trace Engine…",
        "settings_trace_code": (
            "Code: {code}. Check that Trace Engine shows the same code, then approve it there."
        ),
        "settings_trace_connected": "Connected to Trace Engine",
        "settings_trace_missing": (
            "Trace Engine is not running. Install it from {url}, open it, then try again."
        ),
        "settings_trace_denied": "The request was denied in Trace Engine.",
        "settings_trace_failed": "Trace Engine did not connect. Try again.",
        "settings_api_key_literal_warning": (
            "Enter an environment variable name (e.g. OPENAI_API_KEY), not the secret value itself."
        ),
        "settings_api_remote_warning": (
            "Remote endpoint: screenshots and text will be sent to {host}."
        ),
        "settings_saved_restart_prompt": "Settings saved. Restart localdive now to apply changes?",
        "settings_restart_now": "Restart now",
        "settings_restart_later": "Later",
        "settings_tab_general": "General",
        "settings_profile_tooltip": (
            "Profiles bundle matching language, vision, and decision models for your RAM/VRAM "
            "(tiny: 8 GB, balanced: 16 GB, max: 24 GB+ GPU, plus lmstudio-* and mlx-* presets)."
        ),
        "settings_brain_tooltip": (
            "Language model (Brain): writes spoken or typed replies, generates text to type, "
            "and plans multi-step tasks. A vision-capable model can also be reused as the "
            "decider."
        ),
        "settings_eyes_tooltip": (
            "Screen & game model (Eyes): finds buttons and screen coordinates when OS "
            "accessibility cannot expose them. Use Deixis with the deixis adapter, Holo with "
            "holo, or general vision models with generic-json."
        ),
        "settings_adapter_tooltip": (
            "Coordinate format expected by the screen model: deixis for Deixis models, holo for "
            "Holo models, or generic-json for general vision LLMs."
        ),
        "settings_decider_tooltip": (
            "Decision model (Decider): scores labeled action options in one forward pass via "
            "logprobs. Keeping 'Same as language model' saves memory; calibrated models such as "
            "deem-4b (EN), karar-4b (TR), or waehler-4b (DE) refine confidence scores."
        ),
        "general_section_language": "Language and Preferences",
        "general_instructions": "Custom instructions",
        "general_instructions_placeholder": "e.g. Reply briefly in German.",
        "general_instructions_desc": "Optional preferences added to every plan and reply.",
        "general_task_history": "Remember recent tasks (local only)",
        "general_task_history_desc": (
            "Saves a one-line summary per finished task and passes the last three as local context."
        ),
        "general_section_behavior": "Desktop Control and Safety",
        "general_takeover": "Pause automatically on mouse movement",
        "general_takeover_desc": (
            "Pauses the running task when you move the mouse and resumes once you stop moving."
        ),
        "general_confidence": "Action confidence threshold",
        "general_confidence_desc": (
            "Acts automatically at or above this probability; asks for clarification below it."
        ),
        "general_cursor_speed": "Cursor glide time (s)",
        "general_cursor_speed_desc": (
            "Seconds the mouse pointer takes to move to a target (0 moves instantly)."
        ),
        "general_max_steps": "Max steps per task",
        "general_max_actions": "Max actions per task (0 = unlimited)",
        "general_dry_run": "Dry run (plan without clicking or typing)",
        "general_dry_run_desc": "Plans actions without sending real mouse or keyboard input.",
        "general_allow_risky": "Skip confirmation for risky actions",
        "general_allow_risky_desc": (
            "Allows sensitive or destructive actions without asking first. Use with caution."
        ),
        "general_textbox_hotkey": "Show bar shortcut",
        "general_textbox_hotkey_desc": (
            "Global shortcut to bring the floating bar forward and focus the text input."
        ),
        "quit": "Quit",
        "model_downloading": "Downloading {model}…",
        "model_downloading_pct": "Downloading {model} ({percent}%)…",
        "model_unpacking": "Unpacking {model}…",
        "model_loading": "Loading {model}…",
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
            "إعداد كبير لبطاقة رسوميات 24 غيغابايت أو Apple Silicon بذاكرة 32 غيغابايت لأعلى دقة."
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
        "settings_group_favorites": "المفضلة",
        "settings_favorite_add": "تثبيت النموذج في المفضلة",
        "settings_favorite_remove": "إزالة النموذج من المفضلة",
        "settings_group_recommended_installed": "موصى به (مثبّت)",
        "settings_group_installed": "مثبّت في {runtime}",
        "settings_group_recommended_missing": "موصى به (غير مثبّت)",
        "settings_detecting": "جارٍ البحث عن بيئات التشغيل المحلية...",
        "settings_refresh": "تحديث",
        "settings_no_runtime": "لم يتم العثور على بيئة تشغيل محلية",
        "settings_runtime_found": "تم العثور على: {summary}",
        "settings_hint": (
            "اختر نماذج مثبّتة في بيئة التشغيل المحلية. أعد تشغيل localdive لتطبيق التغييرات."
        ),
        "settings_not_installed": (
            "هذا النموذج غير موجود في قائمة بيئة التشغيل المحددة. ثبّته قبل الاستخدام."
        ),
        "settings_save": "حفظ",
        "settings_cancel": "إلغاء",
        "settings_test": "اختبار النماذج",
        "settings_test_hint": "يختبر اختياراتك الحالية دون تغيير الإعدادات المحفوظة.",
        "settings_check": "حفظ وفحص",
        "settings_check_title": "فحص سريع للنماذج",
        "settings_check_hint": (
            "يفحص كل نموذج محليًا مرة واحدة ويعرض زمن الاستجابة والذاكرة. لا يتفاعل مع سطح المكتب."
        ),
        "settings_check_running": "جارٍ فحص النماذج...",
        "settings_check_passed": "نجحت جميع النماذج",
        "settings_check_failed": "فشل فحص النماذج",
        "settings_check_cancelled": "تم إلغاء الفحص",
        "settings_check_stop": "إيقاف",
        "settings_saved": "تم حفظ الإعدادات. أعد تشغيل localdive لتطبيق تغييرات النماذج.",
        "settings_tab_models": "النماذج",
        "settings_tab_audio": "الصوت والميكروفون",
        "audio_section_devices": "الأجهزة واختبار الميكروفون",
        "audio_section_processing": "الاستماع ومعالجة الإشارة",
        "audio_input_device": "الميكروفون (الإدخال)",
        "audio_input_device_desc": (
            "اختر الميكروفون الذي يستمع إليه localdive. يتبع الافتراضي للنظام إعدادات نظام التشغيل."
        ),
        "audio_output_device": "مكبر الصوت (الإخراج)",
        "audio_output_device_desc": (
            "اختر مكبر الصوت لتشغيل الردود الصوتية. يتبع الافتراضي للنظام إعدادات نظام التشغيل."
        ),
        "audio_system_default": "افتراضي النظام",
        "audio_refresh_devices": "تحديث الأجهزة",
        "audio_devices_unavailable": "تعذر سرد أجهزة الصوت؛ يتم استخدام افتراضي النظام.",
        "audio_mic_test": "اختبار الميكروفون",
        "audio_mic_test_stop": "إيقاف الاختبار",
        "audio_mic_level": "مستوى الإدخال",
        "audio_mic_test_idle": "انقر على اختبار الميكروفون وتحدث للتحقق من مستوى الإدخال.",
        "audio_mic_test_running": "جارٍ الاستماع... تحدث في الميكروفون.",
        "audio_mic_test_signal": "تم اكتشاف إشارة",
        "audio_mic_test_no_signal": "لا توجد إشارة (تحقق من الميكروفون أو مستوى الصوت)",
        "audio_mic_test_error": "فشل اختبار الميكروفون: {reason}",
        "audio_vad_idle": "هادئ",
        "audio_vad_speech": "تم اكتشاف كلام",
        "audio_listen_mode": "وضع الاستماع",
        "audio_listen_mode_desc": (
            "الاستماع الدائم يعمل باستمرار، والضغط للتحدث يستمع أثناء الضغط على الاختصار، "
            "وإيقاف يعطّل إدخال الميكروفون."
        ),
        "audio_listen_always": "استماع دائم",
        "audio_listen_ptt": "اضغط للتحدث",
        "audio_listen_off": "إيقاف",
        "audio_barge_in": "المقاطعة أثناء الرد",
        "audio_barge_in_desc": (
            "يحدد ما إذا كان الكلام يقاطع الردود الصوتية: تلقائي يصفّي الصدى، "
            "دائمًا يقاطع فورًا، وإيقاف ينتظر انتهاء الرد."
        ),
        "audio_barge_in_auto": "تلقائي (موصى به)",
        "audio_barge_in_always": "دائمًا",
        "audio_barge_in_off": "إيقاف",
        "audio_reply_voice": "الردود الصوتية",
        "audio_reply_voice_desc": "قراءة الردود بصوت مسموع باستخدام محرك النطق المحدد.",
        "audio_agc": "التحكم التلقائي في الكسب (AGC)",
        "audio_agc_desc": "يعزز الأصوات الهادئة تلقائيًا مع إبقاء صمت الخلفية منخفضًا.",
        "audio_input_gain": "كسب الإدخال (dB)",
        "audio_input_gain_desc": "تضخيم يدوي للميكروفون من -12 dB إلى +24 dB قبل اكتشاف الكلام.",
        "audio_vad_threshold": "حساسية الصوت (عتبة VAD)",
        "audio_vad_threshold_desc": (
            "القيم الأقل أكثر حساسية للصوت الهادئ؛ والقيم الأعلى تقلل التشغيل الخاطئ بسبب الضوضاء."
        ),
        "audio_aec": "إلغاء الصدى (AEC)",
        "audio_aec_desc": (
            "يزيل ردود localdive الصوتية من إشارة الميكروفون حتى لا تعيد تشغيل الاستماع."
        ),
        "audio_speaker_test": "اختبار السماعة",
        "audio_speaker_test_running": "جارٍ تشغيل نغمة الاختبار...",
        "audio_speaker_test_done": "انتهت نغمة الاختبار.",
        "audio_speaker_test_error": "فشل اختبار السماعة: {reason}",
        "audio_language": "اللغة",
        "audio_language_desc": (
            "لغة الواجهة والتعرف على الكلام والرد الصوتي. افتراضي النظام يستخدم نماذج الصوت "
            "الإنجليزية."
        ),
        "audio_wake_word": "كلمة التنبيه",
        "audio_wake_word_placeholder": "مثال: hey computer (فارغ = إيقاف)",
        "audio_wake_word_desc": (
            "عبارة اختيارية مطلوبة قبل الاستماع في الوضع الدائم. اتركها فارغة للتعطيل."
        ),
        "audio_ptt_hotkey": "مفتاح التحدث بالضغط",
        "audio_ptt_hotkey_desc": (
            "اضغط مع الاستمرار على هذا الاختصار أو مفتاح واحد (مثل f13 لدواسة القدم) للتحدث."
        ),
        "audio_ptt_record": "تسجيل المفتاح",
        "audio_ptt_recording": "اضغط مفتاحًا...",
        "audio_ptt_invalid": "اختصار غير صالح. مثال: ctrl+alt+space أو f13.",
        "settings_api_section": "نقاط نهاية API والمزوّد",
        "settings_api_provider": "المزوّد",
        "settings_api_provider_local": "بيئة تشغيل محلية (افتراضي)",
        "settings_api_provider_custom": "واجهة API مخصصة متوافقة مع OpenAI",
        "settings_api_base_url": "رابط API الأساسي",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "متغير البيئة لمفتاح API",
        "settings_api_key_env_placeholder": "مثال: OLLAMA_API_KEY أو HF_TOKEN",
        "settings_api_key_env_desc": (
            "يحفظ اسم متغير البيئة فقط في config.toml ولا يحفظ المفتاح السري أبدًا."
        ),
        "settings_api_key_set": "متغير البيئة مضبوط",
        "settings_api_key_missing": "متغير البيئة غير مضبوط",
        "settings_trace_opening": "جارٍ فتح Trace Engine…",
        "settings_trace_code": (
            "الرمز: {code}. تأكد من أن Trace Engine يعرض الرمز نفسه، ثم وافق عليه هناك."
        ),
        "settings_trace_connected": "متصل بـ Trace Engine",
        "settings_trace_missing": "Trace Engine لا يعمل. ثبّته من {url} وافتحه ثم حاول مرة أخرى.",
        "settings_trace_denied": "رُفض الطلب في Trace Engine.",
        "settings_trace_failed": "لم يتصل Trace Engine. حاول مرة أخرى.",
        "settings_api_key_literal_warning": (
            "أدخل اسم متغير البيئة (مثل OPENAI_API_KEY) وليس قيمة المفتاح السري نفسها."
        ),
        "settings_api_remote_warning": (
            "نقطة نهاية بعيدة: سيتم إرسال لقطات الشاشة والنص إلى {host}."
        ),
        "settings_saved_restart_prompt": (
            "تم حفظ الإعدادات. هل تريد إعادة تشغيل localdive الآن لتطبيق التغييرات؟"
        ),
        "settings_restart_now": "إعادة التشغيل الآن",
        "settings_restart_later": "لاحقًا",
        "settings_tab_general": "عام",
        "settings_profile_tooltip": (
            "تجمع الملفات الشخصية نماذج اللغة والرؤية والقرار المناسبة للذاكرة (tiny وbalanced "
            "وmax بالإضافة إلى lmstudio-* وmlx-*)."
        ),
        "settings_brain_tooltip": (
            "نموذج اللغة: يكتب الردود والنصوص ويخطط للمهام. يمكن للنموذج الداعم للرؤية العمل "
            "كنموذج قرار أيضًا."
        ),
        "settings_eyes_tooltip": (
            "نموذج الشاشة والألعاب: يحدد الأزرار والإحداثيات في لقطات الشاشة عند تعذر قراءة "
            "عناصر النظام. استخدم deixis مع Deixis أو holo مع Holo أو generic-json للنماذج "
            "العامة."
        ),
        "settings_adapter_tooltip": (
            "تنسيق الإحداثيات لنموذج الشاشة: deixis لنماذج Deixis أو holo لنماذج Holo أو "
            "generic-json للنماذج العامة."
        ),
        "settings_decider_tooltip": (
            "نموذج القرار: يقيّم خيارات الإجراءات بسرعة. خيار 'مثل نموذج اللغة' يوفر الذاكرة؛ "
            "النماذج المعايرة مثل deem-4b تحسن دقة الثقة."
        ),
        "general_section_language": "اللغة والتفضيلات",
        "general_instructions": "تعليمات مخصصة",
        "general_instructions_placeholder": "مثال: أجب باختصار بالعربية.",
        "general_instructions_desc": "تفضيلات اختيارية تُضاف إلى كل خطة ورد.",
        "general_task_history": "تذكر المهام الأخيرة (محليًا فقط)",
        "general_task_history_desc": (
            "يحفظ ملخصًا من سطر واحد لكل مهمة ويرسل آخر ثلاث مهام كسياق محلي."
        ),
        "general_section_behavior": "التحكم في سطح المكتب والأمان",
        "general_takeover": "إيقاف مؤقت تلقائي عند تحريك الفأرة",
        "general_takeover_desc": "يوقف المهمة مؤقتًا عند تحريك الفأرة ويستأنفها عند التوقف.",
        "general_confidence": "حد الثقة للإجراء",
        "general_confidence_desc": "ينفذ تلقائيًا عند هذا الاحتمال أو أعلى، ويسأل عند أقل منه.",
        "general_cursor_speed": "سرعة حركة المؤشر (ث)",
        "general_cursor_speed_desc": "الوقت بالثواني لحركة المؤشر نحو الهدف (0 للانتقال الفوري).",
        "general_max_steps": "الحد الأقصى للخطوات",
        "general_max_actions": "الحد الأقصى للإجراءات (0 = غير محدود)",
        "general_dry_run": "تجربة فقط (تخطيط دون نقر أو كتابة)",
        "general_dry_run_desc": "يخطط للإجراءات دون إرسال نقرات أو كتابة فعلية.",
        "general_allow_risky": "تخطي التأكيد للإجراءات الخطرة",
        "general_allow_risky_desc": "ينفذ الإجراءات الحساسة دون سؤال مسبق. استخدمه بحذر.",
        "general_textbox_hotkey": "اختصار إظهار الشريط",
        "general_textbox_hotkey_desc": "اختصار عام لإظهار الشريط العائم والتركيز على مربع النص.",
        "quit": "إنهاء",
        "model_downloading": "جارٍ تنزيل {model}…",
        "model_downloading_pct": "جارٍ تنزيل {model} ({percent}%)…",
        "model_unpacking": "جارٍ فك ضغط {model}…",
        "model_loading": "جارٍ تحميل {model}…",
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
        "settings_profile_balanced_desc": ("দৈনন্দিন ডেস্কটপ কাজের জন্য 16 GB RAM ভারসাম্যপূর্ণ সেটআপ।"),
        "settings_profile_max_desc": ("সর্বোচ্চ নির্ভুলতার জন্য 24 GB GPU বা 32 GB Apple Silicon সেটআপ।"),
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
            "দ্রুত মূল্যায়নকারী যা সঠিক কাজটি যাচাই ও নির্বাচন করে; মেমরি বাঁচাতে ভাষার মডেল পুনরায় ব্যবহার করতে পারে।"
        ),
        "settings_decider_reuse": "ভাষার মডেলের মতোই (মেমরি বাঁচায়)",
        "settings_adapter": "আউটপুট ফরম্যাট",
        "settings_adapter_desc": "স্ক্রিন মডেলের প্রত্যাশিত স্থানাঙ্ক ফরম্যাট।",
        "settings_group_favorites": "পছন্দের তালিকা",
        "settings_favorite_add": "পছন্দের তালিকায় মডেল পিন করুন",
        "settings_favorite_remove": "পছন্দের তালিকা থেকে মডেল সরান",
        "settings_group_recommended_installed": "প্রস্তাবিত (ইনস্টল করা)",
        "settings_group_installed": "{runtime}-এ ইনস্টল করা",
        "settings_group_recommended_missing": "প্রস্তাবিত (ইনস্টল করা নেই)",
        "settings_detecting": "স্থানীয় রানটাইম খোঁজা হচ্ছে...",
        "settings_refresh": "রিফ্রেশ",
        "settings_no_runtime": "কোনো স্থানীয় রানটাইম পাওয়া যায়নি",
        "settings_runtime_found": "পাওয়া গেছে: {summary}",
        "settings_hint": (
            "আপনার স্থানীয় রানটাইমে ইনস্টল করা মডেল বেছে নিন। পরিবর্তন প্রয়োগ করতে localdive পুনরায় চালু করুন।"
        ),
        "settings_not_installed": ("এই মডেলটি নির্বাচিত রানটাইমে নেই। ব্যবহারের আগে সেখানে ইনস্টল করুন।"),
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
        "settings_saved": ("সেটিংস সংরক্ষিত হয়েছে। মডেল পরিবর্তন প্রয়োগ করতে localdive পুনরায় চালু করুন।"),
        "settings_tab_models": "মডেল",
        "settings_tab_audio": "অডিও ও মাইক্রোফোন",
        "audio_section_devices": "ডিভাইস ও মাইক্রোফোন পরীক্ষা",
        "audio_section_processing": "শোনা ও সিগন্যাল প্রসেসিং",
        "audio_input_device": "মাইক্রোফোন (ইনপুট)",
        "audio_input_device_desc": (
            "localdive কোন মাইক্রোফোন থেকে শুনবে তা বেছে নিন। "
            "সিস্টেম ডিফল্ট আপনার অপারেটিং সিস্টেম অনুসরণ করে।"
        ),
        "audio_output_device": "স্পিকার (আউটপুট)",
        "audio_output_device_desc": (
            "ভয়েস উত্তর কোন স্পিকারে বাজবে তা বেছে নিন। সিস্টেম ডিফল্ট আপনার অপারেটিং সিস্টেম অনুসরণ করে।"
        ),
        "audio_system_default": "সিস্টেম ডিফল্ট",
        "audio_refresh_devices": "ডিভাইস রিফ্রেশ করুন",
        "audio_devices_unavailable": ("অডিও ডিভাইস তালিকা পাওয়া যায়নি; সিস্টেম ডিফল্ট ব্যবহার করা হচ্ছে।"),
        "audio_mic_test": "মাইক্রোফোন পরীক্ষা করুন",
        "audio_mic_test_stop": "পরীক্ষা বন্ধ করুন",
        "audio_mic_level": "ইনপুট মাত্রা",
        "audio_mic_test_idle": "ইনপুট মাত্রা দেখতে মাইক্রোফোন পরীক্ষা ক্লিক করে কথা বলুন।",
        "audio_mic_test_running": "শুনছে... আপনার মাইক্রোফোনে কথা বলুন।",
        "audio_mic_test_signal": "সিগন্যাল শনাক্ত হয়েছে",
        "audio_mic_test_no_signal": "কোনো সিগন্যাল নেই (মাইক্রোফোন বা ভলিউম পরীক্ষা করুন)",
        "audio_mic_test_error": "মাইক্রোফোন পরীক্ষা ব্যর্থ: {reason}",
        "audio_vad_idle": "নীরব",
        "audio_vad_speech": "কথা শনাক্ত হয়েছে",
        "audio_listen_mode": "শোনার মোড",
        "audio_listen_mode_desc": (
            "সবসময় শুনতে থাকলে নিরবচ্ছিন্ন শোনে, পুশ টু টক শর্টকাট চেপে রাখলে শোনে, "
            "এবং বন্ধ রাখলে মাইক্রোফোন নিষ্ক্রিয় থাকে।"
        ),
        "audio_listen_always": "সবসময় শোনা",
        "audio_listen_ptt": "পুশ টু টক",
        "audio_listen_off": "বন্ধ",
        "audio_barge_in": "উত্তরের মাঝে বাধা দেওয়া",
        "audio_barge_in_desc": (
            "কথা বললে ভয়েস উত্তর থামবে কিনা তা নিয়ন্ত্রণ করে: স্বয়ংক্রিয় প্রতিধ্বনি বাদ দেয়, "
            "সবসময় সাথে সাথে থামায়, বন্ধ উত্তর শেষ হওয়া পর্যন্ত অপেক্ষা করে।"
        ),
        "audio_barge_in_auto": "স্বয়ংক্রিয় (প্রস্তাবিত)",
        "audio_barge_in_always": "সবসময়",
        "audio_barge_in_off": "বন্ধ",
        "audio_reply_voice": "ভয়েস উত্তর",
        "audio_reply_voice_desc": "নির্বাচিত ভয়েস সিন্থেসাইজার দিয়ে উত্তর পড়ে শোনায়।",
        "audio_agc": "স্বয়ংক্রিয় গেইন কন্ট্রোল (AGC)",
        "audio_agc_desc": "নীরবতা কম রেখেই মৃদু কণ্ঠস্বর স্বয়ংক্রিয়ভাবে বাড়ায়।",
        "audio_input_gain": "ইনপুট গেইন (dB)",
        "audio_input_gain_desc": ("কথা শনাক্তের আগে -12 dB থেকে +24 dB পর্যন্ত ম্যানুয়াল মাইক্রোফোন গেইন।"),
        "audio_vad_threshold": "কণ্ঠস্বর সংবেদনশীলতা (VAD থ্রেশহোল্ড)",
        "audio_vad_threshold_desc": ("কম মান বেশি সংবেদনশীল; বেশি মান ব্যাকগ্রাউন্ড শব্দে ভুল ট্রিগার কমায়।"),
        "audio_aec": "ইকো ক্যান্সেলেশন (AEC)",
        "audio_aec_desc": (
            "মাইক্রোফোন সিগন্যাল থেকে localdive-এর ভয়েস উত্তর সরিয়ে দেয় যাতে উত্তর শুনে আবার শোনা চালু না হয়।"
        ),
        "audio_speaker_test": "স্পিকার পরীক্ষা",
        "audio_speaker_test_running": "পরীক্ষামূলক টোন বাজানো হচ্ছে...",
        "audio_speaker_test_done": "পরীক্ষামূলক টোন শেষ হয়েছে।",
        "audio_speaker_test_error": "স্পিকার পরীক্ষা ব্যর্থ: {reason}",
        "audio_language": "ভাষা",
        "audio_language_desc": (
            "ইন্টারফেস, ভয়েস শনাক্তকরণ এবং উত্তরের ভাষা। সিস্টেম ডিফল্ট ইংরেজি ভয়েস মডেল ব্যবহার করে।"
        ),
        "audio_wake_word": "ওয়েক ওয়ার্ড",
        "audio_wake_word_placeholder": "যেমন hey computer (খালি = বন্ধ)",
        "audio_wake_word_desc": ("সর্বদা শোনা মোডে শোনার আগে ঐচ্ছিক বাক্যাংশ। নিষ্ক্রিয় করতে খালি রাখুন।"),
        "audio_ptt_hotkey": "পুশ-টু-টক কী",
        "audio_ptt_hotkey_desc": (
            "কথা বলার জন্য এই শর্টকাট বা একক কী (যেমন ফুট প্যাডেলের জন্য f13) চেপে ধরুন।"
        ),
        "audio_ptt_record": "কী রেকর্ড",
        "audio_ptt_recording": "একটি কী চাপুন...",
        "audio_ptt_invalid": "অবৈধ শর্টকাট। উদাহরণ: ctrl+alt+space বা f13।",
        "settings_api_section": "API ও প্রোভাইডার এন্ডপয়েন্ট",
        "settings_api_provider": "প্রোভাইডার",
        "settings_api_provider_local": "স্থানীয় রানটাইম (ডিফল্ট)",
        "settings_api_provider_custom": "কাস্টম OpenAI-সামঞ্জস্যপূর্ণ API",
        "settings_api_base_url": "API বেস URL",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API কী এনভায়রনমেন্ট ভেরিয়েবল",
        "settings_api_key_env_placeholder": "যেমন OLLAMA_API_KEY বা HF_TOKEN",
        "settings_api_key_env_desc": (
            "config.toml-এ কেবল এনভায়রনমেন্ট ভেরিয়েবলের নাম সংরক্ষণ করে, গোপন কী নয়।"
        ),
        "settings_api_key_set": "এনভায়রনমেন্ট ভেরিয়েবল সেট করা আছে",
        "settings_api_key_missing": "এনভায়রনমেন্ট ভেরিয়েবল সেট করা নেই",
        "settings_trace_opening": "Trace Engine খোলা হচ্ছে…",
        "settings_trace_code": (
            "কোড: {code}। Trace Engine-এ একই কোড দেখাচ্ছে কি না মিলিয়ে নিন, তারপর সেখানে অনুমোদন করুন।"
        ),
        "settings_trace_connected": "Trace Engine-এর সঙ্গে সংযুক্ত",
        "settings_trace_missing": (
            "Trace Engine চালু নেই। {url} থেকে ইনস্টল করে খুলুন, তারপর আবার চেষ্টা করুন।"
        ),
        "settings_trace_denied": "Trace Engine-এ অনুরোধটি প্রত্যাখ্যান করা হয়েছে।",
        "settings_trace_failed": "Trace Engine সংযুক্ত হয়নি। আবার চেষ্টা করুন।",
        "settings_api_key_literal_warning": (
            "গোপন মান নয়, এনভায়রনমেন্ট ভেরিয়েবলের নাম লিখুন (যেমন OPENAI_API_KEY)।"
        ),
        "settings_api_remote_warning": ("রিমোট এন্ডপয়েন্ট: স্ক্রিনশট এবং টেক্সট {host}-এ পাঠানো হবে।"),
        "settings_saved_restart_prompt": (
            "সেটিংস সংরক্ষিত হয়েছে। পরিবর্তন প্রয়োগ করতে এখনই localdive রিস্টার্ট করবেন?"
        ),
        "settings_restart_now": "এখনই রিস্টার্ট করুন",
        "settings_restart_later": "পরে",
        "settings_tab_general": "সাধারণ",
        "settings_profile_tooltip": (
            "প্রোফাইল আপনার RAM/VRAM অনুযায়ী ভাষা, ভিশন ও সিদ্ধান্ত মডেল বেছে নেয় (tiny, "
            "balanced, max এবং lmstudio-*/mlx-*)।"
        ),
        "settings_brain_tooltip": (
            "ভাষা মডেল (Brain): উত্তর লেখে, টাইপের টেক্সট তৈরি করে ও কাজ পরিকল্পনা করে।"
        ),
        "settings_eyes_tooltip": (
            "স্ক্রিন ও গেম মডেল (Eyes): স্ক্রিনশটে বাটন ও অবস্থান খুঁজে বের করে। Deixis-এর জন্য "
            "deixis, Holo-এর জন্য holo বা সাধারণ ভিশন মডেলে generic-json ব্যবহার করুন।"
        ),
        "settings_adapter_tooltip": (
            "স্ক্রিন মডেলের কোঅর্ডিনেট ফরম্যাট: deixis, holo অথবা সাধারণ ভিশন LLM-এর জন্য generic-json।"
        ),
        "settings_decider_tooltip": (
            "সিদ্ধান্ত মডেল (Decider): দ্রুত সম্ভাব্য কাজগুলো স্কোর করে। 'ভাষা মডেলের মতো' রাখলে মেমোরি বাঁচে।"
        ),
        "general_section_language": "ভাষা এবং পছন্দসমূহ",
        "general_instructions": "কাস্টম নির্দেশাবলী",
        "general_instructions_placeholder": "যেমন: সংক্ষেপে উত্তর দাও।",
        "general_instructions_desc": "প্রতিটি পরিকল্পনা এবং উত্তরে যোগ হওয়া ঐচ্ছিক নির্দেশনা।",
        "general_task_history": "সাম্প্রতিক কাজ মনে রাখুন (শুধু লোকাল)",
        "general_task_history_desc": (
            "সমাপ্ত কাজের এক-লাইনের সারাংশ রাখে এবং শেষ তিনটি লোকাল প্রসঙ্গ হিসেবে পাঠায়।"
        ),
        "general_section_behavior": "ডেস্কটপ নিয়ন্ত্রণ ও নিরাপত্তা",
        "general_takeover": "মাউস নড়াচড়ায় স্বয়ংক্রিয় বিরতি",
        "general_takeover_desc": "আপনি মাউস নাড়ালে কাজ থামায় এবং স্থির হলে আবার চালু করে।",
        "general_confidence": "অ্যাকশন কনফিডেন্স থ্রেশহোল্ড",
        "general_confidence_desc": ("এই সম্ভাবনার উপরে স্বয়ংক্রিয়ভাবে কাজ করে; নিচে থাকলে জিজ্ঞাসা করে।"),
        "general_cursor_speed": "কার্সার গ্লাইড সময় (সে.)",
        "general_cursor_speed_desc": "লক্ষ্যে পৌঁছাতে মাউস পয়েন্টারের সময় (0 = তাৎক্ষণিক)।",
        "general_max_steps": "কাজ প্রতি সর্বোচ্চ ধাপ",
        "general_max_actions": "কাজ প্রতি সর্বোচ্চ অ্যাকশন (0 = সীমাহীন)",
        "general_dry_run": "ড্রাই রান (ক্লিক বা টাইপ ছাড়া পরিকল্পনা)",
        "general_dry_run_desc": "আসল মাউস বা কীবোর্ড ইনপুট না পাঠিয়ে কাজ পরিকল্পনা করে।",
        "general_allow_risky": "ঝুঁকিপূর্ণ কাজে নিশ্চিতকরণ এড়িয়ে যান",
        "general_allow_risky_desc": ("জিজ্ঞাসা না করেই সংবেদনশীল কাজ চালায়। সতর্কতার সাথে ব্যবহার করুন।"),
        "general_textbox_hotkey": "বার দেখানোর শর্টকাট",
        "general_textbox_hotkey_desc": ("ভাসমান বার সামনে আনতে এবং টেক্সট বক্সে ফোকাস করতে গ্লোবাল শর্টকাট।"),
        "quit": "প্রস্থান করুন",
        "model_downloading": "{model} ডাউনলোড হচ্ছে…",
        "model_downloading_pct": "{model} ডাউনলোড হচ্ছে ({percent}%)…",
        "model_unpacking": "{model} আনপ্যাক হচ্ছে…",
        "model_loading": "{model} লোড হচ্ছে…",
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
        "settings_group_favorites": "Favoriten",
        "settings_favorite_add": "Modell als Favorit anheften",
        "settings_favorite_remove": "Modell aus Favoriten entfernen",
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
            "Einstellungen gespeichert. Starte localdive neu, um die Modelländerungen anzuwenden."
        ),
        "settings_tab_models": "Modelle",
        "settings_tab_audio": "Audio & Mikrofon",
        "audio_section_devices": "Geräte und Mikrofontest",
        "audio_section_processing": "Zuhören und Signalverarbeitung",
        "audio_input_device": "Mikrofon (Eingang)",
        "audio_input_device_desc": (
            "Wähle das Mikrofon, über das localdive zuhört. "
            "Systemstandard folgt der Einstellung des Betriebssystems."
        ),
        "audio_output_device": "Lautsprecher (Ausgang)",
        "audio_output_device_desc": (
            "Wähle das Ausgabegerät für Sprachantworten. "
            "Systemstandard folgt der Einstellung des Betriebssystems."
        ),
        "audio_system_default": "Systemstandard",
        "audio_refresh_devices": "Geräte aktualisieren",
        "audio_devices_unavailable": (
            "Audiogeräte konnten nicht geladen werden; Systemstandard wird verwendet."
        ),
        "audio_mic_test": "Mikrofon testen",
        "audio_mic_test_stop": "Test stoppen",
        "audio_mic_level": "Eingangspegel",
        "audio_mic_test_idle": (
            "Klicke auf Mikrofon testen und sprich, um den Eingangspegel zu prüfen."
        ),
        "audio_mic_test_running": "Hört zu... Sprich jetzt in dein Mikrofon.",
        "audio_mic_test_signal": "Signal erkannt",
        "audio_mic_test_no_signal": "Kein Signal (Mikrofon oder Lautstärke prüfen)",
        "audio_mic_test_error": "Mikrofontest fehlgeschlagen: {reason}",
        "audio_vad_idle": "Ruhe",
        "audio_vad_speech": "Sprache erkannt",
        "audio_listen_mode": "Zuhörmodus",
        "audio_listen_mode_desc": (
            "Immer hört durchgehend zu, Push-to-Talk hört beim Halten der Tastenkombination zu "
            "und Aus deaktiviert das Mikrofon."
        ),
        "audio_listen_always": "Immer zuhören",
        "audio_listen_ptt": "Push-to-Talk",
        "audio_listen_off": "Aus",
        "audio_barge_in": "Unterbrechen (Barge-in)",
        "audio_barge_in_desc": (
            "Steuert, ob Sprache laufende Antworten unterbricht: Auto filtert Lautsprecherecho, "
            "Immer unterbricht sofort und Aus wartet bis zum Ende."
        ),
        "audio_barge_in_auto": "Auto (empfohlen)",
        "audio_barge_in_always": "Immer",
        "audio_barge_in_off": "Aus",
        "audio_reply_voice": "Gesprochene Antworten",
        "audio_reply_voice_desc": "Liest Antworten mit der eingestellten Sprachausgabe vor.",
        "audio_agc": "Automatische Verstärkung (AGC)",
        "audio_agc_desc": (
            "Hebt leise Stimmen automatisch an, ohne Hintergrundstille zu verstärken."
        ),
        "audio_input_gain": "Eingangsverstärkung (dB)",
        "audio_input_gain_desc": (
            "Manuelle Mikrofonverstärkung von -12 dB bis +24 dB vor der Spracherkennung."
        ),
        "audio_vad_threshold": "Sprachempfindlichkeit (VAD-Schwelle)",
        "audio_vad_threshold_desc": (
            "Niedrigere Werte sind empfindlicher; "
            "höhere Werte verringern Fehlauslösungen durch Umgebungsgeräusche."
        ),
        "audio_aec": "Echounterdrückung (AEC)",
        "audio_aec_desc": (
            "Entfernt gesprochene Antworten von localdive aus dem Mikrofonsignal, "
            "damit sie das Zuhören nicht erneut auslösen."
        ),
        "audio_speaker_test": "Lautsprecher testen",
        "audio_speaker_test_running": "Testton wird abgespielt...",
        "audio_speaker_test_done": "Testton beendet.",
        "audio_speaker_test_error": "Lautsprechertest fehlgeschlagen: {reason}",
        "audio_language": "Sprache",
        "audio_language_desc": (
            "Sprache für Oberfläche, Spracherkennung und Sprachausgabe. Systemstandard nutzt "
            "englische Sprachmodelle."
        ),
        "audio_wake_word": "Aktivierungswort (Wake Word)",
        "audio_wake_word_placeholder": "z. B. hey computer (leer = aus)",
        "audio_wake_word_desc": (
            "Optionale Phrase, die im Modus 'Immer zuhören' zuerst gesprochen werden muss. Leer "
            "lassen zum Deaktivieren."
        ),
        "audio_ptt_hotkey": "Push-to-Talk-Taste",
        "audio_ptt_hotkey_desc": (
            "Zum Sprechen diese Tastenkombination oder Einzeltaste (z. B. f13 für einen "
            "Fußschalter) gedrückt halten."
        ),
        "audio_ptt_record": "Taste aufnehmen",
        "audio_ptt_recording": "Taste drücken...",
        "audio_ptt_invalid": "Ungültige Taste. Beispiel: ctrl+alt+space oder f13.",
        "settings_api_section": "API- & Anbieter-Endpunkte",
        "settings_api_provider": "Anbieter",
        "settings_api_provider_local": "Lokale Laufzeit (Standard)",
        "settings_api_provider_custom": "Benutzerdefinierte OpenAI-kompatible API",
        "settings_api_base_url": "API-Basis-URL",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API-Key-Umgebungsvariable",
        "settings_api_key_env_placeholder": "z. B. OLLAMA_API_KEY oder HF_TOKEN",
        "settings_api_key_env_desc": (
            "Speichert nur den Namen der Umgebungsvariable in config.toml, niemals den geheimen "
            "Schlüssel."
        ),
        "settings_api_key_set": "Umgebungsvariable ist gesetzt",
        "settings_api_key_missing": "Umgebungsvariable ist nicht gesetzt",
        "settings_trace_opening": "Trace Engine wird geöffnet…",
        "settings_trace_code": (
            "Code: {code}. Prüfe, ob Trace Engine denselben Code zeigt, und bestätige ihn dort."
        ),
        "settings_trace_connected": "Mit Trace Engine verbunden",
        "settings_trace_missing": (
            "Trace Engine läuft nicht. Installiere es von {url}, öffne es und versuche es erneut."
        ),
        "settings_trace_denied": "Die Anfrage wurde in Trace Engine abgelehnt.",
        "settings_trace_failed": "Trace Engine wurde nicht verbunden. Versuche es erneut.",
        "settings_api_key_literal_warning": (
            "Bitte den Namen der Umgebungsvariable eingeben (z. B. OPENAI_API_KEY), nicht den "
            "geheimen Schlüssel selbst."
        ),
        "settings_api_remote_warning": (
            "Externer Endpunkt: Screenshots und Text werden an {host} gesendet."
        ),
        "settings_saved_restart_prompt": (
            "Einstellungen gespeichert. localdive jetzt neu starten, um Änderungen anzuwenden?"
        ),
        "settings_restart_now": "Jetzt neu starten",
        "settings_restart_later": "Später",
        "settings_tab_general": "Allgemein",
        "settings_profile_tooltip": (
            "Profile bündeln passende Sprach-, Vision- und Entscheidungsmodelle für deinen "
            "RAM/VRAM (tiny: 8 GB, balanced: 16 GB, max: 24 GB+ GPU sowie lmstudio-* und mlx-* "
            "Presets)."
        ),
        "settings_brain_tooltip": (
            "Sprachmodell (Brain): schreibt Antworten und Eingabetexte und plant mehrstufige "
            "Aufgaben. Ein Vision-fähiges Modell kann gleichzeitig als Entscheidungsmodell "
            "dienen."
        ),
        "settings_eyes_tooltip": (
            "Bildschirm- & Spielmodell (Eyes): findet Schaltflächen und Koordinaten im "
            "Screenshot, wenn der Barrierefreiheitsbaum sie nicht liefert. Nutze Deixis mit "
            "Adapter 'deixis', Holo mit 'holo' oder allgemeine Vision-LLMs mit 'generic-json'."
        ),
        "settings_adapter_tooltip": (
            "Koordinatenformat des Bildschirmmodells: 'deixis' für Deixis-Modelle, 'holo' für "
            "Holo-Modelle oder 'generic-json' für allgemeine Vision-LLMs."
        ),
        "settings_decider_tooltip": (
            "Entscheidungsmodell (Decider): bewertet Aktionsoptionen in einem Durchgang per "
            "Logprobs. 'Wie das Sprachmodell' spart RAM/VRAM; kalibrierte Modelle wie deem-4b "
            "(EN), karar-4b (TR) oder waehler-4b (DE) verbessern die Sicherheitsschätzung."
        ),
        "general_section_language": "Sprache und Präferenzen",
        "general_instructions": "Eigene Anweisungen",
        "general_instructions_placeholder": "z. B. Antworte kurz auf Deutsch.",
        "general_instructions_desc": "Optionale Vorgaben für jeden Plan und jede Antwort.",
        "general_task_history": "Letzte Aufgaben merken (nur lokal)",
        "general_task_history_desc": (
            "Speichert eine Zeile pro abgeschlossener Aufgabe und nutzt die letzten drei als "
            "lokalen Kontext."
        ),
        "general_section_behavior": "Desktop-Steuerung und Sicherheit",
        "general_takeover": "Bei Mausbewegung automatisch pausieren",
        "general_takeover_desc": (
            "Pausiert die laufende Aufgabe sobald du die Maus bewegst und macht danach weiter."
        ),
        "general_confidence": "Aktions-Sicherheitsschwelle",
        "general_confidence_desc": (
            "Handelt ab dieser Wahrscheinlichkeit automatisch; fragt darunter vorher nach."
        ),
        "general_cursor_speed": "Maus-Gleitdauer (s)",
        "general_cursor_speed_desc": (
            "Sekunden, die der Zeiger zum Ziel gleitet (0 = sofortiges Springen)."
        ),
        "general_max_steps": "Max. Schritte pro Aufgabe",
        "general_max_actions": "Max. Aktionen (0 = unbegrenzt)",
        "general_dry_run": "Probelauf (nur planen, nicht klicken/tippen)",
        "general_dry_run_desc": (
            "Plant Aktionen ohne echte Maus- oder Tastatureingaben auszuführen."
        ),
        "general_allow_risky": "Bestätigung bei riskanten Aktionen überspringen",
        "general_allow_risky_desc": (
            "Führt sensible oder destruktive Aktionen ohne Rückfrage aus. Mit Vorsicht nutzen."
        ),
        "general_textbox_hotkey": "Tastenkürzel zum Öffnen der Leiste",
        "general_textbox_hotkey_desc": (
            "Globales Tastenkürzel, um die schwebende Leiste nach vorn zu holen und zu fokussieren."
        ),
        "quit": "Beenden",
        "model_downloading": "Lade {model} herunter…",
        "model_downloading_pct": "Lade {model} herunter ({percent} %)…",
        "model_unpacking": "Entpacke {model}…",
        "model_loading": "Lade {model}…",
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
        "settings_group_favorites": "Favoritos",
        "settings_favorite_add": "Fijar modelo en favoritos",
        "settings_favorite_remove": "Quitar modelo de favoritos",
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
            "Este modelo no aparece en el entorno seleccionado. Instálalo antes de usarlo."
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
            "Se guardó la configuración. Reinicia localdive para aplicar los cambios de modelo."
        ),
        "settings_tab_models": "Modelos",
        "settings_tab_audio": "Audio y micrófono",
        "audio_section_devices": "Dispositivos y prueba de micrófono",
        "audio_section_processing": "Escucha y procesamiento de señal",
        "audio_input_device": "Micrófono (entrada)",
        "audio_input_device_desc": (
            "Elige qué micrófono escucha localdive. "
            "Predeterminado del sistema sigue el ajuste del sistema operativo."
        ),
        "audio_output_device": "Altavoz (salida)",
        "audio_output_device_desc": (
            "Elige qué altavoz reproduce las respuestas de voz. "
            "Predeterminado del sistema sigue el ajuste del sistema operativo."
        ),
        "audio_system_default": "Predeterminado del sistema",
        "audio_refresh_devices": "Actualizar dispositivos",
        "audio_devices_unavailable": (
            "No se pudieron listar los dispositivos de audio; se usa el predeterminado."
        ),
        "audio_mic_test": "Probar micrófono",
        "audio_mic_test_stop": "Detener prueba",
        "audio_mic_level": "Nivel de entrada",
        "audio_mic_test_idle": "Pulsa Probar micrófono y habla para comprobar el nivel de entrada.",
        "audio_mic_test_running": "Escuchando... Habla por tu micrófono.",
        "audio_mic_test_signal": "Señal detectada",
        "audio_mic_test_no_signal": "Sin señal (revisa el micrófono o el volumen)",
        "audio_mic_test_error": "Error en la prueba de micrófono: {reason}",
        "audio_vad_idle": "Silencio",
        "audio_vad_speech": "Voz detectada",
        "audio_listen_mode": "Modo de escucha",
        "audio_listen_mode_desc": (
            "Siempre escucha de forma continua, pulsar para hablar escucha al mantener "
            "el atajo y desactivado apaga el micrófono."
        ),
        "audio_listen_always": "Escucha continua",
        "audio_listen_ptt": "Pulsar para hablar",
        "audio_listen_off": "Desactivado",
        "audio_barge_in": "Interrupción por voz",
        "audio_barge_in_desc": (
            "Controla si hablar interrumpe las respuestas: automático filtra el eco, "
            "siempre interrumpe al instante y desactivado espera a que terminen."
        ),
        "audio_barge_in_auto": "Automático (recomendado)",
        "audio_barge_in_always": "Siempre",
        "audio_barge_in_off": "Desactivado",
        "audio_reply_voice": "Respuestas habladas",
        "audio_reply_voice_desc": "Lee las respuestas en voz alta con la voz configurada.",
        "audio_agc": "Control automático de ganancia (AGC)",
        "audio_agc_desc": (
            "Aumenta automáticamente las voces bajas sin amplificar el silencio de fondo."
        ),
        "audio_input_gain": "Ganancia de entrada (dB)",
        "audio_input_gain_desc": (
            "Amplificación manual del micrófono de -12 dB a +24 dB antes de detectar voz."
        ),
        "audio_vad_threshold": "Sensibilidad de voz (umbral VAD)",
        "audio_vad_threshold_desc": (
            "Valores más bajos aumentan la sensibilidad; "
            "valores más altos reducen falsos disparos por ruido."
        ),
        "audio_aec": "Cancelación de eco (AEC)",
        "audio_aec_desc": (
            "Elimina las respuestas habladas de localdive de la señal del micrófono "
            "para evitar que vuelvan a activar la escucha."
        ),
        "audio_speaker_test": "Probar altavoz",
        "audio_speaker_test_running": "Reproduciendo tono de prueba...",
        "audio_speaker_test_done": "Tono de prueba finalizado.",
        "audio_speaker_test_error": "Error al probar el altavoz: {reason}",
        "audio_language": "Idioma",
        "audio_language_desc": (
            "Idioma de la interfaz, reconocimiento de voz y voz de respuesta. El predeterminado "
            "del sistema usa modelos de voz en inglés."
        ),
        "audio_wake_word": "Palabra de activación",
        "audio_wake_word_placeholder": "p. ej. hey computer (vacío = desactivado)",
        "audio_wake_word_desc": (
            "Frase opcional requerida antes de escuchar en modo Siempre. Déjalo vacío para "
            "desactivar."
        ),
        "audio_ptt_hotkey": "Tecla pulsar para hablar",
        "audio_ptt_hotkey_desc": (
            "Mantén pulsado este atajo o tecla individual (como f13 para un pedal) para hablar."
        ),
        "audio_ptt_record": "Grabar tecla",
        "audio_ptt_recording": "Pulsa una tecla...",
        "audio_ptt_invalid": "Atajo no válido. Ejemplo: ctrl+alt+space o f13.",
        "settings_api_section": "Endpoints de API y proveedor",
        "settings_api_provider": "Proveedor",
        "settings_api_provider_local": "Entorno local (predeterminado)",
        "settings_api_provider_custom": "API personalizada compatible con OpenAI",
        "settings_api_base_url": "URL base de la API",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "Variable de entorno de clave API",
        "settings_api_key_env_placeholder": "p. ej. OLLAMA_API_KEY o HF_TOKEN",
        "settings_api_key_env_desc": (
            "Guarda solo el nombre de la variable de entorno en config.toml, nunca la clave "
            "secreta."
        ),
        "settings_api_key_set": "Variable de entorno definida",
        "settings_api_key_missing": "Variable de entorno no definida",
        "settings_trace_opening": "Abriendo Trace Engine…",
        "settings_trace_code": (
            "Código: {code}. Comprueba que Trace Engine muestra el mismo código y apruébalo allí."
        ),
        "settings_trace_connected": "Conectado a Trace Engine",
        "settings_trace_missing": (
            "Trace Engine no está en ejecución. Instálalo desde {url}, ábrelo e inténtalo de nuevo."
        ),
        "settings_trace_denied": "La solicitud se rechazó en Trace Engine.",
        "settings_trace_failed": "Trace Engine no se conectó. Inténtalo de nuevo.",
        "settings_api_key_literal_warning": (
            "Introduce el nombre de una variable de entorno (p. ej. OPENAI_API_KEY), no el "
            "valor secreto."
        ),
        "settings_api_remote_warning": (
            "Endpoint remoto: las capturas de pantalla y el texto se enviarán a {host}."
        ),
        "settings_saved_restart_prompt": (
            "Configuración guardada. ¿Reiniciar localdive ahora para aplicar los cambios?"
        ),
        "settings_restart_now": "Reiniciar ahora",
        "settings_restart_later": "Más tarde",
        "settings_tab_general": "General",
        "settings_profile_tooltip": (
            "Los perfiles combinan modelos de lenguaje, visión y decisión según tu RAM/VRAM "
            "(tiny: 8 GB, balanced: 16 GB, max: 24 GB+ GPU, más presets lmstudio-* y mlx-*)."
        ),
        "settings_brain_tooltip": (
            "Modelo de lenguaje (Brain): escribe respuestas y texto, y planifica tareas. Un "
            "modelo con visión también puede reutilizarse como decisor."
        ),
        "settings_eyes_tooltip": (
            "Modelo de pantalla (Eyes): localiza botones en capturas cuando la accesibilidad no "
            "los expone. Usa Deixis con deixis, Holo con holo o modelos generales con "
            "generic-json."
        ),
        "settings_adapter_tooltip": (
            "Formato de coordenadas del modelo de pantalla: deixis para Deixis, holo para Holo "
            "o generic-json para modelos de visión generales."
        ),
        "settings_decider_tooltip": (
            "Modelo de decisión (Decider): puntúa opciones de acción en una sola pasada. "
            "Reutilizar el modelo de lenguaje ahorra memoria; modelos calibrados como deem-4b "
            "refinan la confianza."
        ),
        "general_section_language": "Idioma y preferencias",
        "general_instructions": "Instrucciones personalizadas",
        "general_instructions_placeholder": "p. ej. Responde brevemente en español.",
        "general_instructions_desc": "Preferencias opcionales añadidas a cada plan y respuesta.",
        "general_task_history": "Recordar tareas recientes (solo local)",
        "general_task_history_desc": (
            "Guarda un resumen de una línea por tarea y usa las últimas tres como contexto local."
        ),
        "general_section_behavior": "Control de escritorio y seguridad",
        "general_takeover": "Pausar automáticamente al mover el ratón",
        "general_takeover_desc": "Pausa la tarea cuando mueves el ratón y reanuda al detenerte.",
        "general_confidence": "Umbral de confianza de acción",
        "general_confidence_desc": (
            "Actúa automáticamente por encima de esta probabilidad; pregunta por debajo."
        ),
        "general_cursor_speed": "Velocidad del cursor (s)",
        "general_cursor_speed_desc": (
            "Segundos que tarda el puntero en ir al objetivo (0 = instantáneo)."
        ),
        "general_max_steps": "Pasos máx. por tarea",
        "general_max_actions": "Acciones máx. (0 = ilimitado)",
        "general_dry_run": "Simulación (planificar sin hacer clic ni escribir)",
        "general_dry_run_desc": "Planifica acciones sin enviar entradas reales de ratón o teclado.",
        "general_allow_risky": "Omitir confirmación en acciones riesgosas",
        "general_allow_risky_desc": (
            "Permite acciones sensibles sin preguntar primero. Úsalo con precaución."
        ),
        "general_textbox_hotkey": "Atajo para mostrar la barra",
        "general_textbox_hotkey_desc": (
            "Atajo global para traer la barra al frente y enfocar el cuadro de texto."
        ),
        "quit": "Salir",
        "model_downloading": "Descargando {model}…",
        "model_downloading_pct": "Descargando {model} ({percent}%)…",
        "model_unpacking": "Descomprimiendo {model}…",
        "model_loading": "Cargando {model}…",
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
        "settings_group_favorites": "Favoris",
        "settings_favorite_add": "Épingler le modèle aux favoris",
        "settings_favorite_remove": "Retirer le modèle des favoris",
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
            "Paramètres enregistrés. Redémarrez localdive pour appliquer les changements de modèle."
        ),
        "settings_tab_models": "Modèles",
        "settings_tab_audio": "Audio et micro",
        "audio_section_devices": "Périphériques et test du micro",
        "audio_section_processing": "Écoute et traitement du signal",
        "audio_input_device": "Microphone (entrée)",
        "audio_input_device_desc": (
            "Choisissez le microphone écouté par localdive. "
            "Par défaut suit le réglage de votre système."
        ),
        "audio_output_device": "Haut-parleur (sortie)",
        "audio_output_device_desc": (
            "Choisissez le haut-parleur utilisé pour les réponses vocales. "
            "Par défaut suit le réglage de votre système."
        ),
        "audio_system_default": "Par défaut du système",
        "audio_refresh_devices": "Actualiser les périphériques",
        "audio_devices_unavailable": (
            "Impossible de lister les périphériques audio; réglage par défaut utilisé."
        ),
        "audio_mic_test": "Tester le micro",
        "audio_mic_test_stop": "Arrêter le test",
        "audio_mic_level": "Niveau d’entrée",
        "audio_mic_test_idle": "Cliquez sur Tester le micro et parlez pour vérifier le niveau.",
        "audio_mic_test_running": "Écoute en cours... Parlez dans votre microphone.",
        "audio_mic_test_signal": "Signal détecté",
        "audio_mic_test_no_signal": "Aucun signal (vérifiez le micro ou le volume)",
        "audio_mic_test_error": "Échec du test du micro : {reason}",
        "audio_vad_idle": "Calme",
        "audio_vad_speech": "Voix détectée",
        "audio_listen_mode": "Mode d’écoute",
        "audio_listen_mode_desc": (
            "Toujours écoute en continu, appuyer pour parler écoute en maintenant le raccourci, "
            "et désactivé coupe le microphone."
        ),
        "audio_listen_always": "Écoute continue",
        "audio_listen_ptt": "Appuyer pour parler",
        "audio_listen_off": "Désactivé",
        "audio_barge_in": "Interruption vocale",
        "audio_barge_in_desc": (
            "Détermine si votre voix interrompt les réponses : auto filtre l’écho, "
            "toujours interrompt aussitôt, désactivé attend la fin."
        ),
        "audio_barge_in_auto": "Auto (recommandé)",
        "audio_barge_in_always": "Toujours",
        "audio_barge_in_off": "Désactivé",
        "audio_reply_voice": "Réponses vocales",
        "audio_reply_voice_desc": "Lit les réponses à voix haute avec la voix configurée.",
        "audio_agc": "Contrôle automatique du gain (AGC)",
        "audio_agc_desc": (
            "Amplifie automatiquement les voix faibles sans augmenter le silence ambiant."
        ),
        "audio_input_gain": "Gain d’entrée (dB)",
        "audio_input_gain_desc": (
            "Gain manuel du microphone de -12 dB à +24 dB appliqué avant la détection vocale."
        ),
        "audio_vad_threshold": "Sensibilité vocale (seuil VAD)",
        "audio_vad_threshold_desc": (
            "Une valeur basse augmente la sensibilité; "
            "une valeur élevée limite les déclenchements dus au bruit."
        ),
        "audio_aec": "Annulation d’écho (AEC)",
        "audio_aec_desc": (
            "Retire les réponses vocales de localdive du signal du microphone "
            "afin qu’elles ne redéclenchent pas l’écoute."
        ),
        "audio_speaker_test": "Tester le haut-parleur",
        "audio_speaker_test_running": "Lecture du son de test...",
        "audio_speaker_test_done": "Son de test terminé.",
        "audio_speaker_test_error": "Échec du test du haut-parleur : {reason}",
        "audio_language": "Langue",
        "audio_language_desc": (
            "Langue de l'interface, de la reconnaissance vocale et de la voix de réponse. Le "
            "défaut système utilise les modèles vocaux anglais."
        ),
        "audio_wake_word": "Mot d'activation",
        "audio_wake_word_placeholder": "ex. hey computer (vide = désactivé)",
        "audio_wake_word_desc": (
            "Phrase optionnelle requise avant d'écouter en mode Toujours. Laisser vide pour "
            "désactiver."
        ),
        "audio_ptt_hotkey": "Touche appuyer-pour-parler",
        "audio_ptt_hotkey_desc": (
            "Maintenez ce raccourci ou une touche simple (comme f13 pour une pédale) pour parler."
        ),
        "audio_ptt_record": "Enregistrer",
        "audio_ptt_recording": "Appuyez sur une touche...",
        "audio_ptt_invalid": "Raccourci invalide. Exemple : ctrl+alt+space ou f13.",
        "settings_api_section": "Points de terminaison API et fournisseur",
        "settings_api_provider": "Fournisseur",
        "settings_api_provider_local": "Moteur local (par défaut)",
        "settings_api_provider_custom": "API personnalisée compatible OpenAI",
        "settings_api_base_url": "URL de base de l'API",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "Variable d'environnement de clé API",
        "settings_api_key_env_placeholder": "ex. OLLAMA_API_KEY ou HF_TOKEN",
        "settings_api_key_env_desc": (
            "Stocke uniquement le nom de la variable dans config.toml, jamais la clé secrète."
        ),
        "settings_api_key_set": "Variable d'environnement définie",
        "settings_api_key_missing": "Variable d'environnement non définie",
        "settings_trace_opening": "Ouverture de Trace Engine…",
        "settings_trace_code": (
            "Code : {code}. Vérifiez que Trace Engine "
            "affiche le même code, puis approuvez-le là-bas."
        ),
        "settings_trace_connected": "Connecté à Trace Engine",
        "settings_trace_missing": (
            "Trace Engine n'est pas lancé. Installez-le depuis {url}, ouvrez-le, puis réessayez."
        ),
        "settings_trace_denied": "La demande a été refusée dans Trace Engine.",
        "settings_trace_failed": "Trace Engine ne s'est pas connecté. Réessayez.",
        "settings_api_key_literal_warning": (
            "Saisissez un nom de variable d'environnement (ex. OPENAI_API_KEY), pas la clé secrète."
        ),
        "settings_api_remote_warning": (
            "Point de terminaison distant : les captures d'écran et le texte seront envoyés à "
            "{host}."
        ),
        "settings_saved_restart_prompt": (
            "Paramètres enregistrés. Redémarrer localdive maintenant pour appliquer les "
            "changements ?"
        ),
        "settings_restart_now": "Redémarrer maintenant",
        "settings_restart_later": "Plus tard",
        "settings_tab_general": "Général",
        "settings_profile_tooltip": (
            "Les profils associent des modèles de langage, de vision et de décision adaptés à "
            "votre RAM/VRAM (tiny : 8 Go, balanced : 16 Go, max : 24 Go+ GPU, plus lmstudio-* "
            "et mlx-*)."
        ),
        "settings_brain_tooltip": (
            "Modèle de langage (Brain) : rédige les réponses et planifie les tâches. Un modèle "
            "doté de vision peut aussi servir de modèle de décision."
        ),
        "settings_eyes_tooltip": (
            "Modèle d'écran (Eyes) : repère les boutons sur les captures d'écran. Utilisez "
            "deixis pour Deixis, holo pour Holo ou generic-json pour un modèle de vision "
            "général."
        ),
        "settings_adapter_tooltip": (
            "Format de coordonnées attendu par le modèle d'écran : deixis, holo ou generic-json."
        ),
        "settings_decider_tooltip": (
            "Modèle de décision (Decider) : évalue les actions candidates en une passe. "
            "Réutiliser le modèle de langage économise de la mémoire ; des modèles calibrés "
            "comme deem-4b affinent la confiance."
        ),
        "general_section_language": "Langue et préférences",
        "general_instructions": "Instructions personnalisées",
        "general_instructions_placeholder": "ex. Réponds brièvement en français.",
        "general_instructions_desc": "Préférences facultatives ajoutées à chaque plan et réponse.",
        "general_task_history": "Mémoriser les tâches récentes (local uniquement)",
        "general_task_history_desc": (
            "Enregistre un résumé d'une ligne par tâche et utilise les trois dernières comme "
            "contexte local."
        ),
        "general_section_behavior": "Contrôle du bureau et sécurité",
        "general_takeover": "Pause automatique au mouvement de la souris",
        "general_takeover_desc": (
            "Met la tâche en pause lorsque vous bougez la souris et reprend à l'arrêt."
        ),
        "general_confidence": "Seuil de confiance d'action",
        "general_confidence_desc": (
            "Agit automatiquement au-dessus de cette probabilité ; demande en dessous."
        ),
        "general_cursor_speed": "Temps de glissement du curseur (s)",
        "general_cursor_speed_desc": (
            "Secondes pour déplacer le curseur vers la cible (0 = instantané)."
        ),
        "general_max_steps": "Étapes max. par tâche",
        "general_max_actions": "Actions max. (0 = illimité)",
        "general_dry_run": "Simulation (planifier sans cliquer ni taper)",
        "general_dry_run_desc": "Planifie les actions sans envoyer d'entrées souris ou clavier.",
        "general_allow_risky": "Ignorer la confirmation pour les actions risquées",
        "general_allow_risky_desc": (
            "Exécute les actions sensibles sans demander d'abord. À utiliser avec prudence."
        ),
        "general_textbox_hotkey": "Raccourci pour afficher la barre",
        "general_textbox_hotkey_desc": (
            "Raccourci global pour afficher la barre flottante et activer la saisie."
        ),
        "quit": "Quitter",
        "model_downloading": "Téléchargement de {model}…",
        "model_downloading_pct": "Téléchargement de {model} ({percent} %)…",
        "model_unpacking": "Décompression de {model}…",
        "model_loading": "Chargement de {model}…",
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
        "settings_profile_balanced_desc": ("रोज़मर्रा के डेस्कटॉप कार्यों के लिए संतुलित 16 GB RAM सेटअप।"),
        "settings_profile_max_desc": ("उच्चतम सटीकता के लिए 24 GB GPU या 32 GB Apple Silicon सेटअप।"),
        "settings_profile_hermes_desc": ("अलग विज़न और निर्णय मॉडल के साथ Hermes भाषा मॉडल।"),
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
            "तेज़ स्कोरर जो सही कार्रवाई चुनता है; मेमोरी बचाने के लिए भाषा मॉडल का पुनः उपयोग कर सकता है।"
        ),
        "settings_decider_reuse": "भाषा मॉडल जैसा ही (मेमोरी बचाता है)",
        "settings_adapter": "आउटपुट प्रारूप",
        "settings_adapter_desc": "स्क्रीन मॉडल द्वारा अपेक्षित निर्देशांक प्रारूप।",
        "settings_group_favorites": "पसंदीदा",
        "settings_favorite_add": "मॉडल को पसंदीदा में पिन करें",
        "settings_favorite_remove": "मॉडल को पसंदीदा से हटाएँ",
        "settings_group_recommended_installed": "अनुशंसित (इंस्टॉल किया गया)",
        "settings_group_installed": "{runtime} में इंस्टॉल किया गया",
        "settings_group_recommended_missing": "अनुशंसित (इंस्टॉल नहीं)",
        "settings_detecting": "स्थानीय रनटाइम खोजे जा रहे हैं...",
        "settings_refresh": "ताज़ा करें",
        "settings_no_runtime": "कोई स्थानीय रनटाइम नहीं मिला",
        "settings_runtime_found": "मिला: {summary}",
        "settings_hint": (
            "अपने स्थानीय रनटाइम में इंस्टॉल किए गए मॉडल चुनें। बदलाव लागू करने के लिए localdive पुनः शुरू करें।"
        ),
        "settings_not_installed": ("यह मॉडल चुने गए रनटाइम में सूचीबद्ध नहीं है। उपयोग से पहले इसे इंस्टॉल करें।"),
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
        "settings_tab_models": "मॉडल",
        "settings_tab_audio": "ऑडियो और माइक्रोफ़ोन",
        "audio_section_devices": "डिवाइस और माइक्रोफ़ोन परीक्षण",
        "audio_section_processing": "सुनना और सिग्नल प्रोसेसिंग",
        "audio_input_device": "माइक्रोफ़ोन (इनपुट)",
        "audio_input_device_desc": (
            "चुनें कि localdive किस माइक्रोफ़ोन को सुने। सिस्टम डिफ़ॉल्ट आपके ऑपरेटिंग सिस्टम की सेटिंग मानता है।"
        ),
        "audio_output_device": "स्पीकर (आउटपुट)",
        "audio_output_device_desc": (
            "चुनें कि बोले गए उत्तर किस स्पीकर पर बजें। सिस्टम डिफ़ॉल्ट आपके ऑपरेटिंग सिस्टम की सेटिंग मानता है।"
        ),
        "audio_system_default": "सिस्टम डिफ़ॉल्ट",
        "audio_refresh_devices": "डिवाइस रीफ़्रेश करें",
        "audio_devices_unavailable": (
            "ऑडियो डिवाइस सूचीबद्ध नहीं हो सके; सिस्टम डिफ़ॉल्ट उपयोग हो रहा है।"
        ),
        "audio_mic_test": "माइक्रोफ़ोन जाँचें",
        "audio_mic_test_stop": "जाँच रोकें",
        "audio_mic_level": "इनपुट स्तर",
        "audio_mic_test_idle": "इनपुट स्तर देखने के लिए माइक्रोफ़ोन जाँचें पर क्लिक करें और बोलें।",
        "audio_mic_test_running": "सुन रहा है... अपने माइक्रोफ़ोन में बोलें।",
        "audio_mic_test_signal": "सिग्नल मिला",
        "audio_mic_test_no_signal": "कोई सिग्नल नहीं (माइक्रोफ़ोन या वॉल्यूम जाँचें)",
        "audio_mic_test_error": "माइक्रोफ़ोन परीक्षण विफल: {reason}",
        "audio_vad_idle": "शांत",
        "audio_vad_speech": "आवाज़ मिली",
        "audio_listen_mode": "सुनने का मोड",
        "audio_listen_mode_desc": (
            "हमेशा लगातार सुनता है, पुश टू टॉक शॉर्टकट दबाए रखने पर सुनता है, "
            "और बंद माइक्रोफ़ोन को अक्षम करता है।"
        ),
        "audio_listen_always": "हमेशा सुनें",
        "audio_listen_ptt": "पुश टू टॉक",
        "audio_listen_off": "बंद",
        "audio_barge_in": "उत्तर में टोकना",
        "audio_barge_in_desc": (
            "तय करता है कि बोलने पर उत्तर रुके या नहीं: ऑटो इको हटाता है, "
            "हमेशा तुरंत रोकता है, और बंद उत्तर पूरा होने तक रुकता है।"
        ),
        "audio_barge_in_auto": "ऑटो (अनुशंसित)",
        "audio_barge_in_always": "हमेशा",
        "audio_barge_in_off": "बंद",
        "audio_reply_voice": "आवाज़ में उत्तर",
        "audio_reply_voice_desc": "सेट की गई आवाज़ से उत्तर बोलकर सुनाता है।",
        "audio_agc": "ऑटोमैटिक गेन कंट्रोल (AGC)",
        "audio_agc_desc": "पृष्ठभूमि की शांति को बढ़ाए बिना धीमी आवाज़ को बढ़ाता है।",
        "audio_input_gain": "इनपुट गेन (dB)",
        "audio_input_gain_desc": "आवाज़ पहचान से पहले -12 dB से +24 dB तक मैनुअल माइक्रोफ़ोन गेन।",
        "audio_vad_threshold": "आवाज़ संवेदनशीलता (VAD सीमा)",
        "audio_vad_threshold_desc": (
            "कम मान अधिक संवेदनशील होते हैं; अधिक मान शोर से होने वाले गलत ट्रिगर कम करते हैं।"
        ),
        "audio_aec": "इको कैंसलेशन (AEC)",
        "audio_aec_desc": (
            "माइक्रोफ़ोन सिग्नल से localdive के बोले गए उत्तर हटाता है ताकि वे दोबारा सुनना चालू न करें।"
        ),
        "audio_speaker_test": "स्पीकर परीक्षण",
        "audio_speaker_test_running": "टेस्ट टोन बज रहा है...",
        "audio_speaker_test_done": "टेस्ट टोन समाप्त हुआ।",
        "audio_speaker_test_error": "स्पीकर परीक्षण विफल: {reason}",
        "audio_language": "भाषा",
        "audio_language_desc": (
            "इंटरफ़ेस, वाक् पहचान और उत्तर की आवाज़ की भाषा। सिस्टम डिफ़ॉल्ट अंग्रेज़ी वॉइस मॉडल उपयोग करता है।"
        ),
        "audio_wake_word": "वेक वर्ड",
        "audio_wake_word_placeholder": "उदा. hey computer (खाली = बंद)",
        "audio_wake_word_desc": ("हमेशा सुनें मोड में सुनने से पहले वैकल्पिक वाक्यांश। बंद करने के लिए खाली छोड़ें।"),
        "audio_ptt_hotkey": "पुश-टू-टॉक कुंजी",
        "audio_ptt_hotkey_desc": (
            "बोलने के लिए इस शॉर्टकट या एकल कुंजी (जैसे फुट पैडल के लिए f13) को दबाए रखें।"
        ),
        "audio_ptt_record": "कुंजी रिकॉर्ड करें",
        "audio_ptt_recording": "कोई कुंजी दबाएँ...",
        "audio_ptt_invalid": "अमान्य शॉर्टकट। उदाहरण: ctrl+alt+space या f13।",
        "settings_api_section": "API और प्रदाता एंडपॉइंट",
        "settings_api_provider": "प्रदाता",
        "settings_api_provider_local": "स्थानीय रनटाइम (डिफ़ॉल्ट)",
        "settings_api_provider_custom": "कस्टम OpenAI-संगत API",
        "settings_api_base_url": "API बेस URL",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API कुंजी एनवायरनमेंट वेरिएबल",
        "settings_api_key_env_placeholder": "उदा. OLLAMA_API_KEY या HF_TOKEN",
        "settings_api_key_env_desc": (
            "config.toml में केवल एनवायरनमेंट वेरिएबल का नाम सहेजता है, गुप्त कुंजी कभी नहीं।"
        ),
        "settings_api_key_set": "एनवायरनमेंट वेरिएबल सेट है",
        "settings_api_key_missing": "एनवायरनमेंट वेरिएबल सेट नहीं है",
        "settings_trace_opening": "Trace Engine खोला जा रहा है…",
        "settings_trace_code": (
            "कोड: {code}। जाँचें कि Trace Engine वही कोड दिखा रहा है, फिर वहाँ स्वीकृति दें।"
        ),
        "settings_trace_connected": "Trace Engine से जुड़ा है",
        "settings_trace_missing": (
            "Trace Engine चल नहीं रहा है। इसे {url} से इंस्टॉल करें, खोलें, फिर दोबारा कोशिश करें।"
        ),
        "settings_trace_denied": "Trace Engine में अनुरोध अस्वीकार किया गया।",
        "settings_trace_failed": "Trace Engine कनेक्ट नहीं हुआ। दोबारा कोशिश करें।",
        "settings_api_key_literal_warning": (
            "गुप्त मान नहीं, बल्कि एनवायरनमेंट वेरिएबल का नाम लिखें (जैसे OPENAI_API_KEY)।"
        ),
        "settings_api_remote_warning": ("रिमोट एंडपॉइंट: स्क्रीनशॉट और टेक्स्ट {host} पर भेजे जाएंगे।"),
        "settings_saved_restart_prompt": (
            "सेटिंग्स सहेजी गईं। बदलाव लागू करने के लिए अभी localdive पुनः आरंभ करें?"
        ),
        "settings_restart_now": "अभी पुनः आरंभ करें",
        "settings_restart_later": "बाद में",
        "settings_tab_general": "सामान्य",
        "settings_profile_tooltip": (
            "प्रोफ़ाइल आपकी RAM/VRAM के अनुसार भाषा, विज़न और निर्णय मॉडल चुनते हैं (tiny, "
            "balanced, max और lmstudio-*/mlx-*)।"
        ),
        "settings_brain_tooltip": "भाषा मॉडल (Brain): उत्तर लिखता है और कार्यों की योजना बनाता है।",
        "settings_eyes_tooltip": (
            "स्क्रीन मॉडल (Eyes): स्क्रीनशॉट पर बटन और निर्देशांक खोजता है। Deixis के लिए "
            "deixis, Holo के लिए holo या सामान्य विज़न मॉडल के लिए generic-json चुनें।"
        ),
        "settings_adapter_tooltip": ("स्क्रीन मॉडल का कोऑर्डिनेट फ़ॉर्मेट: deixis, holo या generic-json।"),
        "settings_decider_tooltip": (
            "निर्णय मॉडल (Decider): एक पास में संभावित कार्रवाइयों को स्कोर करता है। भाषा मॉडल "
            "का पुनः उपयोग मेमोरी बचाता है।"
        ),
        "general_section_language": "भाषा और प्राथमिकताएँ",
        "general_instructions": "कस्टम निर्देश",
        "general_instructions_placeholder": "उदा. संक्षिप्त उत्तर दें।",
        "general_instructions_desc": "हर योजना और उत्तर में जोड़ी जाने वाली वैकल्पिक प्राथमिकताएँ।",
        "general_task_history": "हाल के कार्य याद रखें (केवल स्थानीय)",
        "general_task_history_desc": (
            "पूर्ण कार्यों का एक-पंक्ति सारांश रखता है और अंतिम तीन को स्थानीय संदर्भ में भेजता है।"
        ),
        "general_section_behavior": "डेस्कटॉप नियंत्रण और सुरक्षा",
        "general_takeover": "माउस हिलने पर स्वचालित रूप से रोकें",
        "general_takeover_desc": ("माउस हिलाने पर कार्य रोकता है और स्थिर होने पर फिर से शुरू करता है।"),
        "general_confidence": "कार्रवाई विश्वास सीमा",
        "general_confidence_desc": ("इस संभावना या उससे ऊपर स्वतः कार्य करता है; नीचे होने पर पूछता है।"),
        "general_cursor_speed": "कर्सर गति समय (से.)",
        "general_cursor_speed_desc": "लक्ष्य तक कर्सर जाने का समय (0 = तुरंत)।",
        "general_max_steps": "प्रति कार्य अधिकतम चरण",
        "general_max_actions": "अधिकतम कार्रवाइयाँ (0 = असीमित)",
        "general_dry_run": "ड्राई रन (क्लिक या टाइप किए बिना योजना)",
        "general_dry_run_desc": "वास्तविक माउस या कीबोर्ड इनपुट भेजे बिना योजना बनाता है।",
        "general_allow_risky": "जोखिम भरी कार्रवाइयों के लिए पुष्टि छोड़ें",
        "general_allow_risky_desc": ("बिना पूछे संवेदनशील कार्रवाइयाँ चलाता है। सावधानी से उपयोग करें।"),
        "general_textbox_hotkey": "बार दिखाने का शॉर्टकट",
        "general_textbox_hotkey_desc": (
            "फ्लोटिंग बार को सामने लाने और टेक्स्ट बॉक्स पर फ़ोकस करने का ग्लोबल शॉर्टकट।"
        ),
        "quit": "बाहर निकलें",
        "model_downloading": "{model} डाउनलोड हो रहा है…",
        "model_downloading_pct": "{model} डाउनलोड हो रहा है ({percent}%)…",
        "model_unpacking": "{model} अनपैक हो रहा है…",
        "model_loading": "{model} लोड हो रहा है…",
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
        "settings_group_favorites": "Preferiti",
        "settings_favorite_add": "Aggiungi modello ai preferiti",
        "settings_favorite_remove": "Rimuovi modello dai preferiti",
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
            "Questo modello non è presente nel runtime selezionato. Installalo prima di usarlo."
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
            "Impostazioni salvate. Riavvia localdive per applicare le modifiche ai modelli."
        ),
        "settings_tab_models": "Modelli",
        "settings_tab_audio": "Audio e microfono",
        "audio_section_devices": "Dispositivi e test microfono",
        "audio_section_processing": "Ascolto ed elaborazione segnale",
        "audio_input_device": "Microfono (ingresso)",
        "audio_input_device_desc": (
            "Scegli il microfono ascoltato da localdive. "
            "Predefinito di sistema segue il sistema operativo."
        ),
        "audio_output_device": "Altoparlante (uscita)",
        "audio_output_device_desc": (
            "Scegli l’altoparlante per le risposte vocali. "
            "Predefinito di sistema segue il sistema operativo."
        ),
        "audio_system_default": "Predefinito di sistema",
        "audio_refresh_devices": "Aggiorna dispositivi",
        "audio_devices_unavailable": (
            "Impossibile elencare i dispositivi audio; uso il predefinito di sistema."
        ),
        "audio_mic_test": "Prova microfono",
        "audio_mic_test_stop": "Ferma prova",
        "audio_mic_level": "Livello ingresso",
        "audio_mic_test_idle": "Fai clic su Prova microfono e parla per verificare il livello.",
        "audio_mic_test_running": "In ascolto... Parla nel microfono.",
        "audio_mic_test_signal": "Segnale rilevato",
        "audio_mic_test_no_signal": "Nessun segnale (controlla microfono o volume)",
        "audio_mic_test_error": "Test del microfono non riuscito: {reason}",
        "audio_vad_idle": "Silenzio",
        "audio_vad_speech": "Voce rilevata",
        "audio_listen_mode": "Modalità di ascolto",
        "audio_listen_mode_desc": (
            "Sempre ascolta di continuo, premi per parlare ascolta mentre tieni premuta "
            "la scorciatoia, e disattivato spegne il microfono."
        ),
        "audio_listen_always": "Ascolto continuo",
        "audio_listen_ptt": "Premi per parlare",
        "audio_listen_off": "Disattivato",
        "audio_barge_in": "Interruzione vocale",
        "audio_barge_in_desc": (
            "Stabilisce se la voce interrompe le risposte: auto filtra l’eco, "
            "sempre interrompe subito, disattivato attende la fine."
        ),
        "audio_barge_in_auto": "Auto (consigliato)",
        "audio_barge_in_always": "Sempre",
        "audio_barge_in_off": "Disattivato",
        "audio_reply_voice": "Risposte vocali",
        "audio_reply_voice_desc": "Legge le risposte ad alta voce con la voce configurata.",
        "audio_agc": "Controllo automatico del guadagno (AGC)",
        "audio_agc_desc": (
            "Amplifica automaticamente le voci basse senza alzare il silenzio di fondo."
        ),
        "audio_input_gain": "Guadagno ingresso (dB)",
        "audio_input_gain_desc": (
            "Amplificazione manuale del microfono da -12 dB a +24 dB prima del rilevamento."
        ),
        "audio_vad_threshold": "Sensibilità vocale (soglia VAD)",
        "audio_vad_threshold_desc": (
            "Valori più bassi sono più sensibili; "
            "valori più alti riducono falsi avvii dovuti al rumore."
        ),
        "audio_aec": "Cancellazione eco (AEC)",
        "audio_aec_desc": (
            "Rimuove le risposte vocali di localdive dal segnale del microfono "
            "per evitare attivazioni indesiderate."
        ),
        "audio_speaker_test": "Testa altoparlante",
        "audio_speaker_test_running": "Riproduzione tono di prova...",
        "audio_speaker_test_done": "Tono di prova terminato.",
        "audio_speaker_test_error": "Test altoparlante non riuscito: {reason}",
        "audio_language": "Lingua",
        "audio_language_desc": (
            "Lingua di interfaccia, riconoscimento vocale e voce di risposta. Predefinito di "
            "sistema usa i modelli vocali inglesi."
        ),
        "audio_wake_word": "Parola di attivazione",
        "audio_wake_word_placeholder": "es. hey computer (vuoto = disattivo)",
        "audio_wake_word_desc": (
            "Frase opzionale richiesta prima dell'ascolto in modalità Sempre. Lascia vuoto per "
            "disattivare."
        ),
        "audio_ptt_hotkey": "Tasto premi-per-parlare",
        "audio_ptt_hotkey_desc": (
            "Tieni premuta questa scorciatoia o tasto singolo (come f13 per un pedale) per parlare."
        ),
        "audio_ptt_record": "Registra tasto",
        "audio_ptt_recording": "Premi un tasto...",
        "audio_ptt_invalid": "Scorciatoia non valida. Esempio: ctrl+alt+space o f13.",
        "settings_api_section": "Endpoint API e provider",
        "settings_api_provider": "Provider",
        "settings_api_provider_local": "Runtime locale (predefinito)",
        "settings_api_provider_custom": "API personalizzata compatibile OpenAI",
        "settings_api_base_url": "URL base API",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "Variabile d'ambiente chiave API",
        "settings_api_key_env_placeholder": "es. OLLAMA_API_KEY o HF_TOKEN",
        "settings_api_key_env_desc": (
            "Salva solo il nome della variabile d'ambiente in config.toml, mai la chiave segreta."
        ),
        "settings_api_key_set": "Variabile d'ambiente impostata",
        "settings_api_key_missing": "Variabile d'ambiente non impostata",
        "settings_trace_opening": "Apertura di Trace Engine…",
        "settings_trace_code": (
            "Codice: {code}. Controlla che Trace Engine mostri lo stesso codice, poi approvalo lì."
        ),
        "settings_trace_connected": "Connesso a Trace Engine",
        "settings_trace_missing": (
            "Trace Engine non è in esecuzione. Installalo da {url}, aprilo e riprova."
        ),
        "settings_trace_denied": "La richiesta è stata rifiutata in Trace Engine.",
        "settings_trace_failed": "Trace Engine non si è connesso. Riprova.",
        "settings_api_key_literal_warning": (
            "Inserisci il nome di una variabile d'ambiente (es. OPENAI_API_KEY), non il valore "
            "segreto."
        ),
        "settings_api_remote_warning": (
            "Endpoint remoto: schermate e testo verranno inviati a {host}."
        ),
        "settings_saved_restart_prompt": (
            "Impostazioni salvate. Riavviare localdive ora per applicare le modifiche?"
        ),
        "settings_restart_now": "Riavvia ora",
        "settings_restart_later": "Più tardi",
        "settings_tab_general": "Generale",
        "settings_profile_tooltip": (
            "I profili combinano modelli di linguaggio, visione e decisione per la tua RAM/VRAM "
            "(tiny: 8 GB, balanced: 16 GB, max: 24 GB+ GPU, più lmstudio-* e mlx-*)."
        ),
        "settings_brain_tooltip": (
            "Modello linguistico (Brain): scrive risposte e pianifica attività. Un modello con "
            "visione può essere riutilizzato anche come decisore."
        ),
        "settings_eyes_tooltip": (
            "Modello schermo (Eyes): individua pulsanti e coordinate sugli screenshot. Usa "
            "deixis per Deixis, holo per Holo o generic-json per modelli di visione generici."
        ),
        "settings_adapter_tooltip": (
            "Formato coordinate del modello schermo: deixis, holo o generic-json."
        ),
        "settings_decider_tooltip": (
            "Modello di decisione (Decider): valuta le azioni candidate in un passaggio. "
            "Riutilizzare il modello linguistico risparmia memoria; modelli calibrati come "
            "deem-4b affinano la confidenza."
        ),
        "general_section_language": "Lingua e preferenze",
        "general_instructions": "Istruzioni personalizzate",
        "general_instructions_placeholder": "es. Rispondi brevemente in italiano.",
        "general_instructions_desc": "Preferenze opzionali aggiunte a ogni piano e risposta.",
        "general_task_history": "Ricorda attività recenti (solo locale)",
        "general_task_history_desc": (
            "Salva un riepilogo di una riga per attività e usa le ultime tre come contesto locale."
        ),
        "general_section_behavior": "Controllo desktop e sicurezza",
        "general_takeover": "Pausa automatica al movimento del mouse",
        "general_takeover_desc": (
            "Mette in pausa l'attività quando muovi il mouse e riprende quando ti fermi."
        ),
        "general_confidence": "Soglia di confidenza azione",
        "general_confidence_desc": (
            "Agisce automaticamente a questa probabilità o superiore; chiede al di sotto."
        ),
        "general_cursor_speed": "Durata scorrimento cursore (s)",
        "general_cursor_speed_desc": (
            "Secondi impiegati dal puntatore per raggiungere il bersaglio (0 = istantaneo)."
        ),
        "general_max_steps": "Passi max per attività",
        "general_max_actions": "Azioni max (0 = illimitato)",
        "general_dry_run": "Prova a secco (pianifica senza cliccare né digitare)",
        "general_dry_run_desc": (
            "Pianifica le azioni senza inviare input reali di mouse o tastiera."
        ),
        "general_allow_risky": "Salta conferma per azioni rischiose",
        "general_allow_risky_desc": (
            "Esegue azioni sensibili senza chiedere prima. Usare con cautela."
        ),
        "general_textbox_hotkey": "Scorciatoia mostra barra",
        "general_textbox_hotkey_desc": (
            "Scorciatoia globale per portare in primo piano la barra e attivare il testo."
        ),
        "quit": "Esci",
        "model_downloading": "Download di {model}…",
        "model_downloading_pct": "Download di {model} ({percent}%)…",
        "model_unpacking": "Estrazione di {model}…",
        "model_loading": "Caricamento di {model}…",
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
        "settings_group_favorites": "お気に入り",
        "settings_favorite_add": "モデルをお気に入りに固定",
        "settings_favorite_remove": "モデルをお気に入りから解除",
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
            "選択したランタイムにこのモデルはありません。使用前にインストールしてください。"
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
            "設定を保存しました。モデルの変更を適用するにはlocaldiveを再起動してください。"
        ),
        "settings_tab_models": "モデル",
        "settings_tab_audio": "オーディオとマイク",
        "audio_section_devices": "デバイスとマイクテスト",
        "audio_section_processing": "聞き取りと信号処理",
        "audio_input_device": "マイク (入力)",
        "audio_input_device_desc": (
            "localdiveが聞き取るマイクを選びます。システム既定はOSの設定に従います。"
        ),
        "audio_output_device": "スピーカー (出力)",
        "audio_output_device_desc": (
            "音声回答を再生するスピーカーを選びます。システム既定はOSの設定に従います。"
        ),
        "audio_system_default": "システム既定",
        "audio_refresh_devices": "デバイスを更新",
        "audio_devices_unavailable": (
            "オーディオデバイスを取得できませんでした。システム既定を使用します。"
        ),
        "audio_mic_test": "マイクをテスト",
        "audio_mic_test_stop": "テストを停止",
        "audio_mic_level": "入力レベル",
        "audio_mic_test_idle": "マイクをテストを押して話し、入力レベルを確認してください。",
        "audio_mic_test_running": "聞き取り中... マイクに向かって話してください。",
        "audio_mic_test_signal": "信号を検出しました",
        "audio_mic_test_no_signal": "信号がありません (マイクや音量を確認してください)",
        "audio_mic_test_error": "マイクテストに失敗しました: {reason}",
        "audio_vad_idle": "静か",
        "audio_vad_speech": "音声を検出",
        "audio_listen_mode": "聞き取りモード",
        "audio_listen_mode_desc": (
            "常時聞き取りは連続して待機し、プッシュトゥトークはショートカット押下中のみ聞き取り、"
            "オフはマイク入力を無効にします。"
        ),
        "audio_listen_always": "常時聞き取り",
        "audio_listen_ptt": "プッシュトゥトーク",
        "audio_listen_off": "オフ",
        "audio_barge_in": "割り込み (バージイン)",
        "audio_barge_in_desc": (
            "発話で音声回答を中断するか選びます: 自動はエコーを抑え、"
            "常時は即座に中断し、オフは回答終了まで待ちます。"
        ),
        "audio_barge_in_auto": "自動 (推奨)",
        "audio_barge_in_always": "常時",
        "audio_barge_in_off": "オフ",
        "audio_reply_voice": "音声回答",
        "audio_reply_voice_desc": "設定された音声合成で回答を読み上げます。",
        "audio_agc": "自動ゲイン制御 (AGC)",
        "audio_agc_desc": "無音時のノイズを抑えつつ、小さな声を自動で増幅します。",
        "audio_input_gain": "入力ゲイン (dB)",
        "audio_input_gain_desc": "音声検出前に適用する手動マイク増幅量 (-12 dB から +24 dB)。",
        "audio_vad_threshold": "音声感度 (VADしきい値)",
        "audio_vad_threshold_desc": (
            "低い値ほど敏感になり、高い値ほど環境音による誤検出を減らします。"
        ),
        "audio_aec": "エコーキャンセル (AEC)",
        "audio_aec_desc": "localdiveの音声回答をマイク信号から除去し、再反応を防ぎます。",
        "audio_speaker_test": "スピーカーをテスト",
        "audio_speaker_test_running": "テスト音を再生中...",
        "audio_speaker_test_done": "テスト音の再生が完了しました。",
        "audio_speaker_test_error": "スピーカーテストに失敗しました: {reason}",
        "audio_language": "言語",
        "audio_language_desc": (
            "UI、音声認識、応答音声の言語。システム既定では英語の音声モデルを使用します。"
        ),
        "audio_wake_word": "ウェイクワード",
        "audio_wake_word_placeholder": "例: hey computer (空欄 = オフ)",
        "audio_wake_word_desc": (
            "常時リスニング時に聞き取りを開始するための任意のフレーズ。空欄で無効になります。"
        ),
        "audio_ptt_hotkey": "プッシュトゥトークキー",
        "audio_ptt_hotkey_desc": (
            "話す間このショートカットまたは単一キー (フットペダル用の f13 など) を押し続けます。"
        ),
        "audio_ptt_record": "キーを記録",
        "audio_ptt_recording": "キーを押してください...",
        "audio_ptt_invalid": "無効なショートカットです。例: ctrl+alt+space または f13。",
        "settings_api_section": "API とプロバイダーのエンドポイント",
        "settings_api_provider": "プロバイダー",
        "settings_api_provider_local": "ローカルランタイム (既定)",
        "settings_api_provider_custom": "カスタム OpenAI 互換 API",
        "settings_api_base_url": "API ベース URL",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API キーの環境変数名",
        "settings_api_key_env_placeholder": "例: OLLAMA_API_KEY または HF_TOKEN",
        "settings_api_key_env_desc": (
            "config.toml には環境変数名のみを保存し、シークレットキー自体は保存しません。"
        ),
        "settings_api_key_set": "環境変数が設定されています",
        "settings_api_key_missing": "環境変数が設定されていません",
        "settings_trace_opening": "Trace Engine を開いています…",
        "settings_trace_code": (
            "コード: {code}。Trace Engine "
            "に同じコードが表示されていることを確認し、そこで承認してください。"
        ),
        "settings_trace_connected": "Trace Engine に接続済み",
        "settings_trace_missing": (
            "Trace Engine が起動していません。{url} "
            "からインストールして開き、もう一度お試しください。"
        ),
        "settings_trace_denied": "Trace Engine でリクエストが拒否されました。",
        "settings_trace_failed": "Trace Engine に接続できませんでした。もう一度お試しください。",
        "settings_api_key_literal_warning": (
            "シークレットの値ではなく環境変数名 (例: OPENAI_API_KEY) を入力してください。"
        ),
        "settings_api_remote_warning": (
            "リモートエンドポイント: スクリーンショットとテキストが {host} に送信されます。"
        ),
        "settings_saved_restart_prompt": (
            "設定を保存しました。変更を適用するために今すぐ localdive を再起動しますか？"
        ),
        "settings_restart_now": "今すぐ再起動",
        "settings_restart_later": "後で",
        "settings_tab_general": "一般",
        "settings_profile_tooltip": (
            "プロファイルは RAM/VRAM に合わせた言語・視覚・判断モデルの組み合わせです (tiny: 8 "
            "GB, balanced: 16 GB, max: 24 GB+ GPU, lmstudio-*, mlx-*)。"
        ),
        "settings_brain_tooltip": (
            "言語モデル (Brain): 応答や入力テキストの作成、タスク計画を担当します。視覚対応モデ"
            "ルは判断モデルとしても共用できます。"
        ),
        "settings_eyes_tooltip": (
            "画面・ゲームモデル (Eyes): スクリーンショット上のボタン位置を特定します。Deixis "
            "には deixis、Holo には holo、汎用 VLM には generic-json を選びます。"
        ),
        "settings_adapter_tooltip": (
            "画面モデルが出力する座標形式: deixis、holo、または generic-json。"
        ),
        "settings_decider_tooltip": (
            "行動判断モデル (Decider): 候補アクションの確率を 1 "
            "回の推論で評価します。言語モデルと共用するとメモリを節約でき、deem-4b "
            "などの校正済みモデルは信頼度精度を高めます。"
        ),
        "general_section_language": "言語と設定",
        "general_instructions": "カスタム指示",
        "general_instructions_placeholder": "例: 日本語で簡潔に答えてください。",
        "general_instructions_desc": "すべての計画と応答に追加される任意の指示です。",
        "general_task_history": "最近のタスクを記憶する (ローカルのみ)",
        "general_task_history_desc": (
            "完了したタスクの 1 行要約を保存し、直近 3 件をローカル文脈として使用します。"
        ),
        "general_section_behavior": "デスクトップ操作と安全性",
        "general_takeover": "マウス移動時に自動一時停止",
        "general_takeover_desc": "マウスを動かすとタスクを一時停止し、静止すると再開します。",
        "general_confidence": "アクション信頼度のしきい値",
        "general_confidence_desc": "この確率以上なら自動実行し、未満なら確認を求めます。",
        "general_cursor_speed": "カーソル移動時間 (秒)",
        "general_cursor_speed_desc": "ポインターが目標へ移動する秒数 (0 で即時移動)。",
        "general_max_steps": "タスクあたりの最大ステップ数",
        "general_max_actions": "最大アクション数 (0 = 無制限)",
        "general_dry_run": "ドライラン (クリック・入力なしで計画のみ)",
        "general_dry_run_desc": "実際のマウスやキーボード入力を送らずに計画のみを行います。",
        "general_allow_risky": "リスクのある操作の確認をスキップ",
        "general_allow_risky_desc": "確認なしで重要な操作を実行します。注意して使用してください。",
        "general_textbox_hotkey": "バー表示ショートカット",
        "general_textbox_hotkey_desc": (
            "フローティングバーを前面に出し入力欄にフォーカスするショートカット。"
        ),
        "quit": "終了",
        "model_downloading": "{model} をダウンロード中…",
        "model_downloading_pct": "{model} をダウンロード中 ({percent}%)…",
        "model_unpacking": "{model} を展開中…",
        "model_loading": "{model} を読み込み中…",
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
        "settings_group_favorites": "즐겨찾기",
        "settings_favorite_add": "모델을 즐겨찾기에 고정",
        "settings_favorite_remove": "즐겨찾기에서 모델 제거",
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
            "설정을 저장했습니다. 모델 변경 사항을 적용하려면 localdive를 다시 시작하세요."
        ),
        "settings_tab_models": "모델",
        "settings_tab_audio": "오디오 및 마이크",
        "audio_section_devices": "장치 및 마이크 테스트",
        "audio_section_processing": "듣기 및 신호 처리",
        "audio_input_device": "마이크 (입력)",
        "audio_input_device_desc": (
            "localdive가 사용할 마이크를 선택합니다. 시스템 기본값은 운영체제 설정을 따릅니다."
        ),
        "audio_output_device": "스피커 (출력)",
        "audio_output_device_desc": (
            "음성 답변을 재생할 스피커를 선택합니다. 시스템 기본값은 운영체제 설정을 따릅니다."
        ),
        "audio_system_default": "시스템 기본값",
        "audio_refresh_devices": "장치 새로 고침",
        "audio_devices_unavailable": (
            "오디오 장치 목록을 불러올 수 없어 시스템 기본값을 사용합니다."
        ),
        "audio_mic_test": "마이크 테스트",
        "audio_mic_test_stop": "테스트 중지",
        "audio_mic_level": "입력 레벨",
        "audio_mic_test_idle": "마이크 테스트를 누르고 말해 입력 레벨을 확인하세요.",
        "audio_mic_test_running": "듣는 중... 마이크에 대고 말씀하세요.",
        "audio_mic_test_signal": "신호 감지됨",
        "audio_mic_test_no_signal": "신호 없음 (마이크나 볼륨을 확인하세요)",
        "audio_mic_test_error": "마이크 테스트 실패: {reason}",
        "audio_vad_idle": "조용함",
        "audio_vad_speech": "음성 감지됨",
        "audio_listen_mode": "듣기 모드",
        "audio_listen_mode_desc": (
            "항상은 계속 듣고, 눌러서 말하기는 단축키를 누르는 동안만 들으며, "
            "끄기는 마이크 입력을 비활성화합니다."
        ),
        "audio_listen_always": "항상 듣기",
        "audio_listen_ptt": "눌러서 말하기",
        "audio_listen_off": "끄기",
        "audio_barge_in": "말 끼어들기",
        "audio_barge_in_desc": (
            "말할 때 음성 답변을 중단할지 제어합니다: 자동은 스피커 에코를 걸러내고, "
            "항상은 즉시 중단하며, 끄기는 답변이 끝날 때까지 기다립니다."
        ),
        "audio_barge_in_auto": "자동 (권장)",
        "audio_barge_in_always": "항상",
        "audio_barge_in_off": "끄기",
        "audio_reply_voice": "음성 답변",
        "audio_reply_voice_desc": "설정된 음성 합성기로 답변을 읽어 줍니다.",
        "audio_agc": "자동 게인 제어 (AGC)",
        "audio_agc_desc": "배경 정적은 증폭하지 않으면서 작은 목소리를 자동으로 키웁니다.",
        "audio_input_gain": "입력 게인 (dB)",
        "audio_input_gain_desc": "음성 감지 전에 적용되는 수동 마이크 증폭 (-12 dB ~ +24 dB).",
        "audio_vad_threshold": "음성 민감도 (VAD 임계값)",
        "audio_vad_threshold_desc": (
            "값이 낮을수록 민감해지고, 높을수록 주변 소음 오작동이 줄어듭니다."
        ),
        "audio_aec": "에코 제거 (AEC)",
        "audio_aec_desc": (
            "마이크 신호에서 localdive의 음성 답변을 제거해 다시 감지되지 않게 합니다."
        ),
        "audio_speaker_test": "스피커 테스트",
        "audio_speaker_test_running": "테스트 톤 재생 중...",
        "audio_speaker_test_done": "테스트 톤 재생 완료.",
        "audio_speaker_test_error": "스피커 테스트 실패: {reason}",
        "audio_language": "언어",
        "audio_language_desc": (
            "인터페이스, 음성 인식 및 응답 음성 언어. 시스템 기본값은 영어 음성 모델을 사용합니다."
        ),
        "audio_wake_word": "호출어 (Wake word)",
        "audio_wake_word_placeholder": "예: hey computer (비워 두면 끔)",
        "audio_wake_word_desc": (
            "항상 듣기 모드에서 듣기 전에 필요한 선택적 문구입니다. 비워 두면 비활성화됩니다."
        ),
        "audio_ptt_hotkey": "푸시-투-토크 키",
        "audio_ptt_hotkey_desc": (
            "말할 때 이 단축키 또는 단일 키(풋 페달용 f13 등)를 누르고 있으세요."
        ),
        "audio_ptt_record": "키 녹화",
        "audio_ptt_recording": "키를 누르세요...",
        "audio_ptt_invalid": "유효하지 않은 단축키입니다. 예: ctrl+alt+space 또는 f13.",
        "settings_api_section": "API 및 공급자 엔드포인트",
        "settings_api_provider": "공급자",
        "settings_api_provider_local": "로컬 런타임 (기본값)",
        "settings_api_provider_custom": "사용자 지정 OpenAI 호환 API",
        "settings_api_base_url": "API 기본 URL",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API 키 환경 변수",
        "settings_api_key_env_placeholder": "예: OLLAMA_API_KEY 또는 HF_TOKEN",
        "settings_api_key_env_desc": "config.toml에는 비밀 키가 아닌 환경 변수 이름만 저장합니다.",
        "settings_api_key_set": "환경 변수가 설정됨",
        "settings_api_key_missing": "환경 변수가 설정되지 않음",
        "settings_trace_opening": "Trace Engine 여는 중…",
        "settings_trace_code": (
            "코드: {code}. Trace Engine에 같은 코드가 표시되는지 확인한 다음 그곳에서 승인하세요."
        ),
        "settings_trace_connected": "Trace Engine에 연결됨",
        "settings_trace_missing": (
            "Trace Engine이 실행 중이 아닙니다. {url}에서 설치하고 연 다음 다시 시도하세요."
        ),
        "settings_trace_denied": "Trace Engine에서 요청이 거부되었습니다.",
        "settings_trace_failed": "Trace Engine에 연결하지 못했습니다. 다시 시도하세요.",
        "settings_api_key_literal_warning": (
            "비밀 값 자체가 아니라 환경 변수 이름(예: OPENAI_API_KEY)을 입력하세요."
        ),
        "settings_api_remote_warning": (
            "원격 엔드포인트: 스크린샷과 텍스트가 {host}(으)로 전송됩니다."
        ),
        "settings_saved_restart_prompt": (
            "설정이 저장되었습니다. 변경 사항을 적용하려면 지금 localdive를 재시작할까요?"
        ),
        "settings_restart_now": "지금 재시작",
        "settings_restart_later": "나중에",
        "settings_tab_general": "일반",
        "settings_profile_tooltip": (
            "프로필은 RAM/VRAM에 맞는 언어, 비전, 결정 모델 조합을 선택합니다 (tiny: 8GB, "
            "balanced: 16GB, max: 24GB+ GPU 및 lmstudio-*/mlx-*)."
        ),
        "settings_brain_tooltip": (
            "언어 모델(Brain): 응답 작성, 입력 텍스트 생성 및 작업 계획을 담당합니다. 비전 지원 "
            "모델은 결정 모델로 함께 사용할 수 있습니다."
        ),
        "settings_eyes_tooltip": (
            "화면 모델(Eyes): 스크린샷에서 버튼과 좌표를 찾습니다. Deixis는 deixis, Holo는 "
            "holo, 일반 비전 모델은 generic-json을 사용합니다."
        ),
        "settings_adapter_tooltip": (
            "화면 모델이 반환하는 좌표 형식: deixis, holo 또는 generic-json."
        ),
        "settings_decider_tooltip": (
            "결정 모델(Decider): 후보 작업 옵션을 한 번의 추론으로 점수화합니다. 언어 모델과 "
            "공유하면 메모리를 절약하며, deem-4b 같은 보정 모델은 신뢰도를 높입니다."
        ),
        "general_section_language": "언어 및 환경설정",
        "general_instructions": "사용자 지정 지침",
        "general_instructions_placeholder": "예: 한국어로 간단히 답해 주세요.",
        "general_instructions_desc": "모든 계획과 응답에 추가되는 선택적 지침입니다.",
        "general_task_history": "최근 작업 기억하기 (로컬 전용)",
        "general_task_history_desc": (
            "완료된 작업의 한 줄 요약을 저장하고 최근 3개를 로컬 문맥으로 전달합니다."
        ),
        "general_section_behavior": "데스크톱 제어 및 안전",
        "general_takeover": "마우스 이동 시 자동 일시 중지",
        "general_takeover_desc": "마우스를 움직이면 작업을 일시 중지하고 멈추면 재개합니다.",
        "general_confidence": "작업 신뢰도 임계값",
        "general_confidence_desc": "이 확률 이상이면 자동 실행하고, 미만이면 먼저 묻습니다.",
        "general_cursor_speed": "커서 이동 시간(초)",
        "general_cursor_speed_desc": "포인터가 대상으로 이동하는 시간(0 = 즉시 이동).",
        "general_max_steps": "작업당 최대 단계",
        "general_max_actions": "최대 작업 수 (0 = 무제한)",
        "general_dry_run": "시뮬레이션 (클릭·입력 없이 계획만)",
        "general_dry_run_desc": "실제 마우스나 키보드 입력을 보내지 않고 계획만 세웁니다.",
        "general_allow_risky": "위험한 작업 확인 건너뛰기",
        "general_allow_risky_desc": "묻지 않고 민감한 작업을 실행합니다. 주의해서 사용하세요.",
        "general_textbox_hotkey": "표시줄 열기 단축키",
        "general_textbox_hotkey_desc": (
            "플로팅 바를 앞으로 가져오고 입력창에 포커스하는 전역 단축키."
        ),
        "quit": "종료",
        "model_downloading": "{model} 다운로드 중…",
        "model_downloading_pct": "{model} 다운로드 중 ({percent}%)…",
        "model_unpacking": "{model} 압축 해제 중…",
        "model_loading": "{model} 불러오는 중…",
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
        "settings_group_favorites": "Favoritos",
        "settings_favorite_add": "Fixar modelo nos favoritos",
        "settings_favorite_remove": "Remover modelo dos favoritos",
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
            "Este modelo não está listado no runtime selecionado. Instale-o antes de usar."
        ),
        "settings_save": "Salvar",
        "settings_cancel": "Cancelar",
        "settings_test": "Testar modelos",
        "settings_test_hint": ("Testa suas escolhas atuais sem alterar a configuração salva."),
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
            "Configurações salvas. Reinicie o localdive para aplicar as alterações de modelo."
        ),
        "settings_tab_models": "Modelos",
        "settings_tab_audio": "Áudio e microfone",
        "audio_section_devices": "Dispositivos e teste de microfone",
        "audio_section_processing": "Escuta e processamento de sinal",
        "audio_input_device": "Microfone (entrada)",
        "audio_input_device_desc": (
            "Escolha qual microfone o localdive ouve. "
            "Padrão do sistema segue o sistema operacional."
        ),
        "audio_output_device": "Alto-falante (saída)",
        "audio_output_device_desc": (
            "Escolha qual alto-falante reproduz as respostas por voz. "
            "Padrão do sistema segue o sistema operacional."
        ),
        "audio_system_default": "Padrão do sistema",
        "audio_refresh_devices": "Atualizar dispositivos",
        "audio_devices_unavailable": (
            "Não foi possível listar dispositivos de áudio; usando o padrão do sistema."
        ),
        "audio_mic_test": "Testar microfone",
        "audio_mic_test_stop": "Parar teste",
        "audio_mic_level": "Nível de entrada",
        "audio_mic_test_idle": (
            "Clique em Testar microfone e fale para conferir o nível de entrada."
        ),
        "audio_mic_test_running": "Ouvindo... Fale no seu microfone.",
        "audio_mic_test_signal": "Sinal detectado",
        "audio_mic_test_no_signal": "Sem sinal (verifique o microfone ou o volume)",
        "audio_mic_test_error": "Falha no teste do microfone: {reason}",
        "audio_vad_idle": "Silêncio",
        "audio_vad_speech": "Fala detectada",
        "audio_listen_mode": "Modo de escuta",
        "audio_listen_mode_desc": (
            "Sempre ouve continuamente, pressionar para falar ouve enquanto segura o atalho "
            "e desativado desliga o microfone."
        ),
        "audio_listen_always": "Sempre ouvindo",
        "audio_listen_ptt": "Pressionar para falar",
        "audio_listen_off": "Desativado",
        "audio_barge_in": "Interrupção por voz",
        "audio_barge_in_desc": (
            "Controla se falar interrompe respostas faladas: automático filtra o eco, "
            "sempre interrompe na hora e desativado aguarda terminar."
        ),
        "audio_barge_in_auto": "Automático (recomendado)",
        "audio_barge_in_always": "Sempre",
        "audio_barge_in_off": "Desativado",
        "audio_reply_voice": "Respostas faladas",
        "audio_reply_voice_desc": "Lê as respostas em voz alta com a voz configurada.",
        "audio_agc": "Controle automático de ganho (AGC)",
        "audio_agc_desc": (
            "Aumenta automaticamente vozes baixas sem amplificar o silêncio de fundo."
        ),
        "audio_input_gain": "Ganho de entrada (dB)",
        "audio_input_gain_desc": (
            "Ganho manual do microfone de -12 dB a +24 dB aplicado antes da detecção de voz."
        ),
        "audio_vad_threshold": "Sensibilidade de voz (limiar VAD)",
        "audio_vad_threshold_desc": (
            "Valores menores aumentam a sensibilidade; "
            "valores maiores reduzem disparos falsos por ruído."
        ),
        "audio_aec": "Cancelamento de eco (AEC)",
        "audio_aec_desc": (
            "Remove as respostas faladas do localdive do sinal do microfone para evitar reativação."
        ),
        "audio_speaker_test": "Testar alto-falante",
        "audio_speaker_test_running": "Reproduzindo tom de teste...",
        "audio_speaker_test_done": "Tom de teste concluído.",
        "audio_speaker_test_error": "Falha no teste do alto-falante: {reason}",
        "audio_language": "Idioma",
        "audio_language_desc": (
            "Idioma da interface, reconhecimento de voz e voz de resposta. Padrão do sistema "
            "usa modelos de voz em inglês."
        ),
        "audio_wake_word": "Palavra de ativação",
        "audio_wake_word_placeholder": "ex. hey computer (vazio = desativado)",
        "audio_wake_word_desc": (
            "Frase opcional exigida antes de ouvir no modo Sempre. Deixe vazio para desativar."
        ),
        "audio_ptt_hotkey": "Tecla apertar para falar",
        "audio_ptt_hotkey_desc": (
            "Segure este atalho ou tecla única (como f13 para pedal) para falar."
        ),
        "audio_ptt_record": "Gravar tecla",
        "audio_ptt_recording": "Pressione uma tecla...",
        "audio_ptt_invalid": "Atalho inválido. Exemplo: ctrl+alt+space ou f13.",
        "settings_api_section": "Endpoints de API e provedor",
        "settings_api_provider": "Provedor",
        "settings_api_provider_local": "Runtime local (padrão)",
        "settings_api_provider_custom": "API personalizada compatível com OpenAI",
        "settings_api_base_url": "URL base da API",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "Variável de ambiente da chave API",
        "settings_api_key_env_placeholder": "ex. OLLAMA_API_KEY ou HF_TOKEN",
        "settings_api_key_env_desc": (
            "Armazena apenas o nome da variável de ambiente em config.toml, nunca a chave secreta."
        ),
        "settings_api_key_set": "Variável de ambiente definida",
        "settings_api_key_missing": "Variável de ambiente não definida",
        "settings_trace_opening": "Abrindo o Trace Engine…",
        "settings_trace_code": (
            "Código: {code}. Confira se o Trace Engine mostra o mesmo código e aprove por lá."
        ),
        "settings_trace_connected": "Conectado ao Trace Engine",
        "settings_trace_missing": (
            "O Trace Engine não está em execução. Instale-o em {url}, abra-o e tente novamente."
        ),
        "settings_trace_denied": "A solicitação foi recusada no Trace Engine.",
        "settings_trace_failed": "O Trace Engine não se conectou. Tente novamente.",
        "settings_api_key_literal_warning": (
            "Informe o nome de uma variável de ambiente (ex. OPENAI_API_KEY), não a chave secreta."
        ),
        "settings_api_remote_warning": (
            "Endpoint remoto: capturas de tela e texto serão enviados para {host}."
        ),
        "settings_saved_restart_prompt": (
            "Configurações salvas. Reiniciar o localdive agora para aplicar as alterações?"
        ),
        "settings_restart_now": "Reiniciar agora",
        "settings_restart_later": "Mais tarde",
        "settings_tab_general": "Geral",
        "settings_profile_tooltip": (
            "Os perfis combinam modelos de linguagem, visão e decisão para sua RAM/VRAM (tiny: "
            "8 GB, balanced: 16 GB, max: 24 GB+ GPU, mais lmstudio-* e mlx-*)."
        ),
        "settings_brain_tooltip": (
            "Modelo de linguagem (Brain): escreve respostas e planeja tarefas. Um modelo com "
            "visão também pode ser reutilizado como decisor."
        ),
        "settings_eyes_tooltip": (
            "Modelo de tela (Eyes): encontra botões e coordenadas em capturas de tela. Use "
            "deixis para Deixis, holo para Holo ou generic-json para VLMs gerais."
        ),
        "settings_adapter_tooltip": (
            "Formato de coordenadas do modelo de tela: deixis, holo ou generic-json."
        ),
        "settings_decider_tooltip": (
            "Modelo de decisão (Decider): avalia opções de ação em uma passagem. Reutilizar o "
            "modelo de linguagem economiza memória; modelos calibrados como deem-4b refinam a "
            "confiança."
        ),
        "general_section_language": "Idioma e preferências",
        "general_instructions": "Instruções personalizadas",
        "general_instructions_placeholder": "ex. Responda de forma breve em português.",
        "general_instructions_desc": "Preferências opcionais adicionadas a cada plano e resposta.",
        "general_task_history": "Lembrar tarefas recentes (somente local)",
        "general_task_history_desc": (
            "Salva um resumo de uma linha por tarefa e envia as últimas três como contexto local."
        ),
        "general_section_behavior": "Controle da área de trabalho e segurança",
        "general_takeover": "Pausar automaticamente ao mover o mouse",
        "general_takeover_desc": "Pausa a tarefa quando você move o mouse e retoma ao parar.",
        "general_confidence": "Limite de confiança da ação",
        "general_confidence_desc": (
            "Age automaticamente nesta probabilidade ou acima; pergunta abaixo dela."
        ),
        "general_cursor_speed": "Tempo de deslize do cursor (s)",
        "general_cursor_speed_desc": "Segundos para o ponteiro ir até o alvo (0 = instantâneo).",
        "general_max_steps": "Máx. etapas por tarefa",
        "general_max_actions": "Máx. ações (0 = ilimitado)",
        "general_dry_run": "Simulação (planejar sem clicar nem digitar)",
        "general_dry_run_desc": "Planeja ações sem enviar entradas reais de mouse ou teclado.",
        "general_allow_risky": "Ignorar confirmação para ações arriscadas",
        "general_allow_risky_desc": "Permite ações sensíveis sem perguntar antes. Use com cautela.",
        "general_textbox_hotkey": "Atalho para mostrar a barra",
        "general_textbox_hotkey_desc": (
            "Atalho global para trazer a barra flutuante à frente e focar o texto."
        ),
        "quit": "Sair",
        "model_downloading": "Baixando {model}…",
        "model_downloading_pct": "Baixando {model} ({percent}%)…",
        "model_unpacking": "Extraindo {model}…",
        "model_loading": "Carregando {model}…",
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
        "settings_group_favorites": "Vipendwa",
        "settings_favorite_add": "Bandika modeli kwenye vipendwa",
        "settings_favorite_remove": "Ondoa modeli kwenye vipendwa",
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
            "Mipangilio imehifadhiwa. Anzisha upya localdive ili kutumia mabadiliko ya modeli."
        ),
        "settings_tab_models": "Modeli",
        "settings_tab_audio": "Sauti na Maikrofoni",
        "audio_section_devices": "Vifaa na Jaribio la Maikrofoni",
        "audio_section_processing": "Kusikiliza na Uchakataji wa Ishara",
        "audio_input_device": "Maikrofoni (ingizo)",
        "audio_input_device_desc": (
            "Chagua maikrofoni ambayo localdive inasikiliza. "
            "Chaguo-msingi la mfumo linafuata mfumo wako wa uendeshaji."
        ),
        "audio_output_device": "Spika (tokeo)",
        "audio_output_device_desc": (
            "Chagua spika inayocheza majibu ya sauti. "
            "Chaguo-msingi la mfumo linafuata mfumo wako wa uendeshaji."
        ),
        "audio_system_default": "Chaguo-msingi la mfumo",
        "audio_refresh_devices": "Onyesha upya vifaa",
        "audio_devices_unavailable": (
            "Vifaa vya sauti havikuweza kuorodheshwa; chaguo-msingi linatumika."
        ),
        "audio_mic_test": "Jaribu maikrofoni",
        "audio_mic_test_stop": "Simamisha jaribio",
        "audio_mic_level": "Kiwango cha ingizo",
        "audio_mic_test_idle": (
            "Bofya Jaribu maikrofoni kisha zungumza ili kuangalia kiwango cha sauti."
        ),
        "audio_mic_test_running": "Inasikiliza... Zungumza kwenye maikrofoni yako.",
        "audio_mic_test_signal": "Ishara imegunduliwa",
        "audio_mic_test_no_signal": "Hakuna ishara (kagua maikrofoni au sauti)",
        "audio_mic_test_error": "Jaribio la maikrofoni limeshindwa: {reason}",
        "audio_vad_idle": "Kimya",
        "audio_vad_speech": "Sauti imegunduliwa",
        "audio_listen_mode": "Hali ya kusikiliza",
        "audio_listen_mode_desc": (
            "Daima husikiliza mfululizo, bonyeza kuzungumza husikiliza ukishikilia njia ya mkato, "
            "na imezimwa huzima maikrofoni."
        ),
        "audio_listen_always": "Sikiliza daima",
        "audio_listen_ptt": "Bonyeza kuzungumza",
        "audio_listen_off": "Imezimwa",
        "audio_barge_in": "Kukatiza majibu",
        "audio_barge_in_desc": (
            "Hudhibiti ikiwa kuzungumza hukatiza majibu ya sauti: otomatiki huchuja mwangwi, "
            "daima hukatiza mara moja, na imezimwa husubiri yaishe."
        ),
        "audio_barge_in_auto": "Otomatiki (inapendekezwa)",
        "audio_barge_in_always": "Daima",
        "audio_barge_in_off": "Imezimwa",
        "audio_reply_voice": "Majibu ya sauti",
        "audio_reply_voice_desc": "Husoma majibu kwa sauti kwa kutumia sauti iliyochaguliwa.",
        "audio_agc": "Udhibiti wa Kuongeza Sauti Otomatiki (AGC)",
        "audio_agc_desc": (
            "Huongeza sauti hafifu kiotomatiki huku ikizuia kelele za ukimya kupanda."
        ),
        "audio_input_gain": "Kuongeza ingizo (dB)",
        "audio_input_gain_desc": (
            "Kuongeza sauti ya maikrofoni kwa mkono kutoka -12 dB hadi +24 dB "
            "kabla ya kutambua sauti."
        ),
        "audio_vad_threshold": "Unyeti wa sauti (kizingiti cha VAD)",
        "audio_vad_threshold_desc": (
            "Thamani ndogo huongeza unyeti; thamani kubwa hupunguza vichocheo vya kelele."
        ),
        "audio_aec": "Uondoaji wa mwangwi (AEC)",
        "audio_aec_desc": (
            "Huondoa majibu ya sauti ya localdive kutoka kwa ishara ya maikrofoni "
            "ili yasianzishe kusikiliza tena."
        ),
        "audio_speaker_test": "Jaribu spika",
        "audio_speaker_test_running": "Inacheza sauti ya jaribio...",
        "audio_speaker_test_done": "Sauti ya jaribio imekamilika.",
        "audio_speaker_test_error": "Jaribio la spika limeshindikana: {reason}",
        "audio_language": "Lugha",
        "audio_language_desc": (
            "Lugha ya kiolesura, utambuzi wa sauti na sauti ya majibu. Chaguo-msingi la mfumo "
            "hutumia modeli za sauti za Kiingereza."
        ),
        "audio_wake_word": "Neno la kuamsha",
        "audio_wake_word_placeholder": "mfano hey computer (tupu = imezimwa)",
        "audio_wake_word_desc": (
            "Maneno ya hiari yanayohitajika kabla ya kusikiliza katika hali ya Kila wakati. "
            "Acha tupu kuzima."
        ),
        "audio_ptt_hotkey": "Kitufe cha bonyeza-uzungumze",
        "audio_ptt_hotkey_desc": (
            "Shikilia mkato huu au kitufe kimoja (kama f13 kwa kanyagio) ili kuzungumza."
        ),
        "audio_ptt_record": "Rekodi kitufe",
        "audio_ptt_recording": "Bonyeza kitufe...",
        "audio_ptt_invalid": "Mkato batili. Mfano: ctrl+alt+space au f13.",
        "settings_api_section": "Anwani za API na mtoa huduma",
        "settings_api_provider": "Mtoa huduma",
        "settings_api_provider_local": "Mazingira ya ndani (chaguo-msingi)",
        "settings_api_provider_custom": "API maalum inayooana na OpenAI",
        "settings_api_base_url": "URL ya msingi ya API",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "Kigezo cha mazingira cha ufunguo wa API",
        "settings_api_key_env_placeholder": "mfano OLLAMA_API_KEY au HF_TOKEN",
        "settings_api_key_env_desc": (
            "Huhifadhi jina la kigezo cha mazingira pekee kwenye config.toml, si ufunguo wa siri."
        ),
        "settings_api_key_set": "Kigezo cha mazingira kimewekwa",
        "settings_api_key_missing": "Kigezo cha mazingira hakijawekwa",
        "settings_trace_opening": "Inafungua Trace Engine…",
        "settings_trace_code": (
            "Msimbo: {code}. Hakikisha Trace Engine "
            "inaonyesha msimbo huo huo, kisha uidhinishe hapo."
        ),
        "settings_trace_connected": "Imeunganishwa na Trace Engine",
        "settings_trace_missing": (
            "Trace Engine haifanyi kazi. Isakinishe kutoka {url}, ifungue, kisha ujaribu tena."
        ),
        "settings_trace_denied": "Ombi lilikataliwa katika Trace Engine.",
        "settings_trace_failed": "Trace Engine haikuunganishwa. Jaribu tena.",
        "settings_api_key_literal_warning": (
            "Weka jina la kigezo cha mazingira (mfano OPENAI_API_KEY), si thamani ya siri yenyewe."
        ),
        "settings_api_remote_warning": (
            "Anwani ya mbali: picha za skrini na maandishi vitatumwa kwa {host}."
        ),
        "settings_saved_restart_prompt": (
            "Mipangilio imehifadhiwa. Anzisha upya localdive sasa ili kutumia mabadiliko?"
        ),
        "settings_restart_now": "Anzisha upya sasa",
        "settings_restart_later": "Baadaye",
        "settings_tab_general": "Jumla",
        "settings_profile_tooltip": (
            "Wasifu huchagua modeli za lugha, maono na uamuzi zinazolingana na RAM/VRAM yako "
            "(tiny, balanced, max, lmstudio-*, mlx-*)."
        ),
        "settings_brain_tooltip": (
            "Modeli ya lugha (Brain): huandika majibu na kupanga hatua za kazi."
        ),
        "settings_eyes_tooltip": (
            "Modeli ya skrini (Eyes): hupata vitufe kwenye picha za skrini. Tumia deixis kwa "
            "Deixis, holo kwa Holo, au generic-json kwa modeli za kawaida."
        ),
        "settings_adapter_tooltip": (
            "Muundo wa kuratibu wa modeli ya skrini: deixis, holo au generic-json."
        ),
        "settings_decider_tooltip": (
            "Modeli ya uamuzi (Decider): hupima chaguo za vitendo kwa haraka. Kutumia modeli ya "
            "lugha huokoa kumbukumbu."
        ),
        "general_section_language": "Lugha na mapendeleo",
        "general_instructions": "Maelekezo maalum",
        "general_instructions_placeholder": "mfano Jibu kwa ufupi kwa Kiswahili.",
        "general_instructions_desc": (
            "Mapendeleo ya hiari yanayoongezwa kwenye kila mpango na jibu."
        ),
        "general_task_history": "Kumbuka kazi za hivi karibuni (ndani pekee)",
        "general_task_history_desc": (
            "Huhifadhi muhtasari wa mstari mmoja na kutumia tatu za mwisho kama muktadha wa ndani."
        ),
        "general_section_behavior": "Udhibiti wa eneo-kazi na usalama",
        "general_takeover": "Sitisha kiotomatiki kipanya kikisogezwa",
        "general_takeover_desc": "Husitisha kazi unaposogeza kipanya na kuendelea ukisimama.",
        "general_confidence": "Kiwango cha uhakika wa kitendo",
        "general_confidence_desc": "Hutenda kiotomatiki kuanzia uwezekano huu; huuliza chini yake.",
        "general_cursor_speed": "Muda wa mwendo wa kishale (s)",
        "general_cursor_speed_desc": "Sekunde kishale kinachukua kufika lengo (0 = papo hapo).",
        "general_max_steps": "Hatua za juu kwa kazi",
        "general_max_actions": "Vitendo vya juu (0 = bila kikomo)",
        "general_dry_run": "Jaribio kavu (panga bila kubofya wala kuandika)",
        "general_dry_run_desc": "Hupanga vitendo bila kutuma amri halisi za kipanya au kibodi.",
        "general_allow_risky": "Ruka uthibitisho kwa vitendo hatari",
        "general_allow_risky_desc": (
            "Hurusu vitendo nyeti bila kuuliza kwanza. Tumia kwa tahadhari."
        ),
        "general_textbox_hotkey": "Mkato wa kuonyesha upau",
        "general_textbox_hotkey_desc": (
            "Mkato wa kimataifa wa kuleta upau mbele na kulenga kisanduku cha maandishi."
        ),
        "quit": "Ondoka",
        "model_downloading": "Inapakua {model}…",
        "model_downloading_pct": "Inapakua {model} ({percent}%)…",
        "model_unpacking": "Inafungua {model}…",
        "model_loading": "Inapakia {model}…",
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
        "settings_group_favorites": "Favoriler",
        "settings_favorite_add": "Modeli favorilere sabitle",
        "settings_favorite_remove": "Modeli favorilerden kaldır",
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
            "Bu model seçili çalışma ortamında bulunamadı. Kullanmadan önce yükleyin."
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
        "settings_tab_models": "Modeller",
        "settings_tab_audio": "Ses ve Mikrofon",
        "audio_section_devices": "Cihazlar ve Mikrofon Testi",
        "audio_section_processing": "Dinleme ve Sinyal İşleme",
        "audio_input_device": "Mikrofon (giriş)",
        "audio_input_device_desc": (
            "localdive'ın dinleyeceği mikrofonu seçin. "
            "Sistem varsayılanı işletim sisteminizi izler."
        ),
        "audio_output_device": "Hoparlör (çıkış)",
        "audio_output_device_desc": (
            "Sesli yanıtları çalacak hoparlörü seçin. Sistem varsayılanı işletim sisteminizi izler."
        ),
        "audio_system_default": "Sistem varsayılanı",
        "audio_refresh_devices": "Cihazları yenile",
        "audio_devices_unavailable": (
            "Ses cihazları listelenemedi; sistem varsayılanı kullanılıyor."
        ),
        "audio_mic_test": "Mikrofonu test et",
        "audio_mic_test_stop": "Testi durdur",
        "audio_mic_level": "Giriş seviyesi",
        "audio_mic_test_idle": "Giriş seviyesini görmek için Mikrofonu test et'e tıklayıp konuşun.",
        "audio_mic_test_running": "Dinleniyor... Mikrofonunuza doğru konuşun.",
        "audio_mic_test_signal": "Sinyal algılandı",
        "audio_mic_test_no_signal": "Sinyal yok (mikrofonu veya sesi kontrol edin)",
        "audio_mic_test_error": "Mikrofon testi başarısız: {reason}",
        "audio_vad_idle": "Sessiz",
        "audio_vad_speech": "Konuşma algılandı",
        "audio_listen_mode": "Dinleme modu",
        "audio_listen_mode_desc": (
            "Her zaman sürekli dinler, bas-konuş kısayola basılı tutarken dinler, "
            "kapalı ise mikrofonu devre dışı bırakır."
        ),
        "audio_listen_always": "Her zaman dinle",
        "audio_listen_ptt": "Bas-konuş",
        "audio_listen_off": "Kapalı",
        "audio_barge_in": "Araya girme",
        "audio_barge_in_desc": (
            "Konuşmanın sesli yanıtları kesip kesmeyeceğini belirler: otomatik yankıyı süzer, "
            "her zaman hemen keser, kapalı ise yanıt bitene kadar bekler."
        ),
        "audio_barge_in_auto": "Otomatik (önerilen)",
        "audio_barge_in_always": "Her zaman",
        "audio_barge_in_off": "Kapalı",
        "audio_reply_voice": "Sesli yanıtlar",
        "audio_reply_voice_desc": "Yanıtları yapılandırılan sesle yüksek sesle okur.",
        "audio_agc": "Otomatik Kazanç Kontrolü (AGC)",
        "audio_agc_desc": (
            "Arka plan sessizliğini yükseltmeden kısık sesleri otomatik olarak güçlendirir."
        ),
        "audio_input_gain": "Giriş kazancı (dB)",
        "audio_input_gain_desc": (
            "Konuşma algılamadan önce uygulanan -12 dB ile +24 dB arası manuel mikrofon kazancı."
        ),
        "audio_vad_threshold": "Ses duyarlılığı (VAD eşiği)",
        "audio_vad_threshold_desc": (
            "Düşük değerler daha hassastır; yüksek değerler arka plan gürültüsüyle "
            "yanlış tetiklenmeyi azaltır."
        ),
        "audio_aec": "Yankı giderme (AEC)",
        "audio_aec_desc": (
            "localdive'ın sesli yanıtlarını mikrofon sinyalinden temizleyerek "
            "dinlemeyi yeniden tetiklemesini önler."
        ),
        "audio_speaker_test": "Hoparlörü test et",
        "audio_speaker_test_running": "Test tonu çalınıyor...",
        "audio_speaker_test_done": "Test tonu tamamlandı.",
        "audio_speaker_test_error": "Hoparlör testi başarısız: {reason}",
        "audio_language": "Dil",
        "audio_language_desc": (
            "Arayüz, ses tanıma ve yanıt sesi dili. Sistem varsayılanı İngilizce ses "
            "modellerini kullanır."
        ),
        "audio_wake_word": "Uyandırma kelimesi",
        "audio_wake_word_placeholder": "örn. hey computer (boş = kapalı)",
        "audio_wake_word_desc": (
            "Her zaman modunda dinlemeden önce gereken isteğe bağlı ifade. Kapatmak için boş "
            "bırakın."
        ),
        "audio_ptt_hotkey": "Bas-konuş tuşu",
        "audio_ptt_hotkey_desc": (
            "Konuşmak için bu kısayolu veya tek bir tuşu (ayak pedalı için f13 gibi) basılı tutun."
        ),
        "audio_ptt_record": "Tuş kaydet",
        "audio_ptt_recording": "Bir tuşa basın...",
        "audio_ptt_invalid": "Geçersiz kısayol. Örnek: ctrl+alt+space veya f13.",
        "settings_api_section": "API ve sağlayıcı uç noktaları",
        "settings_api_provider": "Sağlayıcı",
        "settings_api_provider_local": "Yerel çalışma zamanı (varsayılan)",
        "settings_api_provider_custom": "Özel OpenAI uyumlu API",
        "settings_api_base_url": "API temel URL'si",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API anahtarı ortam değişkeni",
        "settings_api_key_env_placeholder": "örn. OLLAMA_API_KEY veya HF_TOKEN",
        "settings_api_key_env_desc": (
            "config.toml dosyasına yalnızca ortam değişkeni adını kaydeder, gizli anahtarı asla "
            "kaydetmez."
        ),
        "settings_api_key_set": "Ortam değişkeni ayarlı",
        "settings_api_key_missing": "Ortam değişkeni ayarlı değil",
        "settings_trace_opening": "Trace Engine açılıyor…",
        "settings_trace_code": (
            "Kod: {code}. Trace Engine'in aynı kodu "
            "gösterdiğini kontrol edin, sonra orada onaylayın."
        ),
        "settings_trace_connected": "Trace Engine'e bağlı",
        "settings_trace_missing": (
            "Trace Engine çalışmıyor. {url} adresinden yükleyip açın, sonra yeniden deneyin."
        ),
        "settings_trace_denied": "İstek Trace Engine'de reddedildi.",
        "settings_trace_failed": "Trace Engine bağlanmadı. Yeniden deneyin.",
        "settings_api_key_literal_warning": (
            "Gizli anahtar değerini değil, bir ortam değişkeni adı girin (örn. OPENAI_API_KEY)."
        ),
        "settings_api_remote_warning": (
            "Uzak uç nokta: ekran görüntüleri ve metinler {host} adresine gönderilecek."
        ),
        "settings_saved_restart_prompt": (
            "Ayarlar kaydedildi. Değişiklikleri uygulamak için localdive şimdi yeniden "
            "başlatılsın mı?"
        ),
        "settings_restart_now": "Şimdi yeniden başlat",
        "settings_restart_later": "Sonra",
        "settings_tab_general": "Genel",
        "settings_profile_tooltip": (
            "Profiller RAM/VRAM'inize uygun dil, görüş ve karar modellerini seçer (tiny: 8 GB, "
            "balanced: 16 GB, max: 24 GB+ GPU, ayrıca lmstudio-* ve mlx-*)."
        ),
        "settings_brain_tooltip": (
            "Dil modeli (Brain): yanıtları yazar ve çok adımlı görevleri planlar. Görüş "
            "destekli bir model karar modeli olarak da kullanılabilir."
        ),
        "settings_eyes_tooltip": (
            "Ekran modeli (Eyes): ekran görüntüsündeki düğmeleri ve koordinatları bulur. Deixis "
            "için deixis, Holo için holo, genel görüş modelleri için generic-json seçin."
        ),
        "settings_adapter_tooltip": (
            "Ekran modelinin beklediği koordinat biçimi: deixis, holo veya generic-json."
        ),
        "settings_decider_tooltip": (
            "Karar modeli (Decider): aday eylemleri tek geçişte puanlar. 'Dil modeli ile aynı' "
            "bellek tasarrufu sağlar; karar-4b gibi kalibre modeller güven skorunu iyileştirir."
        ),
        "general_section_language": "Dil ve tercihler",
        "general_instructions": "Özel talimatlar",
        "general_instructions_placeholder": "örn. Türkçe ve kısa yanıt ver.",
        "general_instructions_desc": "Her plan ve yanıta eklenen isteğe bağlı tercihler.",
        "general_task_history": "Son görevleri hatırla (yalnızca yerel)",
        "general_task_history_desc": (
            "Tamamlanan görevler için tek satır özet tutar ve son üçünü yerel bağlam olarak "
            "kullanır."
        ),
        "general_section_behavior": "Masaüstü kontrolü ve güvenlik",
        "general_takeover": "Fare hareketinde otomatik duraklat",
        "general_takeover_desc": (
            "Fareyi hareket ettirdiğinizde görevi duraklatır, durunca devam eder."
        ),
        "general_confidence": "Eylem güven eşiği",
        "general_confidence_desc": "Bu olasılık ve üzerinde otomatik uygular; altında önce sorar.",
        "general_cursor_speed": "İmleç kayma süresi (sn)",
        "general_cursor_speed_desc": "İmlecin hedefe gitme süresi (0 = anında).",
        "general_max_steps": "Görev başına maks. adım",
        "general_max_actions": "Maks. eylem (0 = sınırsız)",
        "general_dry_run": "Deneme çalıştırması (tıklamadan ve yazmadan planla)",
        "general_dry_run_desc": "Gerçek fare veya klavye girdisi göndermeden eylemleri planlar.",
        "general_allow_risky": "Riskli eylemlerde onayı atla",
        "general_allow_risky_desc": (
            "Hassas veya yıkıcı eylemleri sormadan çalıştırır. Dikkatli kullanın."
        ),
        "general_textbox_hotkey": "Çubuğu göster kısayolu",
        "general_textbox_hotkey_desc": (
            "Yüzen çubuğu öne getirmek ve metin kutusuna odaklanmak için genel kısayol."
        ),
        "quit": "Çıkış",
        "model_downloading": "{model} indiriliyor…",
        "model_downloading_pct": "{model} indiriliyor (%{percent})…",
        "model_unpacking": "{model} açılıyor…",
        "model_loading": "{model} yükleniyor…",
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
        "settings_group_favorites": "收藏",
        "settings_favorite_add": "将模型固定到收藏",
        "settings_favorite_remove": "从收藏中移除模型",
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
        "settings_tab_models": "模型",
        "settings_tab_audio": "音频与麦克风",
        "audio_section_devices": "设备与麦克风测试",
        "audio_section_processing": "聆听与信号处理",
        "audio_input_device": "麦克风 (输入)",
        "audio_input_device_desc": "选择 localdive 监听的麦克风。系统默认将跟随操作系统设置。",
        "audio_output_device": "扬声器 (输出)",
        "audio_output_device_desc": "选择播放语音回复的扬声器。系统默认将跟随操作系统设置。",
        "audio_system_default": "系统默认",
        "audio_refresh_devices": "刷新设备",
        "audio_devices_unavailable": "无法列出音频设备，将使用系统默认设备。",
        "audio_mic_test": "测试麦克风",
        "audio_mic_test_stop": "停止测试",
        "audio_mic_level": "输入音量",
        "audio_mic_test_idle": "点击测试麦克风并说话，以检查输入音量。",
        "audio_mic_test_running": "正在监听... 请对着麦克风说话。",
        "audio_mic_test_signal": "检测到信号",
        "audio_mic_test_no_signal": "未检测到信号 (请检查麦克风或音量)",
        "audio_mic_test_error": "麦克风测试失败：{reason}",
        "audio_vad_idle": "安静",
        "audio_vad_speech": "检测到语音",
        "audio_listen_mode": "聆听模式",
        "audio_listen_mode_desc": (
            "持续聆听保持麦克风开启，按键说话在按住快捷键时聆听，关闭则禁用麦克风。"
        ),
        "audio_listen_always": "持续聆听",
        "audio_listen_ptt": "按键说话",
        "audio_listen_off": "关闭",
        "audio_barge_in": "语音打断",
        "audio_barge_in_desc": (
            "控制说话是否打断语音回复：自动会过滤回声，始终立即打断，关闭则等待播放结束。"
        ),
        "audio_barge_in_auto": "自动 (推荐)",
        "audio_barge_in_always": "始终",
        "audio_barge_in_off": "关闭",
        "audio_reply_voice": "语音回复",
        "audio_reply_voice_desc": "使用已配置的语音引擎朗读回复内容。",
        "audio_agc": "自动增益控制 (AGC)",
        "audio_agc_desc": "自动提升轻声说话的音量，同时避免放大背景静音噪声。",
        "audio_input_gain": "输入增益 (dB)",
        "audio_input_gain_desc": "在语音检测前应用的手动麦克风增益 (-12 dB 到 +24 dB)。",
        "audio_vad_threshold": "语音灵敏度 (VAD 阈值)",
        "audio_vad_threshold_desc": "数值越低越灵敏；数值越高越能减少背景噪音导致的误触发。",
        "audio_aec": "回声消除 (AEC)",
        "audio_aec_desc": "从麦克风信号中消除 localdive 的语音回复，避免重复触发聆听。",
        "audio_speaker_test": "测试扬声器",
        "audio_speaker_test_running": "正在播放测试音...",
        "audio_speaker_test_done": "测试音播放完成。",
        "audio_speaker_test_error": "扬声器测试失败：{reason}",
        "audio_language": "语言",
        "audio_language_desc": "界面、语音识别和语音回复的语言。系统默认使用英语语音模型。",
        "audio_wake_word": "唤醒词",
        "audio_wake_word_placeholder": "例如 hey computer（留空 = 关闭）",
        "audio_wake_word_desc": "在持续聆听模式下开始监听前需说出的可选短语。留空则禁用。",
        "audio_ptt_hotkey": "按键说话快捷键",
        "audio_ptt_hotkey_desc": "说话时按住此快捷键或单个按键（例如脚踏开关常用的 f13）。",
        "audio_ptt_record": "录制按键",
        "audio_ptt_recording": "请按下一个键...",
        "audio_ptt_invalid": "无效快捷键。示例：ctrl+alt+space 或 f13。",
        "settings_api_section": "API 与提供方端点",
        "settings_api_provider": "提供方",
        "settings_api_provider_local": "本地运行时（默认）",
        "settings_api_provider_custom": "自定义 OpenAI 兼容 API",
        "settings_api_base_url": "API 基础 URL",
        "settings_api_base_url_placeholder": "http://127.0.0.1:11434/v1",
        "settings_api_key_env": "API 密钥环境变量",
        "settings_api_key_env_placeholder": "例如 OLLAMA_API_KEY 或 HF_TOKEN",
        "settings_api_key_env_desc": "仅在 config.toml 中保存环境变量名称，绝不保存密钥明文。",
        "settings_api_key_set": "已设置环境变量",
        "settings_api_key_missing": "未设置环境变量",
        "settings_trace_opening": "正在打开 Trace Engine…",
        "settings_trace_code": "代码：{code}。请确认 Trace Engine 显示相同的代码，然后在那里批准。",
        "settings_trace_connected": "已连接到 Trace Engine",
        "settings_trace_missing": "Trace Engine 未运行。请从 {url} 安装并打开，然后重试。",
        "settings_trace_denied": "请求在 Trace Engine 中被拒绝。",
        "settings_trace_failed": "Trace Engine 未连接。请重试。",
        "settings_api_key_literal_warning": (
            "请输入环境变量名称（例如 OPENAI_API_KEY），不要直接粘贴密钥明文。"
        ),
        "settings_api_remote_warning": "远程端点：屏幕截图和文本将发送至 {host}。",
        "settings_saved_restart_prompt": "设置已保存。是否立即重启 localdive 以应用更改？",
        "settings_restart_now": "立即重启",
        "settings_restart_later": "稍后",
        "settings_tab_general": "常规",
        "settings_profile_tooltip": (
            "配置方案会根据你的内存/显存搭配语言、视觉与决策模型（tiny: 8 GB，balanced: 16 "
            "GB，max: 24 GB+ 显存，以及 lmstudio-* 和 mlx-*）。"
        ),
        "settings_brain_tooltip": (
            "语言模型 (Brain)：负责回复、生成输入文本和规划任务；支持视觉的模型也可兼作决策模型。"
        ),
        "settings_eyes_tooltip": (
            "屏幕与游戏模型 (Eyes)：在系统无障碍树无法定位时从截图中找到按钮坐标。Deixis 用 "
            "deixis，Holo 用 holo，通用视觉模型用 generic-json。"
        ),
        "settings_adapter_tooltip": (
            "屏幕模型的坐标输出格式：deixis、holo 或通用视觉模型使用的 generic-json。"
        ),
        "settings_decider_tooltip": (
            "决策模型 (Decider)：通过 logprobs "
            "一次前向传播为候选操作打分。与语言模型共享可节省显存；deem-4b "
            "等校准模型可提升置信度准确性。"
        ),
        "general_section_language": "语言与偏好",
        "general_instructions": "自定义指令",
        "general_instructions_placeholder": "例如：用中文简短回复。",
        "general_instructions_desc": "附加到每次规划和回复中的可选偏好。",
        "general_task_history": "记住最近任务（仅本地）",
        "general_task_history_desc": "为每个完成的任务保留一行摘要，并将最近三条作为本地上下文。",
        "general_section_behavior": "桌面控制与安全",
        "general_takeover": "移动鼠标时自动暂停",
        "general_takeover_desc": "当你移动鼠标时暂停任务，静止后自动恢复。",
        "general_confidence": "操作置信度阈值",
        "general_confidence_desc": "达到或高于此概率时自动执行，低于时先询问确认。",
        "general_cursor_speed": "光标移动时间（秒）",
        "general_cursor_speed_desc": "指针滑向目标所需秒数（0 表示立即跳转）。",
        "general_max_steps": "单任务最大步数",
        "general_max_actions": "最大操作次数（0 = 不限）",
        "general_dry_run": "演练模式（仅规划，不点击也不输入）",
        "general_dry_run_desc": "仅规划操作，不发送真实的鼠标或键盘输入。",
        "general_allow_risky": "跳过高风险操作确认",
        "general_allow_risky_desc": "无需询问直接执行敏感或破坏性操作，请谨慎开启。",
        "general_textbox_hotkey": "显示悬浮条快捷键",
        "general_textbox_hotkey_desc": "将悬浮条置顶并聚焦到输入框的全局快捷键。",
        "quit": "退出",
        "model_downloading": "正在下载 {model}…",
        "model_downloading_pct": "正在下载 {model}（{percent}%）…",
        "model_unpacking": "正在解压 {model}…",
        "model_loading": "正在加载 {model}…",
        "unknown_error": "未知错误",
    },
}

SUPPORTED_LOCALES = tuple(UI_STRINGS)
LOCALE_LABELS: dict[str, str] = {
    "en": "English (en)",
    "ar": "العربية (ar)",
    "bn": "বাংলা (bn)",
    "de": "Deutsch (de)",
    "es": "Español (es)",
    "fr": "Français (fr)",
    "hi": "हिन्दी (hi)",
    "it": "Italiano (it)",
    "ja": "日本語 (ja)",
    "ko": "한국어 (ko)",
    "pt-BR": "Português (pt-BR)",
    "sw": "Kiswahili (sw)",
    "tr": "Türkçe (tr)",
    "zh-CN": "中文 (zh-CN)",
}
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
