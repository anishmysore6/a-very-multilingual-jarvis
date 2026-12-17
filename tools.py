"""
tools.py - The ONLY actions Jarvis can take on your computer (Stage 4).

The rule for the whole project: Gemma 4 can only ASK for an action.
Python decides whether it is allowed, runs it, and checks the result.

    Gemma:  "call open_website with name = youtube"
    Python: 1. Is "open_website" a real tool?             (else: refuse)
            2. Is "youtube" on the approved list?          (else: refuse)
            3. Run it.
            4. Check it worked (browser accepted / process started).
            5. Report the REAL result (green or red line), and build the
               sentence Jarvis says from that result, in your language.

There is no tool for running commands, code or touching files, so Gemma
cannot ask for those at all. The approved lists live in settings.json.
"""

import difflib
import os
import re
import subprocess
import time
import webbrowser

from config import TITLE_SEPARATORS

# ---------------------------------------------------------------------------
# What Jarvis says after a tool ran, in every language. Python fills these in
# from the REAL result, so Jarvis can never claim something worked when it
# didn't. They start in lowercase where the language needs that after the
# title ("Su Majestad, he abierto..."); Python adds a capital when there's no title.
# ---------------------------------------------------------------------------
PHRASES = {
    "en": {"website_ok": "I've opened {name} in your browser.",
           "website_fail": "I couldn't open {name}. {reason}",
           "program_ok": "I've started {name}.",
           "program_fail": "I couldn't start {name}. {reason}",
           "unknown_fail": "I can't do that. {reason}",
           "not_approved": "It isn't on my approved list.",
           "not_found": "The program wasn't found on this computer.",
           "failed": "Windows reported an error.",
           "no_browser": "No web browser responded.",
           "unknown_tool": "That action isn't supported.",
           "cannot_do": "I'm sorry, I can't do that yet."},
    "tr": {"website_ok": "{name} sitesini tarayıcınızda açtım.",
           "website_fail": "{name} açılamadı. {reason}",
           "program_ok": "{name} programını başlattım.",
           "program_fail": "{name} başlatılamadı. {reason}",
           "unknown_fail": "bunu yapamam. {reason}",
           "not_approved": "Onaylı listemde değil.",
           "not_found": "Program bu bilgisayarda bulunamadı.",
           "failed": "Windows bir hata bildirdi.",
           "no_browser": "Hiçbir tarayıcı yanıt vermedi.",
           "unknown_tool": "Bu işlem desteklenmiyor.",
           "cannot_do": "üzgünüm, bunu henüz yapamıyorum."},
    "es": {"website_ok": "he abierto {name} en su navegador.",
           "website_fail": "no pude abrir {name}. {reason}",
           "program_ok": "he iniciado {name}.",
           "program_fail": "no pude iniciar {name}. {reason}",
           "unknown_fail": "no puedo hacer eso. {reason}",
           "not_approved": "No está en mi lista aprobada.",
           "not_found": "No se encontró el programa en este equipo.",
           "failed": "Windows informó de un error.",
           "no_browser": "Ningún navegador respondió.",
           "unknown_tool": "Esa acción no está disponible.",
           "cannot_do": "lo siento, todavía no puedo hacer eso."},
    "hi": {"website_ok": "मैंने {name} को आपके ब्राउज़र में खोल दिया है।",
           "website_fail": "मैं {name} नहीं खोल सका। {reason}",
           "program_ok": "मैंने {name} शुरू कर दिया है।",
           "program_fail": "मैं {name} शुरू नहीं कर सका। {reason}",
           "unknown_fail": "मैं यह नहीं कर सकता। {reason}",
           "not_approved": "यह मेरी स्वीकृत सूची में नहीं है।",
           "not_found": "यह प्रोग्राम इस कंप्यूटर पर नहीं मिला।",
           "failed": "Windows ने एक त्रुटि बताई।",
           "no_browser": "किसी भी ब्राउज़र ने जवाब नहीं दिया।",
           "unknown_tool": "यह काम समर्थित नहीं है।",
           "cannot_do": "माफ़ कीजिए, मैं अभी यह नहीं कर सकता।"},
    "fr": {"website_ok": "j'ai ouvert {name} dans votre navigateur.",
           "website_fail": "je n'ai pas pu ouvrir {name}. {reason}",
           "program_ok": "j'ai lancé {name}.",
           "program_fail": "je n'ai pas pu lancer {name}. {reason}",
           "unknown_fail": "je ne peux pas faire cela. {reason}",
           "not_approved": "Il ne figure pas dans ma liste approuvée.",
           "not_found": "Le programme est introuvable sur cet ordinateur.",
           "failed": "Windows a signalé une erreur.",
           "no_browser": "Aucun navigateur n'a répondu.",
           "unknown_tool": "Cette action n'est pas prise en charge.",
           "cannot_do": "je suis désolé, je ne peux pas encore faire cela."},
    "de": {"website_ok": "ich habe {name} in Ihrem Browser geöffnet.",
           "website_fail": "ich konnte {name} nicht öffnen. {reason}",
           "program_ok": "ich habe {name} gestartet.",
           "program_fail": "ich konnte {name} nicht starten. {reason}",
           "unknown_fail": "das kann ich nicht tun. {reason}",
           "not_approved": "Es steht nicht auf meiner Freigabeliste.",
           "not_found": "Das Programm wurde auf diesem Computer nicht gefunden.",
           "failed": "Windows hat einen Fehler gemeldet.",
           "no_browser": "Kein Webbrowser hat reagiert.",
           "unknown_tool": "Diese Aktion wird nicht unterstützt.",
           "cannot_do": "das kann ich leider noch nicht."},
    "zh": {"website_ok": "已在您的浏览器中打开{name}。",
           "website_fail": "无法打开{name}。{reason}",
           "program_ok": "已启动{name}。",
           "program_fail": "无法启动{name}。{reason}",
           "unknown_fail": "我无法执行此操作。{reason}",
           "not_approved": "它不在我的许可列表中。",
           "not_found": "在这台电脑上找不到该程序。",
           "failed": "Windows 报告了一个错误。",
           "no_browser": "没有浏览器响应。",
           "unknown_tool": "不支持此操作。",
           "cannot_do": "抱歉，我目前还做不到。"},
    "ja": {"website_ok": "{name}をブラウザで開きました。",
           "website_fail": "{name}を開けませんでした。{reason}",
           "program_ok": "{name}を起動しました。",
           "program_fail": "{name}を起動できませんでした。{reason}",
           "unknown_fail": "それはできません。{reason}",
           "not_approved": "承認済みリストにありません。",
           "not_found": "このパソコンにプログラムが見つかりません。",
           "failed": "Windowsがエラーを報告しました。",
           "no_browser": "ブラウザが応答しませんでした。",
           "unknown_tool": "その操作はサポートされていません。",
           "cannot_do": "申し訳ありませんが、それはまだできません。"},
    "kn": {"website_ok": "ನಾನು {name} ಅನ್ನು ನಿಮ್ಮ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ತೆರೆದಿದ್ದೇನೆ.",
           "website_fail": "ನನಗೆ {name} ತೆರೆಯಲು ಆಗಲಿಲ್ಲ. {reason}",
           "program_ok": "ನಾನು {name} ಅನ್ನು ಪ್ರಾರಂಭಿಸಿದ್ದೇನೆ.",
           "program_fail": "ನನಗೆ {name} ಪ್ರಾರಂಭಿಸಲು ಆಗಲಿಲ್ಲ. {reason}",
           "unknown_fail": "ನಾನು ಅದನ್ನು ಮಾಡಲು ಸಾಧ್ಯವಿಲ್ಲ. {reason}",
           "not_approved": "ಇದು ನನ್ನ ಅನುಮೋದಿತ ಪಟ್ಟಿಯಲ್ಲಿ ಇಲ್ಲ.",
           "not_found": "ಈ ಕಂಪ್ಯೂಟರ್‌ನಲ್ಲಿ ಪ್ರೋಗ್ರಾಂ ಸಿಗಲಿಲ್ಲ.",
           "failed": "Windows ದೋಷವನ್ನು ವರದಿ ಮಾಡಿದೆ.",
           "no_browser": "ಯಾವುದೇ ಬ್ರೌಸರ್ ಪ್ರತಿಕ್ರಿಯಿಸಲಿಲ್ಲ.",
           "unknown_tool": "ಆ ಕ್ರಿಯೆ ಬೆಂಬಲಿತವಾಗಿಲ್ಲ.",
           "cannot_do": "ಕ್ಷಮಿಸಿ, ನಾನು ಇದನ್ನು ಇನ್ನೂ ಮಾಡಲು ಸಾಧ್ಯವಿಲ್ಲ."},
    "bn": {"website_ok": "আমি আপনার ব্রাউজারে {name} খুলেছি।",
           "website_fail": "আমি {name} খুলতে পারিনি। {reason}",
           "program_ok": "আমি {name} চালু করেছি।",
           "program_fail": "আমি {name} চালু করতে পারিনি। {reason}",
           "unknown_fail": "আমি এটা করতে পারি না। {reason}",
           "not_approved": "এটি আমার অনুমোদিত তালিকায় নেই।",
           "not_found": "এই কম্পিউটারে প্রোগ্রামটি পাওয়া যায়নি।",
           "failed": "Windows একটি ত্রুটি জানিয়েছে।",
           "no_browser": "কোনো ব্রাউজার সাড়া দেয়নি।",
           "unknown_tool": "এই কাজটি সমর্থিত নয়।",
           "cannot_do": "দুঃখিত, আমি এখনও এটা করতে পারি না।"},
    "mr": {"website_ok": "मी तुमच्या ब्राउझरमध्ये {name} उघडले आहे.",
           "website_fail": "मला {name} उघडता आले नाही. {reason}",
           "program_ok": "मी {name} सुरू केले आहे.",
           "program_fail": "मला {name} सुरू करता आले नाही. {reason}",
           "unknown_fail": "मी हे करू शकत नाही. {reason}",
           "not_approved": "हे माझ्या मंजूर यादीत नाही.",
           "not_found": "हा प्रोग्राम या संगणकावर सापडला नाही.",
           "failed": "Windows ने एक त्रुटी कळवली.",
           "no_browser": "कोणत्याही ब्राउझरने प्रतिसाद दिला नाही.",
           "unknown_tool": "ही क्रिया समर्थित नाही.",
           "cannot_do": "माफ करा, मी अजून हे करू शकत नाही."},
    "te": {"website_ok": "నేను మీ బ్రౌజర్‌లో {name} తెరిచాను.",
           "website_fail": "నేను {name} తెరవలేకపోయాను. {reason}",
           "program_ok": "నేను {name} ప్రారంభించాను.",
           "program_fail": "నేను {name} ప్రారంభించలేకపోయాను. {reason}",
           "unknown_fail": "నేను అది చేయలేను. {reason}",
           "not_approved": "ఇది నా ఆమోదిత జాబితాలో లేదు.",
           "not_found": "ఈ కంప్యూటర్‌లో ప్రోగ్రామ్ కనబడలేదు.",
           "failed": "Windows ఒక లోపాన్ని నివేదించింది.",
           "no_browser": "ఏ బ్రౌజర్ కూడా స్పందించలేదు.",
           "unknown_tool": "ఈ చర్యకు మద్దతు లేదు.",
           "cannot_do": "క్షమించండి, నేను ఇంకా అది చేయలేను."},
    "ta": {"website_ok": "உங்கள் உலாவியில் {name} ஐத் திறந்துவிட்டேன்.",
           "website_fail": "{name} ஐத் திறக்க முடியவில்லை. {reason}",
           "program_ok": "{name} ஐத் தொடங்கிவிட்டேன்.",
           "program_fail": "{name} ஐத் தொடங்க முடியவில்லை. {reason}",
           "unknown_fail": "என்னால் அதைச் செய்ய முடியாது. {reason}",
           "not_approved": "இது என் அனுமதிக்கப்பட்ட பட்டியலில் இல்லை.",
           "not_found": "இந்தக் கணினியில் நிரல் கிடைக்கவில்லை.",
           "failed": "Windows ஒரு பிழையைத் தெரிவித்தது.",
           "no_browser": "எந்த உலாவியும் பதிலளிக்கவில்லை.",
           "unknown_tool": "இந்தச் செயல் ஆதரிக்கப்படவில்லை.",
           "cannot_do": "மன்னிக்கவும், என்னால் இதை இன்னும் செய்ய முடியாது."},
    "ml": {"website_ok": "ഞാൻ നിങ്ങളുടെ ബ്രൗസറിൽ {name} തുറന്നു.",
           "website_fail": "എനിക്ക് {name} തുറക്കാൻ കഴിഞ്ഞില്ല. {reason}",
           "program_ok": "ഞാൻ {name} ആരംഭിച്ചു.",
           "program_fail": "എനിക്ക് {name} ആരംഭിക്കാൻ കഴിഞ്ഞില്ല. {reason}",
           "unknown_fail": "എനിക്ക് അത് ചെയ്യാൻ കഴിയില്ല. {reason}",
           "not_approved": "ഇത് എന്റെ അംഗീകൃത പട്ടികയിൽ ഇല്ല.",
           "not_found": "ഈ കമ്പ്യൂട്ടറിൽ പ്രോഗ്രാം കണ്ടെത്തിയില്ല.",
           "failed": "Windows ഒരു പിശക് റിപ്പോർട്ട് ചെയ്തു.",
           "no_browser": "ഒരു ബ്രൗസറും പ്രതികരിച്ചില്ല.",
           "unknown_tool": "ഈ പ്രവർത്തനം പിന്തുണയ്ക്കുന്നില്ല.",
           "cannot_do": "ക്ഷമിക്കണം, എനിക്ക് ഇത് ഇതുവരെ ചെയ്യാൻ കഴിയില്ല."},
    "gu": {"website_ok": "મેં તમારા બ્રાઉઝરમાં {name} ખોલ્યું છે.",
           "website_fail": "હું {name} ખોલી શક્યો નહીં. {reason}",
           "program_ok": "મેં {name} શરૂ કર્યું છે.",
           "program_fail": "હું {name} શરૂ કરી શક્યો નહીં. {reason}",
           "unknown_fail": "હું તે કરી શકતો નથી. {reason}",
           "not_approved": "તે મારી મંજૂર યાદીમાં નથી.",
           "not_found": "આ કમ્પ્યુટર પર પ્રોગ્રામ મળ્યો નથી.",
           "failed": "Windows એ ભૂલની જાણ કરી.",
           "no_browser": "કોઈ બ્રાઉઝરે જવાબ આપ્યો નહીં.",
           "unknown_tool": "આ ક્રિયા સમર્થિત નથી.",
           "cannot_do": "માફ કરશો, હું હજી આ કરી શકતો નથી."},
    "pa": {"website_ok": "ਮੈਂ ਤੁਹਾਡੇ ਬ੍ਰਾਊਜ਼ਰ ਵਿੱਚ {name} ਖੋਲ੍ਹ ਦਿੱਤਾ ਹੈ।",
           "website_fail": "ਮੈਂ {name} ਨਹੀਂ ਖੋਲ੍ਹ ਸਕਿਆ। {reason}",
           "program_ok": "ਮੈਂ {name} ਸ਼ੁਰੂ ਕਰ ਦਿੱਤਾ ਹੈ।",
           "program_fail": "ਮੈਂ {name} ਸ਼ੁਰੂ ਨਹੀਂ ਕਰ ਸਕਿਆ। {reason}",
           "unknown_fail": "ਮੈਂ ਇਹ ਨਹੀਂ ਕਰ ਸਕਦਾ। {reason}",
           "not_approved": "ਇਹ ਮੇਰੀ ਮਨਜ਼ੂਰਸ਼ੁਦਾ ਸੂਚੀ ਵਿੱਚ ਨਹੀਂ ਹੈ।",
           "not_found": "ਇਸ ਕੰਪਿਊਟਰ 'ਤੇ ਪ੍ਰੋਗਰਾਮ ਨਹੀਂ ਮਿਲਿਆ।",
           "failed": "Windows ਨੇ ਇੱਕ ਗਲਤੀ ਦੱਸੀ।",
           "no_browser": "ਕਿਸੇ ਵੀ ਬ੍ਰਾਊਜ਼ਰ ਨੇ ਜਵਾਬ ਨਹੀਂ ਦਿੱਤਾ।",
           "unknown_tool": "ਇਹ ਕਾਰਵਾਈ ਸਮਰਥਿਤ ਨਹੀਂ ਹੈ।",
           "cannot_do": "ਮਾਫ਼ ਕਰਨਾ, ਮੈਂ ਅਜੇ ਇਹ ਨਹੀਂ ਕਰ ਸਕਦਾ।"},
    "ur": {"website_ok": "میں نے {name} آپ کے براؤزر میں کھول دیا ہے۔",
           "website_fail": "میں {name} نہیں کھول سکا۔ {reason}",
           "program_ok": "میں نے {name} شروع کر دیا ہے۔",
           "program_fail": "میں {name} شروع نہیں کر سکا۔ {reason}",
           "unknown_fail": "میں یہ نہیں کر سکتا۔ {reason}",
           "not_approved": "یہ میری منظور شدہ فہرست میں نہیں ہے۔",
           "not_found": "یہ پروگرام اس کمپیوٹر پر نہیں ملا۔",
           "failed": "Windows نے ایک خرابی کی اطلاع دی۔",
           "no_browser": "کسی براؤزر نے جواب نہیں دیا۔",
           "unknown_tool": "یہ عمل دستیاب نہیں ہے۔",
           "cannot_do": "معذرت، میں ابھی یہ نہیں کر سکتا۔"},
    "it": {"website_ok": "ho aperto {name} nel browser.",
           "website_fail": "non sono riuscito ad aprire {name}. {reason}",
           "program_ok": "ho avviato {name}.",
           "program_fail": "non sono riuscito ad avviare {name}. {reason}",
           "unknown_fail": "non posso farlo. {reason}",
           "not_approved": "Non è nella mia lista approvata.",
           "not_found": "Il programma non è stato trovato su questo computer.",
           "failed": "Windows ha segnalato un errore.",
           "no_browser": "Nessun browser ha risposto.",
           "unknown_tool": "Questa azione non è supportata.",
           "cannot_do": "mi dispiace, non posso ancora farlo."},
    "pt": {"website_ok": "abri {name} no seu navegador.",
           "website_fail": "não consegui abrir {name}. {reason}",
           "program_ok": "iniciei {name}.",
           "program_fail": "não consegui iniciar {name}. {reason}",
           "unknown_fail": "não posso fazer isso. {reason}",
           "not_approved": "Não está na minha lista aprovada.",
           "not_found": "O programa não foi encontrado neste computador.",
           "failed": "O Windows relatou um erro.",
           "no_browser": "Nenhum navegador respondeu.",
           "unknown_tool": "Essa ação não é suportada.",
           "cannot_do": "desculpe, ainda não consigo fazer isso."},
    "ru": {"website_ok": "я открыл {name} в вашем браузере.",
           "website_fail": "не удалось открыть {name}. {reason}",
           "program_ok": "я запустил {name}.",
           "program_fail": "не удалось запустить {name}. {reason}",
           "unknown_fail": "я не могу этого сделать. {reason}",
           "not_approved": "Этого нет в моём списке разрешённых.",
           "not_found": "Программа не найдена на этом компьютере.",
           "failed": "Windows сообщила об ошибке.",
           "no_browser": "Ни один браузер не ответил.",
           "unknown_tool": "Это действие не поддерживается.",
           "cannot_do": "извините, я пока не могу этого сделать."},
    "ar": {"website_ok": "لقد فتحتُ {name} في متصفحك.",
           "website_fail": "لم أتمكن من فتح {name}. {reason}",
           "program_ok": "لقد شغّلتُ {name}.",
           "program_fail": "لم أتمكن من تشغيل {name}. {reason}",
           "unknown_fail": "لا أستطيع فعل ذلك. {reason}",
           "not_approved": "إنه ليس في قائمتي المعتمدة.",
           "not_found": "لم يُعثر على البرنامج في هذا الحاسوب.",
           "failed": "أبلغ Windows عن خطأ.",
           "no_browser": "لم يستجب أي متصفح.",
           "unknown_tool": "هذا الإجراء غير مدعوم.",
           "cannot_do": "عذرًا، لا أستطيع فعل ذلك بعد."},
}

