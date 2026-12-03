from __future__ import annotations

from contextvars import ContextVar


SUPPORTED_LANGUAGES = {"ru", "uz"}
_current_language: ContextVar[str] = ContextVar("current_language", default="ru")

_UZBEK_TRANSLATIONS = {
    "Готов работать с аудио и видео.": "Audio va video bilan ishlashga tayyorman.",
    "Пришли аудио, voice, видео или медиа-файл документом.": "Audio, voice, video yoki media faylni hujjat sifatida yuboring.",
    "Я смогу изменить название, исполнителя и альбом, обрезать файл, ": "Trek nomi, ijrochi va albomni o‘zgartira olaman, faylni kesaman, ",
    "конвертировать аудио, объединять треки, добавлять voice tag и фоновую музыку ": (
        "audioni formatga o‘tkazaman, treklarni birlashtiraman, voice tag va fon musiqasini qo‘shaman, "
    ),
    "с регулировкой громкости, а также извлекать аудиодорожку из видео.": (
        "ovozini sozlayman va videodan audio ajrataman."
    ),
    "Язык можно изменить командой /language.": "Tilni /language buyrug‘i bilan o‘zgartirish mumkin.",
    "Лимиты сейчас: вход до <b>": "Joriy limitlar: kiruvchi fayl <b>",
    " MB</b>, выход до <b>": " MB</b>, chiquvchi fayl <b>",
    "</b>, параллельных обработок: <b>": "</b>, bir vaqtdagi jarayonlar: <b>",
    "Это приватный бот. Открой его по пригласительной ссылке или попроси владельца добавить твой user_id.": (
        "Bu xususiy bot. Taklif havolasi orqali kiring yoki egasidan user_id’ingizni ruxsat etilganlar ro‘yxatiga qo‘shishini so‘rang."
    ),
    "Нет доступа": "Ruxsat yo‘q",
    "Сначала пришли аудио или видео файл.": "Avval audio yoki video fayl yuboring.",
    "Временный файл уже очищен. Пришли его заново.": "Vaqtinchalik fayl o‘chirildi. Uni qayta yuboring.",
    "не задано": "kiritilmagan",
    "нет": "yo‘q",
    "есть, но текущий формат может её не сохранить": "bor, lekin joriy format uni saqlamasligi mumkin",
    "есть": "bor",
    "unknown": "noma’lum",
    "файл": "fayl",
    "без аудио": "audiosiz",
    "Аудио: ": "Audio: ",
    "Видео: ": "Video: ",
    "Техническая информация": "Texnik ma’lumot",
    "Текущий файл": "Joriy fayl",
    "Файл: ": "Fayl: ",
    "Размер: ": "Hajmi: ",
    "Длительность: ": "Davomiyligi: ",
    "Формат: ": "Format: ",
    "Контейнер: ": "Konteyner: ",
    "Битрейт: ": "Bitreyt: ",
    "Метаданные": "Metama’lumotlar",
    "Название: ": "Nomi: ",
    "Исполнитель: ": "Ijrochi: ",
    "Альбом: ": "Albom: ",
    "Аватарка: ": "Muqova: ",
    "Громкость фоновой музыки: ": "Fon musiqasi ovozi: ",
    "Файл отправится только по кнопке <b>Получить файл</b>.": "Fayl faqat <b>Faylni olish</b> tugmasi bosilganda yuboriladi.",
    "Не смог прочитать файл:": "Faylni o‘qib bo‘lmadi:",
    "Сервер занят другой обработкой. Задача в очереди.": "Server boshqa vazifa bilan band. Vazifa navbatga qo‘yildi.",
    "Добавляю фоновую музыку с громкостью ": "Fon musiqasi qo‘shilmoqda, ovoz balandligi ",
    "Не получилось добавить фоновую музыку:": "Fon musiqasini qo‘shib bo‘lmadi:",
    "Фоновая музыка добавлена. Громкость можно изменить кнопками или ввести числом.": (
        "Fon musiqasi qo‘shildi. Ovozini tugmalar bilan yoki foizni kiritib o‘zgartirishingiz mumkin."
    ),
    "Файл получился слишком большим для отправки через текущий Bot API: ": "Fayl joriy Bot API orqali yuborish uchun juda katta: ",
    "Лимит настроен: ": "Belgilangan limit: ",
    "Файл отправлен: ": "Fayl yuborildi: ",
    "Можно продолжить менять этот же файл или завершить обработку.": "Shu faylni tahrirlashda davom etishingiz yoki ishlov berishni yakunlashingiz mumkin.",
    "Сервер сейчас занят другой обработкой. Я поставил задачу в очередь.": "Server boshqa vazifa bilan band. Vazifangiz navbatga qo‘yildi.",
    "Не получилось обработать файл:": "Faylga ishlov berib bo‘lmadi:",
    "Готово. Текущее состояние файла:": "Tayyor. Faylning joriy holati:",
    "Доступ открыт.": "Kirishga ruxsat berildi.",
    "Вход: ": "Kirish: ",
    "Выход: ": "Chiqish: ",
    "Очередь: ": "Navbat: ",
    "Временные файлы живут: ": "Vaqtinchalik fayllar saqlanishi: ",
    " мин.": " daqiqa",
    "user_id: ": "Foydalanuvchi IDsi: ",
    "username: ": "Foydalanuvchi nomi: ",
    "Ок, текущий ввод отменён.": "Joriy amal bekor qilindi.",
    "Обработка завершена.": "Ishlov berish yakunlandi.",
    "Активного файла нет.": "Faol fayl yo‘q.",
    "Пока принимаю только аудио, voice, видео и audio/video документы.": "Hozircha audio, voice, video va audio/video hujjatlarini qabul qilaman.",
    "Файл слишком большой: ": "Fayl hajmi limitdan katta: ",
    "Текущий лимит входа: ": "Kirish fayli limiti: ",
    "Для этой операции отправьте аудио- или voice-файл.": "Bu amal uchun audio yoki voice fayl yuboring.",
    "Birlashtirish uchun maksimal 20 ta audio qabul qilinadi.": "Birlashtirish uchun ko‘pi bilan 20 ta audio qabul qilinadi.",
    "Не удалось скачать файл:": "Faylni yuklab olib bo‘lmadi:",
    "Добавлен аудиофайл. В списке ": "Audio qo‘shildi. Ro‘yxatda ",
    " файлов.": " ta fayl bor.",
    "Объединить": "Birlashtirish",
    "Отмена": "Bekor qilish",
    "Не удалось скачать voice tag:": "Voice tagni yuklab olib bo‘lmadi:",
    "Добавляю voice tag в начало трека": "Voice tag trek boshiga qo‘shilmoqda",
    "Добавляю тишину в начало и конец (": "Boshiga va oxiriga sukut qo‘shilmoqda (",
    " с)": " soniya)",
    "Не удалось скачать фоновую музыку:": "Fon musiqasini yuklab olib bo‘lmadi:",
    "Скачиваю файл...": "Fayl yuklab olinmoqda...",
    "Не смог скачать файл из Telegram. Если файл больше 20 MB, нужен локальный Telegram Bot API server.": (
        "Faylni Telegram’dan yuklab olib bo‘lmadi. Fayl 20 MB dan katta bo‘lsa, mahalliy Telegram Bot API serveri kerak."
    ),
    "Файл скачался, но превышает лимит: ": "Fayl yuklandi, lekin limitdan katta: ",
    "Файл принят: ": "Fayl qabul qilindi: ",
    "Поставил извлечение аудио в очередь.": "Audioni ajratish navbatga qo‘yildi.",
    "Это видео. Сразу извлекаю аудиодорожку в MP3...": "Bu video. Audio yo‘li MP3 formatida ajratilmoqda...",
    "Не получилось извлечь аудио:": "Audioni ajratib bo‘lmadi:",
    "Аудиодорожка готова. Теперь можно работать с ней как с обычным аудио.": "Audio tayyor. Endi u bilan oddiy audio kabi ishlashingiz mumkin.",
    "Сначала пришли файл": "Avval fayl yuboring",
    "Для объединения сначала отправьте аудиофайл.": "Birlashtirish uchun avval audio fayl yuboring.",
    "Текущий трек будет первым. Отправьте остальные треки по порядку, затем нажмите «Объединить». /cancel — отмена.": (
        "Joriy trek birinchi bo‘ladi. Qolgan treklarni kerakli tartibda yuboring va «Birlashtirish»ni bosing. Bekor qilish: /cancel."
    ),
    "Объединение отменено.": "Birlashtirish bekor qilindi.",
    "Отправьте ещё хотя бы один аудиофайл для объединения.": "Birlashtirish uchun yana kamida bitta audio yuboring.",
    "Объединяю аудиофайлы (": "Audio fayllar birlashtirilmoqda (",
    " шт.)": " ta)",
    "Voice tag можно добавить только к аудиофайлу.": "Voice tagni faqat audio faylga qo‘shish mumkin.",
    "Отправьте voice- или аудиофайл, который нужно добавить в начало трека.": "Trek boshiga qo‘shish uchun voice yoki audio fayl yuboring.",
    "Фоновую музыку можно добавить только к аудиофайлу.": "Fon musiqasini faqat audio faylga qo‘shish mumkin.",
    "Отправьте аудио для фона. Оно будет повторяться до конца основного трека.": "Fon musiqasi faylini yuboring. U asosiy trek tugaguncha takrorlanadi.",
    "Avval fon musiqasini qo‘shing.": "Avval fon musiqasini qo‘shing.",
    "Yangi ovoz balandligini 0–100 oralig‘ida foiz bilan yuboring.": "Yangi ovoz balandligini 0–100 oralig‘ida foizda yuboring.",
    "Некорректное управление громкостью.": "Ovoz boshqaruvi noto‘g‘ri.",
    "Пришли следующий файл.": "Keyingi faylni yuboring.",
    "Название трека меняю только для аудио.": "Trek nomini faqat audioda o‘zgartiraman.",
    "Напиши новое название трека.": "Yangi trek nomini yuboring.",
    "Исполнителя меняю только для аудио.": "Ijrochini faqat audioda o‘zgartiraman.",
    "Напиши нового исполнителя.": "Yangi ijrochi nomini yuboring.",
    "Альбом меняю только для аудио.": "Albomni faqat audioda o‘zgartiraman.",
    "Напиши название альбома.": "Albom nomini yuboring.",
    "Аватарку меняю только для аудио.": "Muqovani faqat audioda o‘zgartiraman.",
    "Пришли фото, которое нужно поставить как аватарку аудио.": "Audio muqovasi uchun rasm yuboring.",
    "Конвертирую в ": "Formatga o‘tkazilmoqda: ",
    "Извлекаю аудио в ": "Audio formatda ajratilmoqda: ",
    "Название трека": "Trek nomi",
    "Исполнитель": "Ijrochi",
    "Альбом": "Albom",
    "Пришли название текстом.": "Nomni matn shaklida yuboring.",
    "Пришли исполнителя текстом.": "Ijrochi nomini matn shaklida yuboring.",
    "Пришли название альбома текстом.": "Albom nomini matn shaklida yuboring.",
    "Аватарку можно поставить только для аудио.": "Muqovani faqat audioda o‘rnatish mumkin.",
    "Поставил аватарку в очередь.": "Muqova navbatga qo‘yildi.",
    "Готовлю аватарку...": "Muqova tayyorlanmoqda...",
    "Не получилось поставить аватарку:": "Muqovani o‘rnatib bo‘lmadi:",
    "Аватарка обновлена.": "Muqova yangilandi.",
    "Аватарка сохранена. Текущий формат может не хранить обложку, но она встроится после конвертации в MP3 или M4A.": (
        "Muqova saqlandi. Joriy format muqovani saqlamasligi mumkin, lekin MP3 yoki M4A ga o‘tkazilganda qo‘shiladi."
    ),
    "Пришли именно фото для аватарки или нажми /cancel.": "Muqova uchun rasm yuboring yoki /cancel ni bosing.",
    "Пришли интервал текстом, например 00:10-01:25.": "Kesish oralig‘ini matn ko‘rinishida yuboring, masalan 00:10-01:25.",
    "Не понял интервал. Пример: ": "Oraliqni tushunmadim. Misol: ",
    " или ": " yoki ",
    "секунды": "soniya",
    "Обрезаю": "Kesilmoqda",
    "Выбери действие кнопкой ниже.": "Quyidagi tugmalardan birini tanlang.",
    "Информация": "Ma’lumot",
    "Аватарка": "Muqova",
    "Объединить аудио": "Audioni birlashtirish",
    "Добавить voice tag": "Voice tag qo‘shish",
    "Добавить фоновую музыку": "Fon musiqasini qo‘shish",
    "Тишина по 2 секунды": "Boshida va oxirida 2 soniya sukut",
    "Тишина по 3 секунды": "Boshida va oxirida 3 soniya sukut",
    "Фон: ": "Fon: ",
    "Фон −10%": "Fon −10%",
    "Фон +10%": "Fon +10%",
    "Обрезать": "Kesish",
    "Получить файл": "Faylni olish",
    "Завершить обработку": "Ishlovni yakunlash",
    "Новый язык сохранён.": "Yangi til saqlandi.",
    "Выберите язык / Tilni tanlang": "Tilni tanlang / Выберите язык",
    "Русский": "Русский",
    "O‘zbekcha": "O‘zbekcha",
    "Язык изменён.": "Til o‘zgartirildi.",
    "Проверьте значение.": "Qiymatni tekshiring.",
    "Добавлять тишину можно только к аудиофайлу.": "Sukutni faqat audio faylga qo‘shish mumkin.",
    "Для объединения можно добавить не более 20 аудиофайлов.": "Birlashtirish uchun ko‘pi bilan 20 ta audio fayl yuborish mumkin.",
    "Сначала добавьте фоновую музыку.": "Avval fon musiqasini qo‘shing.",
    "Отправьте новую громкость в процентах от 0 до 100.": "Yangi ovoz balandligini 0–100 oralig‘ida foizda yuboring.",
    "Введите целое число, например 25.": "Butun son kiriting, masalan 25.",
    "Громкость должна быть от 0 до 100%.": "Ovoz balandligi 0 dan 100 foizgacha bo‘lishi kerak.",
    "Для объединения нужно как минимум два аудиофайла.": "Birlashtirish uchun kamida ikkita audio fayl kerak.",
    "Некорректный источник метаданных.": "Metama’lumot manbasi noto‘g‘ri.",
    "Громкость фоновой музыки должна быть от 0 до 100%.": "Fon musiqasi ovozi 0 dan 100 foizgacha bo‘lishi kerak.",
    "Обработка заняла слишком много времени и была остановлена.": "Ishlov juda uzoq davom etdi va to‘xtatildi.",
    "ffmpeg не создал выходной файл.": "ffmpeg natija faylini yaratmadi.",
    "Неподдерживаемый формат: ": "Qo‘llab-quvvatlanmaydigan format: ",
    "ffprobe вернул некорректный JSON.": "ffprobe noto‘g‘ri JSON qaytardi.",
    "Длительность должна быть 2 или 3 секунды.": "Davomiylik 2 yoki 3 soniya bo‘lishi kerak.",
    "Сервер сейчас занят другой обработкой. Поставил извлечение аудио в очередь.": (
        "Server boshqa vazifa bilan band. Audioni ajratish navbatga qo‘yildi."
    ),
    "Сервер сейчас занят другой обработкой. Поставил аватарку в очередь.": (
        "Server boshqa vazifa bilan band. Muqova navbatga qo‘yildi."
    ),
    "Обновляю название трека": "Trek nomi yangilanmoqda",
    "Обновляю исполнителя": "Ijrochi yangilanmoqda",
    "Обновляю альбом": "Albom yangilanmoqda",
    "Интервал должен содержать": "Oraliq quyidagini o‘z ichiga olishi kerak",
    "ffmpeg вернул ошибку.": "ffmpeg xatolik qaytardi.",
}

_SORTED_TRANSLATIONS = sorted(
    _UZBEK_TRANSLATIONS.items(),
    key=lambda item: len(item[0]),
    reverse=True,
)


def current_language() -> str:
    return _current_language.get()


def set_current_language(language: str | None) -> None:
    _current_language.set(language if language in SUPPORTED_LANGUAGES else "ru")


def tr(text: str, language: str | None = None) -> str:
    selected_language = language or current_language()
    if selected_language != "uz":
        return text
    for source, translation in _SORTED_TRANSLATIONS:
        text = text.replace(source, translation)
    return text