TOOL_KEYS = {"open_website": "website", "open_program": "program"}


def phrase(language, key):
    """One sentence from PHRASES, falling back to English if it's missing."""
    return PHRASES.get(language, PHRASES["en"]).get(key) or PHRASES["en"][key]


# Said when Gemma keeps claiming an action without asking Python to do it.
CANNOT_DO = {code: words["cannot_do"] for code, words in PHRASES.items()}

# Phrases that claim an action was done (or is being done). If Gemma's reply
# contains one of these but it did NOT call a tool, the reply is blocked.
CLAIM_PATTERN = re.compile(
    # English: "I've opened", "I opened", "I'm opening", "I'll open", "Opening YouTube"
    r"\bi(?:'ve| have)\s+(?:just\s+)?(?:opened|launched|started|set|created|added|played|"
    r"sent|closed)\b"
    r"|\bi\s+(?:just\s+)?(?:opened|launched|started)\b"
    r"|\bi(?:'m| am)\s+(?:now\s+)?(?:opening|launching|starting|playing)\b"
    r"|\bi(?:'ll| will)\s+(?:now\s+)?(?:open|launch|start|play|set)\b"
    r"|\bopening\b|\bhas been opened\b|\bis now open\b"
    r"|now playing|\bplaying\b[^.!?]{0,40}\bnow\b"
    # Turkish: "açtım" (I opened), "açıyorum" (I'm opening), "başlattım" (I started) ...
    r"|açtım|açıyorum|açacağım|başlattım|başlatıyorum|başlatacağım|ayarladım|kurdum|ekledim"
    # Spanish: "he abierto" (I have opened), "abriendo" (opening), "voy a abrir" ...
    r"|he abierto|\babrí\b|abriendo|voy a abrir|ahora abro|he iniciado|inicié|iniciando"
    r"|he configurado|he añadido|reproduciendo|se ha abierto"
    # French: "j'ai ouvert" (I opened), "j'ouvre" (I'm opening), "je vais ouvrir" ...
    # ("que j'ouvre" = "that I open", as in "do you want me to open", is an offer)
    r"|j['’]ai (?:ouvert|lancé|démarré|ajouté|réglé)|(?<!que )j['’]ouvre\b|(?<!que )je lance\b"
    r"|je vais (?:ouvrir|lancer)"
    r"|ouverture de|est maintenant ouvert"
    # German: "habe ... geöffnet" (have opened), "ich öffne" (I'm opening) ...
    r"|\bhabe\b[^.!?]{0,40}\b(?:geöffnet|gestartet|hinzugefügt|eingestellt)\b"
    r"|\bich (?:öffne|starte)\b|wird (?:jetzt )?geöffnet|ist jetzt geöffnet"
    # Hindi: "खोल दिया" (opened), "खोल रहा" (opening), "शुरू कर दिया" (started) ...
    r"|खोल दिया|खोल दी|खोल रहा|खोल रही|खोलता हूँ|शुरू कर दिया|चालू कर दिया|शुरू कर रहा"
    # Chinese: "已打开" (opened), "正在打开" (opening), "已启动" (started) ...
    r"|已打开|已经打开|已为您打开|正在打开|已启动|已经启动|正在启动|为您打开了"
    # Japanese: "開きました" (opened), "開いています" (opening), "起動しました" (started) ...
    r"|開きました|開いています|開きます|起動しました|起動します|起動しています"
    # Kannada: "ತೆರೆದಿದ್ದೇನೆ" (I have opened), "ತೆರೆಯುತ್ತಿದ್ದೇನೆ" (I'm opening) ...
    r"|ತೆರೆದಿದ್ದೇನೆ|ತೆರೆಯುತ್ತಿದ್ದೇನೆ|ತೆರೆದೆ|ಪ್ರಾರಂಭಿಸಿದ್ದೇನೆ|ಪ್ರಾರಂಭಿಸುತ್ತಿದ್ದೇನೆ"
    # Bengali, Marathi, Telugu, Tamil, Malayalam, Gujarati, Punjabi, Urdu
    r"|খুলেছি|খুলছি|চালু করেছি|চালু করছি"
    r"|उघडले|उघडत आहे|सुरू केले|सुरू करत आहे"
    r"|తెరిచాను|తెరుస్తున్నాను|ప్రారంభించాను|ప్రారంభిస్తున్నాను"
    r"|திறந்துவிட்டேன்|திறந்தேன்|திறக்கிறேன்|தொடங்கிவிட்டேன்|தொடங்கினேன்"
    r"|തുറന്നു|തുറക്കുന്നു|ആരംഭിച്ചു"
    r"|ખોલ્યું|ખોલી રહ્યો|શરૂ કર્યું"
    r"|ਖੋਲ੍ਹ ਦਿੱਤਾ|ਖੋਲ੍ਹ ਰਿਹਾ|ਸ਼ੁਰੂ ਕਰ ਦਿੱਤਾ"
    r"|کھول دیا|کھول دی|کھول رہا|شروع کر دیا|چلا دیا"
    # Italian, Portuguese, Russian, Arabic
    r"|ho aperto|ho avviato|ho impostato|sto aprendo|sto avviando"
    r"|\babri\b|iniciei|estou abrindo|vou abrir|configurei"
    r"|открыл|открыла|запустил|запустила|открываю|запускаю"
    r"|فتحت|قمت بفتح|شغلت|شغّلت|جارٍ فتح|جاري فتح",
    re.IGNORECASE,
)


# Things Jarvis could act on. A claim only counts if its sentence mentions one
# of these (or an approved name), so normal answers like "the opening ceremony"
# or "I'll start you off with Interstellar" are NOT blocked.
ACTION_TARGETS = re.compile(
    # (English "app"/"program" are left out: "build a to-do app" is advice, not a claim.)
    r"browser|website|web ?site|web ?page|\bsite\b|"
    r"\btimer|alarm|reminder|playlist|\bsong\b|music|e-?mail|webcam|camera|\bfile\b|\btab\b|"
    r"tarayıcı|uygulama|zamanlayıcı|müzik|şarkı|e-posta|kamera|dosya|sekme|"
    r"navegador|sitio|página|programa|aplicación|temporizador|alarma|música|canción|correo|"
    r"cámara|archivo|pestaña|"
    r"navigateur|programme|minuteur|alarme|musique|chanson|courriel|caméra|fichier|onglet|"
    r"webseite|programm|anwendung|wecker|musik|\blied\b|kamera|datei|"
    r"ब्राउज़र|वेबसाइट|साइट|प्रोग्राम|ऐप|टाइमर|अलार्म|संगीत|गाना|ईमेल|कैमरा|फ़ाइल|"
    r"浏览器|网站|网页|程序|应用|计时器|闹钟|音乐|歌曲|邮件|摄像头|相机|文件|"
    r"ブラウザ|サイト|ウェブ|プログラム|アプリ|タイマー|アラーム|音楽|メール|カメラ|ファイル|"
    r"ಬ್ರೌಸರ್|ವೆಬ್‌ಸೈಟ್|ಸೈಟ್|ಪ್ರೋಗ್ರಾಂ|ಆ್ಯಪ್|ಟೈಮರ್|ಅಲಾರಾಂ|ಸಂಗೀತ|ಹಾಡು|ಇಮೇಲ್|ಕ್ಯಾಮೆರಾ|ಫೈಲ್|"
    r"ব্রাউজার|ওয়েবসাইট|প্রোগ্রাম|অ্যাপ|গান|সঙ্গীত|টাইমার|"
    r"ब्राउझर|ॲप|गाणे|टायमर|"
    r"బ్రౌజర్|వెబ్‌సైట్|ప్రోగ్రామ్|యాప్|పాట|సంగీతం|టైమర్|"
    r"உலாவி|இணையதளம்|நிரல்|செயலி|பாடல்|இசை|டைமர்|"
    r"ബ്രൗസർ|വെബ്സൈറ്റ്|പ്രോഗ്രാം|ആപ്പ്|പാട്ട്|സംഗീതം|ടൈമർ|"
    r"બ્રાઉઝર|વેબસાઇટ|પ્રોગ્રામ|એપ|ગીત|સંગીત|ટાઈમર|"
    r"ਬ੍ਰਾਊਜ਼ਰ|ਵੈੱਬਸਾਈਟ|ਪ੍ਰੋਗਰਾਮ|ਐਪ|ਗੀਤ|ਸੰਗੀਤ|ਟਾਈਮਰ|"
    r"براؤزر|ویب سائٹ|پروگرام|ایپ|موسیقی|گانا|ٹائمر|"
    r"\bsito\b|programma|applicazione|musica|canzone|"
    r"aplicativo|"
    r"браузер|сайт|программ|приложени|музык|песн|таймер|будильник|"
    r"متصفح|موقع|برنامج|تطبيق|موسيقى|أغنية|مؤقت",
    re.IGNORECASE,
)

# The USER asking for an action ("open...", "play...", "aç", "abre", "打开"...).
# Then any claim in the reply counts, even "Opening it now!" with no name.
ACTION_REQUEST = re.compile(
    r"\b(?:open|launch|start|run|play|set|close|send|turn on)\b"
    r"|\baç\b|açar mısın|başlat|\bçal\b|ayarla|kapat|gönder"
    r"|\babre\b|\babrir\b|inicia|\bpon\b|reproduce|configura|cierra|envía"
    r"|\bouvre\b|\blance\b|démarre|\bjoue\b|\bmets\b|règle|\bferme\b|envoie"
    r"|öffne|starte|\bspiel\b|\bstell\b|schließ|sende"
    r"|खोलो|खोलें|खोल दो|चलाओ|चलाएँ|शुरू करो|बजाओ|लगाओ|भेजो|बंद करो"
    r"|打开|启动|运行|播放|设置|关闭|发送"
    r"|開いて|開けて|起動して|再生して|設定して|閉じて|送って|かけて"
    r"|ತೆರೆ|ಪ್ರಾರಂಭಿಸು|ಹಾಕು|ಪ್ಲೇ ಮಾಡು|ಕಳುಹಿಸು|ಮುಚ್ಚು"
    r"|খোলো|খুলুন|চালু করো|চালাও|বন্ধ করো"
    r"|उघड|सुरू कर|लाव|बंद कर"
    r"|తెరువు|తెరవండి|ప్రారంభించు|ప్లే చేయి"
    r"|திறக்கவும்|திற\b|தொடங்கு|இயக்கு"
    r"|തുറക്കൂ|തുറക്കുക|ആരംഭിക്കൂ|പ്ലേ ചെയ്യൂ"
    r"|ખોલો|શરૂ કરો|ચલાવો"
    r"|ਖੋਲ੍ਹੋ|ਸ਼ੁਰੂ ਕਰੋ|ਚਲਾਓ"
    r"|کھولو|کھولیں|چلاؤ|شروع کرو|بند کرو"
    r"|\bapri\b|\bavvia\b|\bmetti\b|riproduci|imposta|\bchiudi\b"
    r"|\babra\b|\binicie\b|\btoque\b|\bcoloque\b|\bfeche\b"
    r"|открой|запусти|включи|поставь|закрой"
    r"|افتح|شغل|شغّل|أغلق",
    re.IGNORECASE,
)

SENTENCE_SPLIT = re.compile(r"(?<=[.!?。！？।؟۔])\s*")


def claims_action(text, user_text="", names=()):
    """
    True if Gemma's reply CLAIMS an action that Python didn't do.

    A sentence counts as a claim when it says something was (or is being, or
    will be) done AND it is about something Jarvis could act on: a browser,
    app, timer, music..., or one of the approved names. If the user's request
    itself asked for an action, any claim counts.
    Offers and questions ("I can open...", "Shall I open...?") never count.
    """
    if ACTION_REQUEST.search(user_text or ""):
        return bool(CLAIM_PATTERN.search(text))
    lowered_names = [name.lower() for name in names if name]
    for sentence in SENTENCE_SPLIT.split(text):
        if not CLAIM_PATTERN.search(sentence):
            continue
        lowered = sentence.lower()
        if ACTION_TARGETS.search(sentence) or any(name in lowered for name in lowered_names):
            return True
    return False


KNOWN_NAMES = {"youtube": "YouTube", "github": "GitHub", "linkedin": "LinkedIn",
               "chatgpt": "ChatGPT", "pycharm": "PyCharm", "vscode": "VS Code"}


def pretty(name):
    """'youtube' -> 'YouTube', 'vcu' -> 'VCU', 'notepad' -> 'Notepad'.
    Names you typed with capitals in settings.json stay as-is."""
    if name != name.lower():
        return name
    if name in KNOWN_NAMES:
        return KNOWN_NAMES[name]
    return name.upper() if len(name) <= 3 else name.capitalize()


class ToolBox:
    def __init__(self, settings):
        # Keys are matched without caring about capitals: "YouTube" == "youtube".
        self.websites = {k.strip().lower(): v for k, v in settings.get("approved_websites", {}).items()}
        self.programs = {k.strip().lower(): v for k, v in settings.get("approved_programs", {}).items()}
        self.names = {k.strip().lower(): pretty(k.strip())
                      for table in ("approved_websites", "approved_programs")
                      for k in settings.get(table, {})}

    # --- What Gemma is told ---------------------------------------------
    def schemas(self):
        """Tool descriptions sent to Gemma 4 (Ollama's function-calling format)."""
        return [
            {"type": "function", "function": {
                "name": "open_website",
                "description": "Open an approved website in the user's web browser. Only call "
                               "this when the user asks to open, show or go to one of these "
                               "websites: " + ", ".join(self.websites),
                "parameters": {"type": "object", "required": ["name"], "properties": {
                    "name": {"type": "string", "enum": list(self.websites),
                             "description": "Which approved website to open."}}}}},
            {"type": "function", "function": {
                "name": "open_program",
                "description": "Start an approved program on the user's computer. Only call "
                               "this when the user asks to open, start or run one of these "
                               "programs: " + ", ".join(self.programs),
                "parameters": {"type": "object", "required": ["name"], "properties": {
                    "name": {"type": "string", "enum": list(self.programs),
                             "description": "Which approved program to start."}}}}},
        ]

    def summary(self):
        """One line for the system prompt, so Jarvis can answer 'what can you open?'."""
        return (f"Approved websites: {', '.join(map(pretty, self.websites)) or 'none'}. "
                f"Approved programs: {', '.join(map(pretty, self.programs)) or 'none'}.")

    # --- Running a tool (never raises) ------------------------------------
    def run(self, tool, arguments):
        """
        Validate and run one tool request from Gemma.
        Returns a result dict:
            ok      True only if Python confirmed the action worked
            log     English line for the SYSTEM ACTIVITY panel
            tool    tool name, item: display name, reason: why it failed
        """
        arguments = arguments if isinstance(arguments, dict) else {}
        wanted = str(arguments.get("name", "")).strip()
        try:
            if tool == "open_website":
                return self._open_website(wanted)
            if tool == "open_program":
                return self._open_program(wanted)
            return self._result(False, "unknown", wanted or tool, "unknown_tool",
                                f"Refused unknown tool '{tool}' (not one of Jarvis's tools)")
        except Exception as error:      # a tool must never crash Jarvis
            return self._result(False, tool, wanted, "failed", f"{tool} failed: {error}")

    def _match(self, wanted, table):
        """Find wanted in an approved table, forgiving spaces and small typos
        ('you tube' -> 'youtube'). Returns the key or None."""
        key = wanted.lower().strip()
        if key in table:
            return key
        squashed = re.sub(r"[\s.\-_']", "", key)
        for name in table:
            if re.sub(r"[\s.\-_']", "", name) == squashed:
                return name
        close = difflib.get_close_matches(key, list(table), n=1, cutoff=0.85)
        return close[0] if close else None

    def _open_website(self, wanted):
        key = self._match(wanted, self.websites)
        if key is None:
            return self._result(False, "open_website", wanted, "not_approved",
                                f"Refused to open website '{wanted}': not on the approved list")
        url = self.websites[key]
        if not url.lower().startswith(("http://", "https://")):
            return self._result(False, "open_website", key, "failed",
                                f"Approved entry '{key}' is not a web address: {url}")
        if webbrowser.open(url):        # True = a browser accepted the address
            return self._result(True, "open_website", key, None, f"Opened website: {url}")
        return self._result(False, "open_website", key, "no_browser",
                            f"Unable to open website {url}: no browser responded")

    def _open_program(self, wanted):
        key = self._match(wanted, self.programs)
        if key is None:
            return self._result(False, "open_program", wanted, "not_approved",
                                f"Refused to open program '{wanted}': not on the approved list")
        path = os.path.expandvars(self.programs[key])   # allows %LOCALAPPDATA%\... paths
        try:
            # A list (not a shell command string), so nothing else can be run.
            process = subprocess.Popen([path])
        except FileNotFoundError:
            return self._result(False, "open_program", key, "not_found",
                                f"Unable to open application '{pretty(key)}': {path} not found")
        except OSError as error:
            return self._result(False, "open_program", key, "failed",
                                f"Unable to open application '{pretty(key)}': {error}")

        # Verify: give it a second, then check the process.
        time.sleep(1.0)
        code = process.poll()
        if code is None:
            return self._result(True, "open_program", key, None,
                                f"Started program: {pretty(key)} ({path}, process "
                                f"{process.pid} is running)")
        if code == 0:
            # Some Windows apps (like Calculator) start a separate app and exit 0.
            return self._result(True, "open_program", key, None,
                                f"Started program: {pretty(key)} ({path} launched the app "
                                f"and exited normally)")
        return self._result(False, "open_program", key, "failed",
                            f"Unable to open application '{pretty(key)}': it exited "
                            f"immediately with code {code}")

    def _result(self, ok, tool, item, reason, log):
        return {"ok": ok, "tool": tool, "item": self.names.get(item, pretty(item) if item else "it"),
                "reason": reason, "log": log}


def capitalize_first(text, language="en"):
    """Make the first letter a capital: 'he abierto...' -> 'He abierto...'.
    Turkish needs care: a capital 'i' is 'İ' (with a dot)."""
    for index, ch in enumerate(text):
        if ch.isalpha():
            upper = "İ" if (language == "tr" and ch == "i") else ch.upper()
            return text[:index] + upper + text[index + 1:]
    return text


def describe(results, language, title=None):
    """Build what Jarvis says from REAL tool results, e.g.
    'Your Majesty, I've opened YouTube in your browser.'  (title=None: no title)"""
    sentences = []
    for result in results:
        kind = TOOL_KEYS.get(result["tool"], "unknown")
        if kind == "unknown":
            template = phrase(language, "unknown_fail")
        else:
            template = phrase(language, f"{kind}_{'ok' if result['ok'] else 'fail'}")
        reason = phrase(language, result["reason"]) if result.get("reason") else ""
        sentence = template.format(name=result["item"], reason=reason).strip()
        if sentences or not title:             # sentences start with a capital
            sentence = capitalize_first(sentence, language)
        sentences.append(sentence)
    # Chinese and Japanese don't put spaces between sentences.
    text = ("" if language in ("zh", "ja") else " ").join(sentences)
    return f"{title}{TITLE_SEPARATORS.get(language, ', ')}{text}" if title else text

