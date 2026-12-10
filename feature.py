import os
import re
import html
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlsplit
import importlib.util
from pathlib import Path


# =========================================================
# CONFIG
# =========================================================

SITE_URL = "https://blog.mexc.com"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")

DROPEE_POST_ID = 340602
DROPEE_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/6939"

WOTD_POST_ID = 340608
WOTD_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/25514"

RED_PACKET_POST_ID = 340688
RED_PACKET_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/26104"

TOWER_POST_ID = 358161
TOWER_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/14474"

GARDEN_GUARD_POST_ID = 358352
GARDEN_GUARD_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/62093"

PANDAFIT_POST_ID = 358365
PANDAFIT_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/20761"

PIXEL_WARS_POST_ID = 358369
PIXEL_WARS_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/61625"

GIFT_KOMBAT_POST_ID = 358374
GIFT_KOMBAT_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/34561"

BULLISH_FARM_POST_ID = 358383
BULLISH_FARM_SOURCE = "https://miningcombo.com/wp-json/wp/v2/pages/5294"

RED_PACKET_QUIZ_POST_ID = 361203
RED_PACKET_QUIZ_SOURCE = "https://redpacketcode.com/redpacket-quiz"
RED_PACKET_QUIZ_MORE_URL = "https://redpacketcode.com/load_quizzes.php"
RED_PACKET_QUIZ_REFERER = "https://miningcombo.com/red-packet-quiz/"

LATEST_NEWS_POSTS = [
    {
        "enabled": True,
        "post_id": DROPEE_POST_ID,
        "game_key": "dropee_question",
        "game_name": "Dropee Question of the Day",
    },
    {
        "enabled": False,
        "post_id": WOTD_POST_ID,
        "game_key": "binance_wotd",
        "game_name": "Binance Word of the Day (WOTD)",
    },
    {
        "enabled": False,
        "post_id": RED_PACKET_POST_ID,
        "game_key": "binance_red_packet",
        "game_name": "Binance Red Packet",
    },
    {
        "enabled": True,
        "post_id": TOWER_POST_ID,
        "game_key": "tower_ton",
        "game_name": "Tower TON Telegram game",
    },
    {
        "enabled": True,
        "post_id": GARDEN_GUARD_POST_ID,
        "game_key": "garden_guard",
        "game_name": "Garden Guard Telegram game",
        "date_element_id": "garden-guard-news-date",
    },
    {
        "enabled": True,
        "post_id": PANDAFIT_POST_ID,
        "game_key": "pandafit",
        "game_name": "PandaFiT Telegram game",
        "date_element_id": "pandafit-news-date",
        "date_prefix": ": ",
    },
    {
        "enabled": True,
        "post_id": PIXEL_WARS_POST_ID,
        "game_key": "pixel_wars",
        "game_name": "Pixel Wars Telegram game",
        "date_element_id": "pixel-wars-news-date",
        "date_prefix": ": ",
    },
    {
        "enabled": True,
        "post_id": GIFT_KOMBAT_POST_ID,
        "game_key": "gift_kombat",
        "game_name": "Gift Kombat Telegram game",
        "date_element_id": "gift-kombat-news-date",
        "date_prefix": ": ",
    },
    {
        "enabled": True,
        "post_id": BULLISH_FARM_POST_ID,
        "game_key": "bullish_farm",
        "game_name": "Bullish Farm Telegram game",
        "date_element_id": "bullish-farm-news-date",
        "date_prefix": " — ",
    },
]

def load_latest_news_helpers():
    module_path = Path(__file__).resolve().with_name(
        "img-quiz.py"
    )
    spec = importlib.util.spec_from_file_location(
        "feature_latest_news_helpers",
        module_path,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load img-quiz.py helpers.")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def update_latest_news_posts():
    run_date = today().isoformat()
    helpers = None

    for settings in LATEST_NEWS_POSTS:
        if not settings.get("enabled", False):
            continue

        game_key = settings["game_key"]
        post_id = settings["post_id"]

        try:
            post = get_wp_post(post_id)
            content = post.get("content", {}).get("raw", "")

            if not content:
                raise RuntimeError("Post content is empty.")

            soup = BeautifulSoup(content, "html.parser")
            targets = soup.find_all(
                "div",
                id="latest-news-area",
            )

            if len(targets) != 1:
                raise RuntimeError(
                    "Expected exactly one "
                    "#latest-news-area in the post."
                )

            target = targets[0]

            # Đã lưu news hôm nay thì không gọi GPT nữa.
            if target.get("data-updated-date") == run_date:
                print(
                    f"Latest news {game_key}: "
                    f"already updated for {run_date}."
                )
                continue

            if helpers is None:
                helpers = load_latest_news_helpers()

            news_html = helpers.generate_latest_news(
                cfg={"timezone": str(TZ)},
                defaults={},
                game_cfg={
                    "game_key": game_key,
                    "game_name": settings["game_name"],
                    "latest_news_model": settings.get(
                        "latest_news_model",
                        "gpt-6-luna",
                    ),
                },
            )

            if not news_html.strip():
                raise RuntimeError("Generated news is empty.")

            # Đọc lại bài sau khi GPT chạy để giữ các
            # thay đổi nội dung vừa được lưu trong thời gian đó.
            post = get_wp_post(post_id)
            content = post.get("content", {}).get("raw", "")

            if not content:
                raise RuntimeError("Post content is empty.")

            soup = BeautifulSoup(content, "html.parser")
            targets = soup.find_all(
                "div",
                id="latest-news-area",
            )

            if len(targets) != 1:
                raise RuntimeError(
                    "Expected exactly one "
                    "#latest-news-area in the post."
                )

            target = targets[0]

            # Một lượt chạy khác có thể vừa cập nhật xong.
            if target.get("data-updated-date") == run_date:
                print(
                    f"Latest news {game_key}: "
                    "already saved by another run."
                )
                continue

            fragment = BeautifulSoup(
                news_html,
                "html.parser",
            )

            target.clear()
            for node in list(fragment.contents):
                target.append(node)

            target["data-updated-date"] = run_date

            date_id = settings.get("date_element_id")
            if date_id:
                date_nodes = soup.find_all(id=date_id)
                if len(date_nodes) != 1:
                    raise RuntimeError(f"Expected exactly one #{date_id}.")

                date_text = readable_date(
                    datetime.fromisoformat(run_date).date()
                )
                date_nodes[0].string = settings.get("date_prefix", "") + date_text
                # date_nodes[0].string = readable_date(
                #     datetime.fromisoformat(run_date).date()
                # )

            update_wp_post(post_id, str(soup))

            print(
                f"Latest news {game_key}: "
                f"updated for {run_date}."
            )

        except Exception as exc:
            # Một bài lỗi không làm dừng các bài khác.
            print(f"ERROR latest news {game_key}: {exc}")


# =========================================================
# COMMON
# =========================================================

def auth():
    return (
        os.environ["WP_USERNAME"],
        os.environ["WP_APP_PASSWORD"],
    )


def today():
    return datetime.now(TZ).date()


def readable_date(d):
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def fetch_json(url):
    r = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


def source_modified_date(source):
    value = source.get("modified_gmt")

    if value:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo("UTC"))

        return dt.astimezone(TZ).date()

    value = source.get("modified") or source.get("date")

    if not value:
        return None

    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)

    return dt.astimezone(TZ).date()


def get_wp_post(post_id):
    r = requests.get(
        f"{SITE_URL}/wp-json/wp/v2/posts/{post_id}?context=edit",
        auth=auth(),
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


def update_wp_post(post_id, content):
    r = requests.post(
        f"{SITE_URL}/wp-json/wp/v2/posts/{post_id}",
        auth=auth(),
        json={"content": content},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()


def replace_area(soup, area_id, new_html):
    target = soup.find("div", id=area_id)

    if not target:
        raise RuntimeError(f"#{area_id} not found.")

    fragment = BeautifulSoup(new_html, "html.parser")

    old_text = clean(target.get_text(" ", strip=True))
    new_text = clean(fragment.get_text(" ", strip=True))

    if old_text == new_text:
        return False

    target.clear()

    for node in list(fragment.contents):
        target.append(node)

    return True


def translation_post_ids(post):
    """Return linked Polylang translations as (language, post_id)."""
    translations = post.get("translations", {}) or {}
    source_id = int(post.get("id") or 0)
    result = []

    if not isinstance(translations, dict):
        print(
            "Translations: unexpected WordPress translations format; "
            "expected a language-to-post-ID mapping."
        )
        return result

    for language, post_id in translations.items():
        try:
            post_id = int(post_id)
        except (TypeError, ValueError):
            continue

        if not post_id or post_id == source_id:
            continue

        result.append((str(language), post_id))

    return result


def copy_inner_html(target, source):
    """Copy a source element's inner HTML verbatim into a target element."""
    source_html = source.decode_contents()

    if target.decode_contents() == source_html:
        return False

    target.clear()
    fragment = BeautifulSoup(source_html, "html.parser")

    for node in list(fragment.contents):
        target.append(node)

    return True


def sync_linked_translations(original_post, source_soup, sync_content, label):
    """Retry-safe synchronization for all translations linked by Polylang."""
    translations = translation_post_ids(original_post)

    if not translations:
        print(f"{label} translations: no linked translation posts found.")
        return

    updated = 0
    unchanged = 0
    failed = 0

    for language, post_id in translations:
        try:
            translated_post = get_wp_post(post_id)
            translated_content = translated_post.get(
                "content",
                {},
            ).get("raw", "")

            if not translated_content:
                raise RuntimeError("translated post content is empty")

            translated_soup = BeautifulSoup(
                translated_content,
                "html.parser",
            )

            if translated_post.get('status') == 'trash':
                print(f'{label} {language}: trashed post {post_id}; skip.')
                continue

            language = normalize_language(translated_post.get('lang') or language)
            allowed = TRANSLATION_LANGUAGES.get(sync_content.__name__, set())
            if allowed != "*" and (language not in LOCALIZED or language not in allowed):
                print(f'{label} {language}: unsupported locale; left untouched.')
                continue

            if not sync_content(source_soup, translated_soup, language):
                unchanged += 1
                print(
                    f"{label} translation {language} "
                    f"(post {post_id}): already up to date."
                )
                continue

            update_wp_post(post_id, str(translated_soup))
            updated += 1
            print(
                f"{label} translation {language} "
                f"(post {post_id}): synchronized."
            )

        except Exception as e:
            failed += 1
            print(
                f"ERROR {label} translation {language} "
                f"(post {post_id}): {e}"
            )

    print(
        f"{label} translations complete: "
        f"{updated} updated, {unchanged} unchanged, {failed} failed."
    )


# =========================================================
# BINANCE SQUARE RED PACKET
# =========================================================

# =========================================================
# BINANCE RED PACKET QUIZ
# =========================================================
#
# Source: the "Today's Red Packet Quizzes" iframe on
#   https://miningcombo.com/red-packet-quiz/
# which is served by https://redpacketcode.com/redpacket-quiz.
# The iframe shows 15 quizzes; its "SEE MORE" button calls
#   load_quizzes.php?offset=<n>&limit=15
# We page through it the same way.
#
# Every source quiz has a unique numeric id (#14552). Each table row stores
# that id plus its data in data-* attributes, so on every run we can tell:
#   * added   - ids not yet in the post (shown with a NEW badge)
#   * changed - same id, different answer/token/link/expiry
#   * removed - gone from the source (fully claimed / expired) or expired
# The post is only written when something visible changed.
#
# Translations: every post linked to the EN post (Polylang) is synchronized
# from the EN table after each run, whatever its language. The quiz data
# (token, answer, link, expiry) is always copied from EN, never translated.
# Labels come from RED_PACKET_QUIZ_LABELS; for a language not listed there,
# the labels the auto-translator wrote into the table are kept.

RED_PACKET_QUIZ_AREA_ID = "red-packet-quiz-answer-area"
RED_PACKET_QUIZ_PAGE_SIZE = 15   # load_quizzes.php returns nothing for other sizes
RED_PACKET_QUIZ_MAX_PAGES = 40   # hard stop: 600 quizzes
RED_PACKET_QUIZ_NEW_HOURS = 3    # how long the NEW badge stays on a quiz
RED_PACKET_QUIZ_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

RED_PACKET_QUIZ_AGE_UNITS = {
    "second": 1,
    "minute": 60,
    "hour": 3600,
    "day": 86400,
    "week": 604800,
    "month": 2592000,
    "year": 31536000,
}

# Blue theme, inline so it survives the WordPress theme and editor.
RED_PACKET_QUIZ_STYLE = {
    "summary": (
        "background:#EFF6FF;border:1px solid #BFDBFE;"
        "border-left:5px solid #2563EB;border-radius:10px;"
        "padding:14px 18px;margin:0 0 16px;color:#1E3A8A;"
    ),
    "summary_p": "margin:0 0 4px;",
    "summary_last": "margin:0;",
    "figure": "margin:0 0 8px;overflow-x:auto;",
    "table": (
        "width:100%;border-collapse:separate;border-spacing:0;"
        "border:1px solid #BFDBFE;border-radius:10px;overflow:hidden;"
        "font-size:15px;"
    ),
    "th": (
        "background:#1D4ED8;color:#FFFFFF;font-weight:700;text-align:left;"
        "padding:12px 14px;border:none;white-space:nowrap;"
    ),
    "td": (
        "padding:12px 14px;border:none;border-top:1px solid #DBEAFE;"
        "vertical-align:middle;color:#0F172A;"
    ),
    "row_even": "background:#FFFFFF;",
    "row_odd": "background:#F8FBFF;",
    "row_new": "background:#EFF6FF;",
    "index": "color:#64748B;font-weight:600;",
    "token": "font-weight:700;color:#1E3A8A;white-space:nowrap;",
    "answer": (
        "display:inline-block;background:#DBEAFE;color:#1E40AF;"
        "font-weight:700;font-family:Consolas,Menlo,monospace;"
        "padding:4px 10px;border-radius:6px;border:1px solid #BFDBFE;"
        "word-break:break-word;"
    ),
    "badge": (
        "display:inline-block;margin-left:8px;background:#2563EB;"
        "color:#FFFFFF;font-size:11px;font-weight:700;letter-spacing:0.5px;"
        "padding:2px 8px;border-radius:999px;vertical-align:middle;"
    ),
    "expire": "white-space:nowrap;",
    "expire_today": "white-space:nowrap;color:#1D4ED8;font-weight:700;",
    "button": (
        "display:inline-block;background:#2563EB;color:#FFFFFF;"
        "font-weight:600;padding:7px 14px;border-radius:8px;"
        "text-decoration:none;white-space:nowrap;"
    ),
    "empty": "padding:16px;text-align:center;color:#1E3A8A;background:#F8FBFF;",
}

# Table labels per language. Add a language here to control its wording;
# any other language reuses the labels already in its translated table.
# short: date format in the Expires column; months/long: "Last updated" date
# (without months, local_date() from the WOTD section is used when it knows
# the language, else DD/MM/YYYY).
RED_PACKET_QUIZ_LABELS = {
    "en": {
        "updated": "Last updated", "total": "Total active quizzes",
        "new_recent": "New in the last {hours} hours",
        "index": "#", "token": "Token", "answer": "Answer",
        "expires": "Expires", "link": "Quiz Link", "open": "Open Quiz",
        "today": "Today", "badge": "NEW",
        "empty": (
            "No active quizzes right now. New answers are added as soon as "
            "creators publish them, so please check back shortly."
        ),
    },
    "es": {
        "updated": "Última actualización", "total": "Total de quizzes activos",
        "new_recent": "Nuevos en las últimas {hours} horas",
        "index": "#", "token": "Token", "answer": "Respuesta",
        "expires": "Vence", "link": "Enlace del quiz", "open": "Abrir quiz",
        "today": "Hoy", "badge": "NUEVO",
        "empty": (
            "No hay quizzes activos en este momento. Añadimos nuevas respuestas "
            "en cuanto los creadores las publican; vuelve a consultar pronto."
        ),
    },
    "pt": {
        "updated": "Última atualização", "total": "Total de quizzes ativos",
        "new_recent": "Novos nas últimas {hours} horas",
        "index": "#", "token": "Token", "answer": "Resposta",
        "expires": "Expira em", "link": "Link do quiz", "open": "Abrir quiz",
        "today": "Hoje", "badge": "NOVO",
        "empty": (
            "Nenhum quiz ativo no momento. Adicionamos novas respostas assim "
            "que os criadores as publicam; volte em breve."
        ),
    },
    "ru": {
        "updated": "Последнее обновление", "total": "Всего активных викторин",
        "new_recent": "Новых за последние {hours} ч",
        "index": "#", "token": "Токен", "answer": "Ответ",
        "expires": "Действует до", "link": "Ссылка на викторину",
        "open": "Открыть викторину", "today": "Сегодня", "badge": "НОВОЕ",
        "short": "{d:02d}.{m:02d}.{y}",
        "empty": (
            "Сейчас нет активных викторин. Новые ответы добавляются сразу "
            "после публикации, загляните чуть позже."
        ),
    },
    "ar": {
        "updated": "آخر تحديث", "total": "إجمالي الاختبارات النشطة",
        "new_recent": "الجديدة خلال آخر {hours} ساعات",
        "index": "#", "token": "العملة", "answer": "الإجابة",
        "expires": "تاريخ الانتهاء", "link": "رابط الاختبار",
        "open": "فتح الاختبار", "today": "اليوم", "badge": "جديد",
        "empty": (
            "لا توجد اختبارات نشطة حاليًا. نضيف الإجابات الجديدة فور نشرها، "
            "لذا تحقق مرة أخرى قريبًا."
        ),
    },
    "vi": {
        "updated": "Cập nhật lần cuối", "total": "Tổng số quiz đang hoạt động",
        "new_recent": "Mới trong {hours} giờ qua",
        "index": "#", "token": "Token", "answer": "Đáp án",
        "expires": "Hết hạn", "link": "Link quiz", "open": "Mở quiz",
        "today": "Hôm nay", "badge": "MỚI",
        "empty": (
            "Hiện chưa có quiz nào đang hoạt động. Đáp án mới sẽ được thêm "
            "ngay khi có, vui lòng quay lại sau."
        ),
    },
    "id": {
        "updated": "Terakhir diperbarui", "total": "Total kuis aktif",
        "new_recent": "Baru dalam {hours} jam terakhir",
        "index": "#", "token": "Token", "answer": "Jawaban",
        "expires": "Berakhir", "link": "Tautan kuis", "open": "Buka kuis",
        "today": "Hari ini", "badge": "BARU",
        "empty": (
            "Belum ada kuis aktif saat ini. Jawaban baru ditambahkan segera "
            "setelah dipublikasikan, silakan cek kembali nanti."
        ),
    },
    "tr": {
        "updated": "Son güncelleme", "total": "Toplam aktif quiz",
        "new_recent": "Son {hours} saatte yeni",
        "index": "#", "token": "Token", "answer": "Cevap",
        "expires": "Bitiş", "link": "Quiz bağlantısı", "open": "Quizi aç",
        "today": "Bugün", "badge": "YENİ",
        "short": "{d:02d}.{m:02d}.{y}",
        "months": "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split(),
        "empty": (
            "Şu anda aktif quiz yok. Yeni cevaplar yayımlanır yayımlanmaz "
            "eklenir, lütfen kısa süre sonra tekrar kontrol edin."
        ),
    },
    "fr": {
        "updated": "Dernière mise à jour", "total": "Total des quiz actifs",
        "new_recent": "Nouveaux ces {hours} dernières heures",
        "index": "#", "token": "Jeton", "answer": "Réponse",
        "expires": "Expire le", "link": "Lien du quiz", "open": "Ouvrir le quiz",
        "today": "Aujourd’hui", "badge": "NOUVEAU",
        "months": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
        "empty": (
            "Aucun quiz actif pour le moment. Les nouvelles réponses sont "
            "ajoutées dès leur publication, revenez bientôt."
        ),
    },
    "de": {
        "updated": "Zuletzt aktualisiert", "total": "Aktive Quizze insgesamt",
        "new_recent": "Neu in den letzten {hours} Stunden",
        "index": "#", "token": "Token", "answer": "Antwort",
        "expires": "Läuft ab", "link": "Quiz-Link", "open": "Quiz öffnen",
        "today": "Heute", "badge": "NEU",
        "short": "{d:02d}.{m:02d}.{y}", "long": "{d}. {month} {y}",
        "months": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
        "empty": (
            "Derzeit gibt es keine aktiven Quizze. Neue Antworten werden "
            "sofort nach Veröffentlichung hinzugefügt, schau bald wieder vorbei."
        ),
    },
    "zh-hant": {
        "updated": "最後更新", "total": "進行中的測驗總數",
        "new_recent": "最近 {hours} 小時新增",
        "index": "#", "token": "代幣", "answer": "答案",
        "expires": "到期日", "link": "測驗連結", "open": "開啟測驗",
        "today": "今天", "badge": "新",
        "short": "{y}/{m:02d}/{d:02d}",
        "empty": "目前沒有進行中的測驗。新答案發布後會立即加入，請稍後再來查看。",
    },
}

RED_PACKET_QUIZ_RTL = {"ar", "fa", "he", "ur"}


def red_packet_quiz_language_labels(language):
    """Built-in labels for a language, or None when it is not listed."""
    language = str(language or "en").lower()
    return (
        RED_PACKET_QUIZ_LABELS.get(language)
        or RED_PACKET_QUIZ_LABELS.get(language.split("-")[0])
    )


def harvest_red_packet_quiz_labels(area):
    """Read the labels an auto-translator wrote into a translated table."""
    found = {}
    if area is None:
        return found

    def label(node):
        text = clean(node.get_text(" ", strip=True)) if node else ""
        text = text.rstrip(":：").replace("↗", "").strip()
        return text if 0 < len(text) <= 60 else None

    summary = area.find(attrs={"data-updated": True}) or area
    paragraphs = summary.find_all("p")
    if len(paragraphs) >= 2:
        for key, p in (("updated", paragraphs[0]), ("total", paragraphs[1])):
            value = label(p.find("strong"))
            if value:
                found[key] = value

    headers = area.find_all("th")
    if len(headers) == 5:
        for key, th in zip(("index", "token", "answer", "expires", "link"), headers):
            value = label(th)
            if value:
                found[key] = value

    button = area.select_one("tbody a[href]")
    value = label(button)
    if value:
        found["open"] = value

    return found


def red_packet_quiz_labels(language, translated_area=None):
    labels = dict(RED_PACKET_QUIZ_LABELS["en"])
    if language == "en":
        return labels
    builtin = red_packet_quiz_language_labels(language)
    if builtin:
        labels.update(builtin)
        return labels
    # Unknown language: keep the auto-translated labels; parts we cannot
    # read back are not shown in English (date instead of "Today", no
    # "new in the last N hours" line).
    labels.update(harvest_red_packet_quiz_labels(translated_area))
    labels["today"] = None
    labels["new_recent"] = None
    return labels


def red_packet_quiz_long_date(d, language, labels):
    if language == "en":
        return readable_date(d)
    if labels.get("months"):
        return labels.get("long", "{d} {month} {y}").format(
            d=d.day, month=labels["months"][d.month - 1], y=d.year,
        )
    try:
        return local_date(d, language)  # shared helper (WOTD section)
    except Exception:
        return f"{d.day:02d}/{d.month:02d}/{d.year}"


def red_packet_quiz_rtl_style(style):
    return (
        style.replace("text-align:left", "text-align:right")
        .replace("border-left:", "border-right:")
        .replace("margin-left:", "margin-right:")
    )


def red_packet_quiz_get(session, url, referer, params=None):
    r = session.get(
        url,
        params=params,
        headers={"User-Agent": RED_PACKET_QUIZ_UA, "Referer": referer},
        timeout=60,
    )
    r.raise_for_status()
    # The site redirects load_quizzes.php -> load_quizzes; follow it, but
    # never accept content that ended up on another host.
    if urlsplit(r.url).hostname != urlsplit(RED_PACKET_QUIZ_SOURCE).hostname:
        raise RuntimeError(f"{url} redirected to unexpected host: {r.url}")
    return r.text


def parse_red_packet_quiz_expire(value):
    """Source dates are DD/MM/YYYY."""
    match = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", value or "")
    if not match:
        return None
    day, month, year = (int(x) for x in match.groups())
    try:
        return datetime(year, month, day).date()
    except ValueError:
        return None


def parse_red_packet_quiz_age(text):
    """'4 hours ago' -> timedelta(hours=4); None when unknown."""
    text = clean(text).lower()
    if text == "just now":
        return timedelta(0)
    match = re.search(
        r"(\d+)\s*(second|minute|hour|day|week|month|year)s?\s+ago",
        text,
    )
    if not match:
        return None
    return timedelta(
        seconds=int(match.group(1)) * RED_PACKET_QUIZ_AGE_UNITS[match.group(2)]
    )


def parse_red_packet_quiz_iso(value, as_date=False):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if as_date:
        return parsed.date()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=TZ)
    return parsed.astimezone(TZ)


def extract_red_packet_quizzes(source_html):
    soup = BeautifulSoup(source_html, "html.parser")
    quizzes = []

    for packet in soup.select("div.packet"):
        quiz_id = None
        age = None

        for span in packet.find_all("span"):
            if "copy-code" in (span.get("class") or []):
                continue
            text = clean(span.get_text(" ", strip=True))
            id_match = re.fullmatch(r"#\s*(\d+)", text)
            if id_match and quiz_id is None:
                quiz_id = int(id_match.group(1))
            elif age is None and (text.lower().endswith(" ago") or text.lower() == "just now"):
                age = parse_red_packet_quiz_age(text)

        if quiz_id is None:
            hidden = packet.select_one('input[name="quiz_id"]')
            if hidden and str(hidden.get("value", "")).isdigit():
                quiz_id = int(hidden["value"])

        answer_el = packet.select_one("span.copy-code")
        answer = clean(answer_el.get_text(" ", strip=True)) if answer_el else ""

        if not quiz_id or not answer:
            continue

        heading = packet.find("h3")
        token = clean(heading.get_text(" ", strip=True)) if heading else ""
        token = re.sub(r"^Token\s+Name\s*:?\s*", "", token, flags=re.I)

        link_el = packet.select_one("a.quiz-link[href]")
        link = link_el["href"].strip() if link_el else ""
        if urlsplit(link).scheme != "https":
            link = ""

        expire_match = re.search(
            r"Expire\s+Date\s*:?\s*([0-9/]+)",
            packet.get_text(" ", strip=True),
            re.I,
        )

        quizzes.append({
            "id": quiz_id,
            "token": token,
            "answer": answer,
            "link": link,
            "expire": parse_red_packet_quiz_expire(expire_match.group(1)) if expire_match else None,
            "age": age,
        })

    return quizzes


def fetch_red_packet_quizzes():
    """Return (quizzes, complete). complete=False when the list may be partial."""
    with requests.Session() as session:
        first = red_packet_quiz_get(
            session,
            RED_PACKET_QUIZ_SOURCE,
            RED_PACKET_QUIZ_REFERER,
        )
        total_match = re.search(r"const\s+totalQuizzes\s*=\s*(\d+)", first)
        total = int(total_match.group(1)) if total_match else None

        quizzes = extract_red_packet_quizzes(first)
        offset = RED_PACKET_QUIZ_PAGE_SIZE

        for _ in range(RED_PACKET_QUIZ_MAX_PAGES):
            if total is not None and offset >= total:
                break
            page = red_packet_quiz_get(
                session,
                RED_PACKET_QUIZ_MORE_URL,
                RED_PACKET_QUIZ_SOURCE,
                params={"offset": offset, "limit": RED_PACKET_QUIZ_PAGE_SIZE},
            )
            batch = extract_red_packet_quizzes(page)
            if not batch:
                break
            quizzes.extend(batch)
            offset += RED_PACKET_QUIZ_PAGE_SIZE

    unique = {}
    for quiz in quizzes:
        unique.setdefault(quiz["id"], quiz)

    # A quiz removed on the source while we page makes the next page shift
    # up by one, so one quiz can be skipped. Treat such a run as partial.
    complete = total is not None and len(unique) >= total
    return list(unique.values()), complete


def extract_red_packet_quiz_rows(area):
    rows = {}
    for tr in area.select("tr[data-quiz-id]"):
        try:
            quiz_id = int(tr["data-quiz-id"])
        except (KeyError, ValueError):
            continue
        link_el = tr.select_one("a[href]")
        rows[quiz_id] = {
            "id": quiz_id,
            "token": clean(tr.get("data-token")),
            "answer": clean(tr.get("data-answer")),
            "link": link_el["href"].strip() if link_el else "",
            "expire": parse_red_packet_quiz_iso(tr.get("data-expire"), as_date=True),
            "first_seen": parse_red_packet_quiz_iso(tr.get("data-first-seen")),
            "is_new": tr.get("data-new") == "1",
        }
    return rows


def red_packet_quiz_data(rows):
    return [
        (q["id"], q["token"], q["answer"], q["link"], q["expire"])
        for q in rows
    ]


def merge_red_packet_quizzes(source, current, complete, now):
    new_window = timedelta(hours=RED_PACKET_QUIZ_NEW_HOURS)
    bootstrap = not current
    merged = {}
    added, changed = [], []

    for quiz in source:
        old = current.get(quiz["id"])
        if old:
            first_seen = old["first_seen"] or now
            if red_packet_quiz_data([old]) != red_packet_quiz_data([quiz]):
                changed.append(quiz["id"])
        else:
            if quiz["age"] is not None:
                # Use the source's "x hours ago" so an old quiz that shows up
                # late (or on the first run) is not flagged NEW.
                first_seen = now - quiz["age"]
            elif bootstrap:
                first_seen = now - new_window
            else:
                first_seen = now
            added.append(quiz["id"])
        merged[quiz["id"]] = {**quiz, "first_seen": first_seen}

    if not complete:
        # Partial source list: keep what we already show instead of dropping it.
        for quiz_id, old in current.items():
            merged.setdefault(quiz_id, old)

    today_local = now.date()
    rows = [
        q for q in merged.values()
        if q["expire"] is None or q["expire"] >= today_local
    ]
    rows.sort(key=lambda q: q["id"], reverse=True)

    for q in rows:
        q["is_new"] = now - q["first_seen"] < new_window

    kept_ids = {q["id"] for q in rows}
    removed = [quiz_id for quiz_id in current if quiz_id not in kept_ids]
    added = [quiz_id for quiz_id in added if quiz_id in kept_ids]
    return rows, added, changed, removed


def red_packet_quiz_short_date(d):
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def build_red_packet_quiz_area(rows, updated_at, language="en", labels=None):
    rtl = language.split("-")[0] in RED_PACKET_QUIZ_RTL
    s = {
        key: red_packet_quiz_rtl_style(value) if rtl else value
        for key, value in RED_PACKET_QUIZ_STYLE.items()
    }
    L = labels or red_packet_quiz_labels(language)
    esc = html.escape
    today_local = updated_at.date()
    new_count = sum(1 for q in rows if q["is_new"])

    updated_text = (
        f"{red_packet_quiz_long_date(updated_at.date(), language, L)}, "
        f"{updated_at.strftime('%H:%M')} (UTC+7)"
    )
    total_text = f"{len(rows)}"
    if new_count and L.get("new_recent"):
        recent = L["new_recent"].format(hours=RED_PACKET_QUIZ_NEW_HOURS)
        total_text += (
            f" &nbsp;·&nbsp; <strong>{esc(recent)}:</strong> {new_count}"
        )

    lang_attr = "" if language == "en" else f'data-lang="{esc(language, quote=True)}" '
    parts = [
        f'<div class="red-packet-quiz-summary" '
        f'data-updated="{esc(updated_at.isoformat(timespec="minutes"), quote=True)}" '
        f'{lang_attr}style="{s["summary"]}">',
        f'<p style="{s["summary_p"]}"><strong>{esc(L["updated"])}:</strong> {esc(updated_text)}</p>',
        f'<p style="{s["summary_last"]}"><strong>{esc(L["total"])}:</strong> {total_text}</p>',
        "</div>",
        f'<figure class="wp-block-table" style="{s["figure"]}">',
        f'<table class="red-packet-quiz-table" style="{s["table"]}">',
        "<thead><tr>",
    ]

    for key in ("index", "token", "answer", "expires", "link"):
        parts.append(f'<th scope="col" style="{s["th"]}">{esc(L[key])}</th>')
    parts.append("</tr></thead>")
    parts.append("<tbody>")

    if not rows:
        parts.append(
            f'<tr><td colspan="5" style="{s["empty"]}">'
            f'{esc(L["empty"])}'
            "</td></tr>"
        )

    answer_dir = ' dir="auto"' if rtl else ""

    for index, q in enumerate(rows, start=1):
        if q["is_new"]:
            row_style = s["row_new"]
        else:
            row_style = s["row_odd"] if index % 2 else s["row_even"]

        attrs = {
            "data-quiz-id": str(q["id"]),
            "data-token": q["token"],
            "data-answer": q["answer"],
            "data-expire": q["expire"].isoformat() if q["expire"] else "",
            "data-first-seen": (q["first_seen"] or updated_at).isoformat(timespec="minutes"),
            "data-new": "1" if q["is_new"] else "0",
            "style": row_style,
        }
        attr_html = " ".join(
            f'{name}="{esc(value, quote=True)}"' for name, value in attrs.items()
        )

        badge = f'<span style="{s["badge"]}">{esc(L["badge"])}</span>' if q["is_new"] else ""

        if q["expire"] is None:
            expire_html = f'<span style="{s["expire"]}">—</span>'
        elif q["expire"] == today_local and L.get("today"):
            expire_html = f'<span style="{s["expire_today"]}">{esc(L["today"])}</span>'
        else:
            d = q["expire"]
            if language == "en":
                expire_text = red_packet_quiz_short_date(d)
            else:
                expire_text = L.get("short", "{d:02d}/{m:02d}/{y}").format(
                    d=d.day, m=d.month, y=d.year,
                )
            expire_style = s["expire_today"] if d == today_local else s["expire"]
            expire_html = f'<span style="{expire_style}">{esc(expire_text)}</span>'

        if q["link"]:
            link_html = (
                f'<a href="{esc(q["link"], quote=True)}" target="_blank" '
                f'rel="nofollow noopener" style="{s["button"]}">{esc(L["open"])} ↗</a>'
            )
        else:
            link_html = "—"

        parts.append(
            f"<tr {attr_html}>"
            f'<td style="{s["td"]}"><span style="{s["index"]}">{index}</span></td>'
            f'<td style="{s["td"]}"><span style="{s["token"]}">{esc(q["token"] or "—")}</span></td>'
            f'<td style="{s["td"]}"><span{answer_dir} style="{s["answer"]}">{esc(q["answer"])}</span>{badge}</td>'
            f'<td style="{s["td"]}">{expire_html}</td>'
            f'<td style="{s["td"]}">{link_html}</td>'
            "</tr>"
        )

    parts.append("</tbody></table></figure>")
    return "\n".join(parts)


def update_red_packet_quiz(dry_run=False):
    now = datetime.now(TZ).replace(second=0, microsecond=0)

    # 1. Source quizzes (all pages, like clicking SEE MORE until the end)
    source, complete = fetch_red_packet_quizzes()
    if not source:
        print("Red Packet Quiz: no source quizzes found. Skip.")
        return
    if not complete:
        print(
            f"Red Packet Quiz: source list looks partial ({len(source)} read); "
            "keeping rows that were not seen this run."
        )

    # 2. Current MEXC post
    post = get_wp_post(RED_PACKET_QUIZ_POST_ID)
    content = (post.get("content") or {}).get("raw") or ""
    if not content:
        raise RuntimeError("Red Packet Quiz post content is empty.")

    soup = BeautifulSoup(content, "html.parser")
    areas = soup.find_all("div", id=RED_PACKET_QUIZ_AREA_ID)
    if len(areas) != 1:
        raise RuntimeError(f"Expected exactly one #{RED_PACKET_QUIZ_AREA_ID}.")
    target = areas[0]

    current = extract_red_packet_quiz_rows(target)
    current_rows = sorted(current.values(), key=lambda q: q["id"], reverse=True)

    summary = target.find(attrs={"data-updated": True})
    previous_updated = parse_red_packet_quiz_iso(summary["data-updated"]) if summary else None

    # 3. Merge: detect added / changed / removed quizzes
    rows, added, changed, removed = merge_red_packet_quizzes(
        source, current, complete, now,
    )

    data_changed = red_packet_quiz_data(rows) != red_packet_quiz_data(current_rows)

    # "Last updated" moves when the list changes, and at least once per day.
    if data_changed or previous_updated is None or previous_updated.date() != now.date():
        updated_at = now
    else:
        updated_at = previous_updated

    badges_changed = (
        [q["is_new"] for q in rows] != [q["is_new"] for q in current_rows]
    )

    if not data_changed and not badges_changed and updated_at == previous_updated:
        print(f"Red Packet Quiz: already up to date ({len(rows)} quizzes).")
    else:
        markup = build_red_packet_quiz_area(rows, updated_at)

        summary_line = (
            f"{len(current)} → {len(rows)} quizzes | "
            f"+{len(added)} new, {len(changed)} changed, -{len(removed)} removed"
        )

        if dry_run:
            print(f"Red Packet Quiz dry run: post_id={RED_PACKET_QUIZ_POST_ID} | {summary_line}")
            if added:
                print(f"  New quiz ids: {added}")
            print(markup)
            return

        put_html(target, markup)
        update_wp_post(RED_PACKET_QUIZ_POST_ID, str(soup))
        print(f"Red Packet Quiz updated: {summary_line}")
        if added:
            print(f"  New quiz ids: {added}")

    if dry_run:
        return

    # Run even when EN is unchanged, so a translation that failed or was
    # just created is filled on the next run.
    sync_linked_translations(
        post,
        soup,
        sync_red_packet_quiz_translation_content,
        "Red Packet Quiz",
    )


def red_packet_quiz_area_state(area):
    """What a reader sees, ignoring how WordPress re-serializes styles."""
    rows = sorted(
        extract_red_packet_quiz_rows(area).values(),
        key=lambda q: q["id"],
        reverse=True,
    )
    summary = area.find(attrs={"data-updated": True})
    return (
        summary.get("data-updated") if summary else None,
        [
            (*row, q["is_new"], q["first_seen"])
            for row, q in zip(red_packet_quiz_data(rows), rows)
        ],
        clean(area.get_text(" ", strip=True)),
    )


def sync_red_packet_quiz_translation_content(source_soup, translated_soup, language):
    """Copy the EN quiz table into a translated post, in that language."""
    source_area = source_soup.find("div", id=RED_PACKET_QUIZ_AREA_ID)
    if not source_area:
        raise RuntimeError(f"EN post is missing #{RED_PACKET_QUIZ_AREA_ID}")

    areas = translated_soup.find_all("div", id=RED_PACKET_QUIZ_AREA_ID)
    if len(areas) != 1:
        raise RuntimeError(
            f"Expected exactly one #{RED_PACKET_QUIZ_AREA_ID} in the "
            f"translation, found {len(areas)}; restore the marker div."
        )
    area = areas[0]

    summary = source_area.find(attrs={"data-updated": True})
    updated_at = parse_red_packet_quiz_iso(summary.get("data-updated")) if summary else None
    if updated_at is None:
        raise RuntimeError("EN table has not been generated yet; translation left intact")

    rows = sorted(
        extract_red_packet_quiz_rows(source_area).values(),
        key=lambda q: q["id"],
        reverse=True,
    )

    labels = red_packet_quiz_labels(language, area)
    markup = build_red_packet_quiz_area(rows, updated_at, language, labels)
    planned = BeautifulSoup(f"<div>{markup}</div>", "html.parser").div

    if red_packet_quiz_area_state(area) == red_packet_quiz_area_state(planned):
        return False

    put_html(area, markup)
    return True

# =========================================================
# BULLISH FARM
# =========================================================

def extract_bullish_farm_codes(source_html):
    soup = BeautifulSoup(source_html, "html.parser")
    heading = next(
        (
            tag for tag in soup.find_all(["h1", "h2"])
            if re.fullmatch(
                r"bullish farm(?: game)? daily codes?",
                clean(tag.get_text(" ", strip=True)),
                re.I,
            )
        ),
        None,
    )
    if heading is None:
        return None, {}

    code_date = None
    codes = {}
    required = {"limited", "general"}
    label_pattern = re.compile(
        r"\b(limited|general)\s+code"
        r"(?:\s+for\s+[\d,.]+\s*k?\s+coins?)?"
        r"(?:\s+is)?\s*:\s*(CODE_SLOT_[0-9]+)\b",
        re.I,
    )

    for p in heading.find_all_next(["h1", "h2", "h3", "p"]):
        if p.name != "p":
            break

        text = clean(p.get_text(" ", strip=True))
        date_match = re.fullmatch(r"Date:\s*(.+)", text, re.I)

        if date_match:
            try:
                code_date = datetime.strptime(
                    date_match.group(1), "%B %d, %Y"
                ).date()
            except ValueError:
                return None, {}
        else:
            # Dùng marker tạm để ghép mỗi nhãn với đúng span chứa mã.
            slots = {}
            for i, span in enumerate(p.select("span.copy-text")):
                slot = f"CODE_SLOT_{i}"
                value = clean(span.get("data-original-text"))
                if not re.fullmatch(r"[0-9]{4}", value):
                    value = clean(span.get_text(" ", strip=True))
                if re.fullmatch(r"[0-9]{4}", value):
                    slots[slot] = value
                span.replace_with(f" {slot} ")

            if slots:
                text = clean(p.get_text(" ", strip=True))
                for kind, slot in label_pattern.findall(text):
                    if slot in slots:
                        codes[kind.lower()] = slots[slot]

        if code_date is not None and required <= codes.keys():
            break

    return code_date, codes


def update_bullish_farm(dry_run=False):
    source = fetch_json(BULLISH_FARM_SOURCE)
    source_html = (source.get("content") or {}).get("rendered") or ""
    code_date, codes = extract_bullish_farm_codes(source_html)

    run_date = today()
    if code_date != run_date:
        print(f"Bullish Farm: source date {code_date} != {run_date} (VN). Skip.")
        return

    limited = codes.get("limited")
    general = codes.get("general")
    if not limited or not general:
        print("Bullish Farm: both four-digit codes are required. Skip.")
        return

    date_text = html.escape(readable_date(code_date))
    area = f"""
<h2>Today’s Bullish Farm Codes ({date_text})</h2>
<figure class="wp-block-table">
  <table>
    <thead>
      <tr><th scope="col">Code type</th><th scope="col">Code</th><th scope="col">Typical reward</th></tr>
    </thead>
    <tbody>
      <tr><th scope="row">Limited</th><td><code>{limited}</code></td><td>200,000 coins</td></tr>
      <tr><th scope="row">General</th><td><code>{general}</code></td><td>100,000 coins</td></tr>
    </tbody>
  </table>
</figure>
""".strip()

    if dry_run:
        print(
            f"Bullish Farm dry run: post_id={BULLISH_FARM_POST_ID}, "
            f"date={code_date}, limited={limited}, general={general}"
        )
        print(area)
        return

    post = get_wp_post(BULLISH_FARM_POST_ID)
    content = (post.get("content") or {}).get("raw") or ""
    soup = BeautifulSoup(content, "html.parser")
    if len(soup.find_all("div", id="bullish-farm-answer-area")) != 1:
        raise RuntimeError("Expected exactly one #bullish-farm-answer-area.")

    if replace_area(soup, "bullish-farm-answer-area", area):
        update_wp_post(BULLISH_FARM_POST_ID, str(soup))
        print(f"Bullish Farm: updated post {BULLISH_FARM_POST_ID} for {code_date}.")
    else:
        print("Bullish Farm: codes already up to date.")

# =========================================================
# GIFT KOMBAT
# =========================================================

def extract_gift_kombat_code(source_html):
    soup = BeautifulSoup(source_html, "html.parser")
    heading = next(
        (
            h2 for h2 in soup.find_all("h2")
            if clean(h2.get_text(" ", strip=True)).casefold()
            == "gift kombat daily cipher challenge combo"
        ),
        None,
    )
    if heading is None:
        return None, None

    code_date = None
    code = None

    # Chỉ đọc các đoạn bên dưới heading Gift Kombat.
    for node in heading.find_all_next(["h1", "h2", "h3", "p"]):
        if node.name != "p":
            break

        text = clean(node.get_text(" ", strip=True))
        date_match = re.fullmatch(
            r"Date:\s*(\d{1,2}/\d{1,2}/\d{4})", text, re.I
        )
        if date_match:
            try:
                code_date = datetime.strptime(
                    date_match.group(1), "%d/%m/%Y"
                ).date()
            except ValueError:
                return None, None
        elif re.match(
            r"^(?:today['’]s\s+)?cipher code(?:\s+is)?\s*:",
            text,
            re.I,
        ):
            span = node.select_one("span.copy-text")
            if span is not None:
                value = clean(span.get("data-original-text") or "")
                value = value or clean(span.get_text(" ", strip=True))
                if re.fullmatch(r"[0-9]{6}", value):
                    code = value

        if code_date is not None and code is not None:
            return code_date, code

    return code_date, code


def update_gift_kombat(dry_run=False):
    source = fetch_json(GIFT_KOMBAT_SOURCE)
    source_html = (source.get("content") or {}).get("rendered") or ""
    code_date, code = extract_gift_kombat_code(source_html)

    if code_date is None or code is None:
        print("Gift Kombat: source date or cipher code missing/invalid. Skip.")
        return

    run_date = today()
    if code_date != run_date:
        print(f"Gift Kombat: source date {code_date} != {run_date} (VN). Skip.")
        return

    date_text = html.escape(readable_date(code_date))
    area = f"""
<h2><strong>Today's Gift Kombat Daily Cipher Code ({date_text})</strong></h2>
<p><strong>Cipher code:</strong> <code>{code}</code></p>
<p><strong>Cipher date:</strong> {date_text}</p>
""".strip()

    if dry_run:
        print(
            f"Gift Kombat dry run: post_id={GIFT_KOMBAT_POST_ID}, "
            f"date={code_date}, code={code}"
        )
        print(area)
        return

    post = get_wp_post(GIFT_KOMBAT_POST_ID)
    content = (post.get("content") or {}).get("raw") or ""
    soup = BeautifulSoup(content, "html.parser")
    if len(soup.find_all("div", id="gift-kombat-answer-area")) != 1:
        raise RuntimeError("Expected exactly one #gift-kombat-answer-area.")

    if replace_area(soup, "gift-kombat-answer-area", area):
        update_wp_post(GIFT_KOMBAT_POST_ID, str(soup))
        print(f"Gift Kombat: updated post {GIFT_KOMBAT_POST_ID} | {code_date} | {code}")
    else:
        print("Gift Kombat: answer already up to date.")

# =========================================================
# PIXEL WARS
# =========================================================

def find_pixel_wars_image(source_html, combo_date):
    soup = BeautifulSoup(source_html, "html.parser")
    urls = set()

    for block in soup.select(".daily-combo-content"):
        date_node = block.select_one(".daily-combo-date")
        if date_node is None:
            continue

        label = clean(date_node.get_text(" ", strip=True))
        match = re.fullmatch(r"Date\s*:\s*(.+)", label, re.I)
        if not match:
            continue

        try:
            source_date = datetime.strptime(match[1], "%d %B %Y").date()
        except ValueError:
            continue

        if source_date != combo_date:
            continue

        for image in block.select("img.daily-combo-image"):
            for attr in ("data-lazy-src", "data-src", "src"):
                value = (image.get(attr) or "").strip()
                if not value:
                    continue

                url = urljoin(PIXEL_WARS_SOURCE, html.unescape(value))
                parts = urlsplit(url)
                if parts.scheme == "https" and parts.hostname == "miningcombo.com":
                    urls.add(url)
                    break

    if len(urls) > 1:
        raise RuntimeError("Pixel Wars: multiple candidate images for today.")

    return next(iter(urls), None)


def update_pixel_wars(dry_run=False):
    combo_date = today()
    date_iso = combo_date.isoformat()
    date_text = readable_date(combo_date)

    source = fetch_json(PIXEL_WARS_SOURCE)
    source_html = (source.get("content") or {}).get("rendered") or ""
    image_url = find_pixel_wars_image(source_html, combo_date)

    if not image_url:
        print(f"Pixel Wars: no image confirmed for {date_iso} (VN). Skip.")
        return

    helpers = load_latest_news_helpers()
    cropped = helpers.download_and_crop_image(
        image_url, helpers.DEFAULT_CROP_TOP_RATIO
    )

    if dry_run:
        preview = Path("pixel-wars-preview.png")
        preview.write_bytes(cropped["bytes"])
        print(f"Pixel Wars: {date_iso} | {image_url}")
        print(f"Crop: {cropped['crop_top_px']} px | Preview: {preview.resolve()}")
        return

    post = get_wp_post(PIXEL_WARS_POST_ID)
    content = (post.get("content") or {}).get("raw") or ""
    soup = BeautifulSoup(content, "html.parser")
    targets = soup.select("div#pixel-wars-answer-area")
    if len(targets) != 1:
        raise RuntimeError("Expected exactly one #pixel-wars-answer-area.")

    target = targets[0]
    image_hash = cropped["sha256"]
    current_img = target.find("img", src=True)
    same_image = (
        bool(current_img)
        and bool(current_img["src"])
        and target.get("data-image-sha256") == image_hash
    )

    if same_image and target.get("data-combo-date") == date_iso:
        print("Pixel Wars: answer already up to date.")
        return

    alt_text = f"Pixel Wars Daily Combo for {date_text}"
    if same_image:
        media_url = current_img["src"]
    else:
        media = helpers.upload_wp_media(
            cfg=helpers.core.load_config(),
            image_bytes=cropped["bytes"],
            filename=f"pixel-wars-daily-combo-{date_iso}.png",
            title=alt_text,
            alt_text=alt_text,
        )
        media_url = media["source_url"]

    markup = (
        "<h2>Pixel Wars Daily Combo Answer</h2>"
        f"<p><strong>Combo date:</strong> {html.escape(date_text)}</p>"
        + helpers.build_image_answer_area(
            media_url, alt_text, cropped["width"], cropped["height"]
        )
    )
    copy_inner_html(target, BeautifulSoup(markup, "html.parser"))
    target["data-image-sha256"] = image_hash
    target["data-combo-date"] = date_iso

    update_wp_post(PIXEL_WARS_POST_ID, str(soup))
    print(f"Pixel Wars: updated post {PIXEL_WARS_POST_ID} | {date_iso}")



# =========================================================
# PANDAFIT
# =========================================================

def extract_pandafit_qa(source_html):
    soup = BeautifulSoup(source_html, "html.parser")
    heading = next(
        (
            h for h in soup.find_all("h2")
            if clean(h.get_text(" ", strip=True)).casefold()
            == "pandafit daily question answer"
        ),
        None,
    )
    if heading is None:
        return None, None

    question = None
    for node in heading.find_all_next(["h1", "h2", "h3", "p"]):
        if node.name != "p":
            break

        text = clean(node.get_text(" ", strip=True))
        match = re.fullmatch(r"(Question|Answer)\s*:\s*(.+)", text, re.I)
        if not match:
            continue

        value = match[2].strip()
        if match[1].casefold() == "question":
            question = value
            continue

        if question and value.casefold().rstrip(".…") not in {
            "updating soon", "coming soon", "tbd", "n/a",
        }:
            return question, value
        break

    return None, None


def update_pandafit(dry_run=False):
    source = fetch_json(PANDAFIT_SOURCE)
    source_html = (source.get("content") or {}).get("rendered") or ""
    question, answer = extract_pandafit_qa(source_html)

    if not question or not answer:
        print("PandaFiT: question or answer missing. Skip.")
        return

    run_date = today()
    question_date = source_modified_date(source)
    if question_date != run_date:
        print(f"PandaFiT: source date {question_date} != {run_date} (VN). Skip.")
        return

    date_text = html.escape(readable_date(question_date))
    markup = f"""
<h2>PandaFiT Daily Question and Answer: {date_text}</h2>
<p><strong>Question:</strong> {html.escape(question)}</p>
<p><strong>Answer:</strong> <strong>{html.escape(answer)}</strong></p>
<p><strong>Question date:</strong> {date_text} (UTC+7)</p>
""".strip()

    if dry_run:
        print(f"PandaFiT dry run | post_id={PANDAFIT_POST_ID}")
        print(markup)
        return

    post = get_wp_post(PANDAFIT_POST_ID)
    content = (post.get("content") or {}).get("raw") or ""
    soup = BeautifulSoup(content, "html.parser")
    targets = soup.select("div#pandafit-answer-area")
    if len(targets) != 1:
        raise RuntimeError("Expected exactly one #pandafit-answer-area.")

    target = targets[0]
    previous_qa = (
        extract_prefixed(target, "Question"),
        extract_prefixed(target, "Answer"),
    )
    if previous_qa == (question, answer):
        print("PandaFiT: same question and answer; keeping the existing date.")
        return

    if replace_area(soup, "pandafit-answer-area", markup):
        update_wp_post(PANDAFIT_POST_ID, str(soup))
        print(f"PandaFiT: updated post {PANDAFIT_POST_ID} | {question_date}")

# =========================================================
# GARDEN GUARD
# =========================================================

def find_garden_guard_image(source_html, combo_date):
    soup = BeautifulSoup(source_html, "html.parser")
    urls = set()

    for block in soup.select(".daily-combo-content"):
        date_node = block.select_one(".daily-combo-date")
        if date_node is None:
            continue

        label = clean(date_node.get_text(" ", strip=True))
        match = re.fullmatch(r"Date\s*:\s*(.+)", label, re.I)
        if not match:
            continue

        try:
            source_date = datetime.strptime(match[1], "%d %B %Y").date()
        except ValueError:
            continue

        if source_date != combo_date:
            continue

        for image in block.select("img.daily-combo-image"):
            for attr in ("data-lazy-src", "data-src", "src"):
                value = (image.get(attr) or "").strip()
                if not value:
                    continue

                url = urljoin(GARDEN_GUARD_SOURCE, html.unescape(value))
                parts = urlsplit(url)
                if parts.scheme == "https" and parts.hostname == "miningcombo.com":
                    urls.add(url)
                    break

    if len(urls) > 1:
        raise RuntimeError("Garden Guard: multiple candidate images for today.")

    return next(iter(urls), None)


def update_garden_guard(dry_run=False):
    combo_date = today()
    date_iso = combo_date.isoformat()
    date_text = readable_date(combo_date)

    source = fetch_json(GARDEN_GUARD_SOURCE)
    source_html = (source.get("content") or {}).get("rendered") or ""
    image_url = find_garden_guard_image(source_html, combo_date)
    if not image_url:
        print(f"Garden Guard: no image confirmed for {date_iso} (VN). Skip.")
        return

    helpers = load_latest_news_helpers()
    cropped = helpers.download_and_crop_image(
        image_url, helpers.DEFAULT_CROP_TOP_RATIO
    )

    if dry_run:
        preview = Path("garden-guard-preview.png")
        preview.write_bytes(cropped["bytes"])
        print(f"Garden Guard: {date_iso} | {image_url}")
        print(f"Crop: {cropped['crop_top_px']} px | Preview: {preview.resolve()}")
        return

    post = get_wp_post(GARDEN_GUARD_POST_ID)
    content = (post.get("content") or {}).get("raw") or ""
    soup = BeautifulSoup(content, "html.parser")
    targets = soup.select("div#garden-guard-answer-area")
    if len(targets) != 1:
        raise RuntimeError("Expected exactly one #garden-guard-answer-area.")

    target = targets[0]
    image_hash = cropped["sha256"]
    current_img = target.find("img", src=True)
    same_image = (
        bool(current_img)
        and bool(current_img["src"])
        and target.get("data-image-sha256") == image_hash
    )

    if same_image and target.get("data-combo-date") == date_iso:
        print("Garden Guard: answer already up to date.")
        return

    alt_text = f"Garden Guard Daily Combo for {date_text}"
    if same_image:
        media_url = current_img["src"]
    else:
        media = helpers.upload_wp_media(
            cfg=helpers.core.load_config(),
            image_bytes=cropped["bytes"],
            filename=f"garden-guard-daily-combo-{date_iso}.png",
            title=alt_text,
            alt_text=alt_text,
        )
        media_url = media["source_url"]

    markup = (
        "<h2>Garden Guard Daily Combo Answer</h2>"
        f"<p><strong>Combo date:</strong> {html.escape(date_text)}</p>"
        + helpers.build_image_answer_area(
            media_url, alt_text, cropped["width"], cropped["height"]
        )
    )
    copy_inner_html(target, BeautifulSoup(markup, "html.parser"))
    target["data-image-sha256"] = image_hash
    target["data-combo-date"] = date_iso

    update_wp_post(GARDEN_GUARD_POST_ID, str(soup))
    print(f"Garden Guard: updated post {GARDEN_GUARD_POST_ID} | {date_iso}")

# =========================================================
# TOWER TON
# =========================================================

def extract_tower_code(source_html):
    soup = BeautifulSoup(source_html, "html.parser")
    heading = next(
        (
            h for h in soup.find_all("h2")
            if clean(h.get_text(" ", strip=True)).casefold()
            == "tower daily secret code"
        ),
        None,
    )
    if heading is None:
        return None, None

    code_date = None
    for node in heading.find_all_next(["h1", "h2", "h3", "p"]):
        if node.name != "p":
            break

        text = clean(node.get_text(" ", strip=True))
        date_match = re.fullmatch(r"Date\s*:\s*(.+)", text, re.I)
        if date_match:
            if code_date is not None:
                break
            try:
                code_date = datetime.strptime(
                    date_match.group(1), "%B %d, %Y"
                ).date()
            except ValueError:
                return None, None
            continue

        if code_date is None or not re.match(
            r"^(?:today['’]s\s+)?secret code(?:\s+is)?\s*:",
            text,
            re.I,
        ):
            continue

        span = node.select_one("span.copy-text")
        if span is None:
            return None, None

        code = clean(
            span.get("data-original-text") or span.get_text(strip=True)
        )
        if re.fullmatch(r"[A-Za-z0-9]+", code):
            return code_date, code
        return None, None

    return None, None


def update_tower(dry_run=False):
    source = fetch_json(TOWER_SOURCE)
    source_html = (source.get("content") or {}).get("rendered") or ""
    code_date, code = extract_tower_code(source_html)
    if code_date is None or code is None:
        print("Tower: source date or code missing/invalid. Skip.")
        return

    run_date = today()
    if code_date != run_date:
        print(f"Tower: source date {code_date} != {run_date} (VN). Skip.")
        return

    date_text = html.escape(readable_date(code_date))
    safe_code = html.escape(code)
    order = html.escape(", ".join(code))
    area = f"""
<h2><strong>Today's Tower Secret Code - {date_text}</strong></h2>
<p><strong>Secret code:</strong> <code>{safe_code}</code></p>
<p><strong>Enter in this order:</strong> {order}</p>
<p><strong>Code date:</strong> {date_text}</p>
""".strip()

    if dry_run:
        print(f"Tower dry run: post_id={TOWER_POST_ID}, date={code_date}, code={code}")
        print(area)
        return

    post = get_wp_post(TOWER_POST_ID)
    content = (post.get("content") or {}).get("raw") or ""
    if not content:
        raise RuntimeError("Tower post content is empty.")

    soup = BeautifulSoup(content, "html.parser")
    if len(soup.find_all("div", id="tower-answer-area")) != 1:
        raise RuntimeError("Expected exactly one #tower-answer-area.")

    if replace_area(soup, "tower-answer-area", area):
        update_wp_post(TOWER_POST_ID, str(soup))
        print(f"Tower: updated post {TOWER_POST_ID} | {code_date} | {code}")
    else:
        print("Tower: answer already up to date.")


# =========================================================
# DROPEE
# =========================================================

def extract_prefixed(soup, prefix):
    pattern = re.compile(
        rf"^{re.escape(prefix)}\s*:\s*(.+)$",
        re.I,
    )

    for p in soup.find_all("p"):
        match = pattern.match(
            clean(p.get_text(" ", strip=True))
        )

        if match:
            return match.group(1).strip()

    return ""


def update_dropee():
    d = today()
    date = readable_date(d)

    # Fetch source
    source = fetch_json(DROPEE_SOURCE)
    source_html = source.get("content", {}).get("rendered", "")
    source_soup = BeautifulSoup(source_html, "html.parser")

    source_question = extract_prefixed(source_soup, "Question")
    source_answer = extract_prefixed(source_soup, "Answer")

    source_ready = (
        source_modified_date(source) == d
        and bool(source_question)
        and bool(source_answer)
    )

    # Fetch current MEXC post
    post = get_wp_post(DROPEE_POST_ID)
    content = post.get("content", {}).get("raw", "")

    if not content:
        raise RuntimeError("Dropee post content is empty.")

    soup = BeautifulSoup(content, "html.parser")

    target = soup.find(
        "div",
        id="dropee-answer-area",
    )

    if not target:
        raise RuntimeError(
            "#dropee-answer-area not found."
        )

    # Keep current Q/A if MiningCombo has not updated yet
    current_question = extract_prefixed(
        target,
        "Question",
    )
    current_answer = extract_prefixed(
        target,
        "Answer",
    )

    if source_ready:
        question = source_question
        answer = source_answer
    else:
        question = current_question
        answer = current_answer

    if not question or not answer:
        print(
            "Dropee: no usable Q/A in source "
            "or current post. Skip."
        )
        return

    area = f"""
<h2 class="wp-block-heading">Dropee Question of the Day Answer Today – {html.escape(date)}</h2>
<p class="wp-block-paragraph"><strong>Question: <em>{html.escape(question)}</em></strong></p>
<p class="wp-block-paragraph"><strong>Answer: <em>{html.escape(answer)}</em></strong></p>
<p class="wp-block-paragraph"><strong>Last updated: {html.escape(date)}</strong></p>
""".strip()

    if not replace_area(
        soup,
        "dropee-answer-area",
        area,
    ):
        print("Dropee: already up to date.")
        return

    update_wp_post(
        DROPEE_POST_ID,
        str(soup),
    )

    if source_ready:
        print(
            f"Dropee updated: {date} | "
            f"new source answer: {answer}"
        )
    else:
        print(
            f"Dropee date refreshed: {date} | "
            "source has not updated yet, kept current Q/A."
        )


# =========================================================
# BINANCE WOTD
# =========================================================

def expected_wotd_campaign(d):
    days_since_sunday = (d.weekday() + 1) % 7
    sunday = d - timedelta(days=days_since_sunday)

    return (
        sunday + timedelta(days=1),
        sunday + timedelta(days=7),
    )


def extract_wotd(content):
    soup = BeautifulSoup(content, "html.parser")

    theme = ""
    reward = ""
    start = None
    end = None
    groups = {}

    # Theme + Date + Prize Pool
    for p in soup.find_all("p"):
        text = clean(p.get_text(" ", strip=True))

        if not (
            re.search(r"\bTheme\s*:", text, re.I)
            and re.search(r"\bDate\s*:", text, re.I)
        ):
            continue

        match = re.search(
            r"Theme\s*:\s*(.*?)\s+Date\s*:",
            text,
            re.I,
        )

        if match:
            theme = match.group(1).strip()

        match = re.search(
            r"\bDate\s*:\s*"
            r"(\d{4}[/-]\d{2}[/-]\d{2})"
            r"\s*(?:to|[-–—])\s*"
            r"(\d{4}[/-]\d{2}[/-]\d{2})",
            text,
            re.I,
        )
        if match:
            start = datetime.fromisoformat(
                match.group(1).replace("/", "-")
            ).date()
            end = datetime.fromisoformat(
                match.group(2).replace("/", "-")
            ).date()

        for mark in p.find_all("mark"):
            mark_text = clean(mark.get_text(" ", strip=True))

            if "to be shared" in mark_text.lower():
                reward = mark_text
                break

        if not reward:
            match = re.search(
                r"([0-9][A-Za-z0-9 .,+-]*?to be shared!?)",
                text,
                re.I,
            )

            if match:
                reward = match.group(1).strip()

        break

    # 3-8 letter answers
    for h3 in soup.find_all("h3"):
        match = re.search(
            r"Answer\s+(\d+)\s+letters",
            clean(h3.get_text(" ", strip=True)),
            re.I,
        )

        if not match:
            continue

        length = match.group(1)
        ul = h3.find_next_sibling("ul") or h3.find_next("ul")

        groups[length] = (
            [
                clean(li.get_text(" ", strip=True))
                for li in ul.find_all("li", recursive=False)
                if clean(li.get_text(" ", strip=True))
            ]
            if ul
            else []
        )

    return theme, reward, start, end, groups


def find_ul_after_heading(h3):
    for node in h3.next_siblings:
        name = getattr(node, "name", None)

        if name == "ul":
            return node

        if name in {"h2", "h3"}:
            break

    return None


def find_wotd_table(soup):
    heading = soup.find(
        "h3",
        id="binance-word-of-the-day-for-this-week",
    )

    if not heading:
        raise RuntimeError(
            "WOTD table heading not found: "
            "#binance-word-of-the-day-for-this-week"
        )

    # Find the first table after this heading,
    # stopping before the next heading.
    for node in heading.next_elements:
        name = getattr(node, "name", None)

        if node is not heading and name in {"h2", "h3"}:
            break

        if name == "table":
            return node

    raise RuntimeError("WOTD answer table not found.")


def update_wotd_table(soup, groups):
    table = find_wotd_table(soup)
    changed = False
    found_lengths = set()

    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"])

        if len(cells) < 2:
            continue

        label = clean(cells[0].get_text(" ", strip=True))

        match = re.fullmatch(
            r"([3-8])\s+letters?",
            label,
            re.I,
        )

        if not match:
            continue

        length = match.group(1)
        found_lengths.add(length)

        answers = groups.get(length, []) or [
            "Updating soon."
        ]

        new_text = ", ".join(answers)
        current_text = clean(
            cells[1].get_text(" ", strip=True)
        )

        if current_text == new_text:
            continue

        cells[1].clear()
        cells[1].string = new_text
        changed = True

    missing = {
        str(length)
        for length in range(3, 9)
    } - found_lengths

    if missing:
        raise RuntimeError(
            "WOTD table rows missing for: "
            + ", ".join(
                f"{length} letters"
                for length in sorted(missing)
            )
        )

    return changed


def extract_wotd_current_meta(area):
    theme = ""
    reward = ""

    for p in area.find_all("p"):
        text = clean(
            p.get_text(" ", strip=True)
        )

        match = re.match(
            r"^Theme\s*:\s*(.+)$",
            text,
            re.I,
        )

        if match:
            theme = match.group(1).strip()
            continue

        match = re.match(
            r"^Prize Pool\s*:\s*(.+)$",
            text,
            re.I,
        )

        if match:
            reward = match.group(1).strip()

    return theme, reward


def wotd_row_length(row):
    cells = row.find_all(["td", "th"])

    if len(cells) < 2:
        return None

    match = re.search(
        r"(?<!\d)([3-8])(?!\d)",
        normalize_digits(clean(cells[0].get_text(" ", strip=True))),
    )

    return match.group(1) if match else None


def update_wotd():
    d = today()
    date = readable_date(d)

    expected_start, expected_end = (
        expected_wotd_campaign(d)
    )

    # -----------------------------------------------------
    # 1. Fetch MiningCombo
    # -----------------------------------------------------

    source = fetch_json(WOTD_SOURCE)
    source_html = source.get(
        "content",
        {},
    ).get("rendered", "")

    theme, reward, start, end, groups = extract_wotd(
        source_html
    )

    campaign_ready = (
        start == expected_start
        and end == expected_end
    )

    answers_ready = (
        campaign_ready
        and any(groups.values())
    )

    # -----------------------------------------------------
    # 2. Fetch current MEXC post
    # -----------------------------------------------------

    post = get_wp_post(WOTD_POST_ID)
    content = post.get(
        "content",
        {},
    ).get("raw", "")

    if not content:
        raise RuntimeError(
            "WOTD post content is empty."
        )

    soup = BeautifulSoup(
        content,
        "html.parser",
    )

    current_area = soup.find(
        "div",
        id="binance-wotd-answer-area",
    )

    if not current_area:
        raise RuntimeError(
            "#binance-wotd-answer-area not found."
        )

    current_theme, current_reward = (
        extract_wotd_current_meta(
            current_area
        )
    )

    # -----------------------------------------------------
    # 3. Theme / Prize only use new source
    #    when current campaign is ready
    # -----------------------------------------------------

    if campaign_ready:
        display_theme = (
            theme
            or current_theme
            or "Updating soon."
        )

        display_reward = (
            reward
            or current_reward
            or "Updating soon."
        )

    else:
        display_theme = (
            current_theme
            or "Updating soon."
        )

        display_reward = (
            current_reward
            or "Updating soon."
        )

    # -----------------------------------------------------
    # 4. Always refresh current date + current week
    # -----------------------------------------------------

    heading_id = (
        "binance-word-of-the-day-answers-today-"
        + d.strftime("%B-%d-%Y").lower()
    )

    area = f"""
<h2 id="{heading_id}" class="wp-block-heading">Binance Word of the Day Answers Today – {html.escape(date)}</h2>
<p class="wp-block-paragraph"><strong>Theme:</strong> {html.escape(display_theme)}</p>
<p class="wp-block-paragraph"><strong>Activity Dates: </strong>{expected_start} to {expected_end}</p>
<p class="wp-block-paragraph"><strong>Last updated: </strong>{html.escape(date)}</p>
<p class="wp-block-paragraph"><strong>Prize Pool:</strong> {html.escape(display_reward)}</p>
""".strip()

    changed = replace_area(
        soup,
        "binance-wotd-answer-area",
        area,
    )

    # -----------------------------------------------------
    # 5. Always refresh Rank Math TOC date
    # -----------------------------------------------------

    toc = soup.find(
        "a",
        href="#binance-wotd-answer-area",
    )

    new_toc_text = (
        "Binance Word of the Day "
        f"Answers Today – {date}"
    )

    if (
        toc
        and clean(
            toc.get_text(
                " ",
                strip=True,
            )
        ) != new_toc_text
    ):
        toc.string = new_toc_text
        changed = True

    # -----------------------------------------------------
    # 6. Only update answers when MiningCombo
    #    is on the current campaign
    # -----------------------------------------------------

    if answers_ready:

        # Summary table
        if update_wotd_table(
            soup,
            groups,
        ):
            changed = True

        # Detailed UL answers
        for length in range(3, 9):
            h3_id = (
                "binance-word-of-the-day-"
                f"{length}-letter-answers"
            )

            h3 = soup.find(
                "h3",
                id=h3_id,
            )

            if not h3:
                raise RuntimeError(
                    "WOTD heading not found: "
                    f"#{h3_id}"
                )

            ul = find_ul_after_heading(h3)

            if not ul:
                raise RuntimeError(
                    "WOTD UL not found after "
                    f"#{h3_id}"
                )

            new_answers = groups.get(
                str(length),
                [],
            ) or ["Updating soon."]

            old_answers = [
                clean(
                    li.get_text(
                        " ",
                        strip=True,
                    )
                )
                for li in ul.find_all(
                    "li",
                    recursive=False,
                )
            ]

            if old_answers == new_answers:
                continue

            ul.clear()

            for answer in new_answers:
                li = soup.new_tag("li")
                li.string = answer
                ul.append(li)

            changed = True

    # -----------------------------------------------------
    # 7. Logging when source is still old
    # -----------------------------------------------------

    elif not campaign_ready:
        print(
            "WOTD: MiningCombo campaign not ready yet. "
            f"Expected {expected_start} to {expected_end}, "
            f"got {start} to {end}. "
            "Refreshing date only."
        )

    else:
        print(
            "WOTD: current campaign detected, "
            "but no answers yet. "
            "Refreshing date/meta only."
        )

    # -----------------------------------------------------
    # 8. Save
    # -----------------------------------------------------

    if changed:
        update_wp_post(
            WOTD_POST_ID,
            str(soup),
        )

        if answers_ready:
            print(
                f"WOTD updated: {date} | "
                f"{expected_start} to {expected_end} | "
                "answers updated."
            )
        else:
            print(
                f"WOTD refreshed: {date} | "
                f"{expected_start} to {expected_end} | "
                "waiting for new answers."
            )
    else:
        print("WOTD: original post already up to date.")

    # Run even when the original is unchanged so a translation that failed
    # during an earlier run can catch up automatically.
    sync_linked_translations(
        post,
        soup,
        sync_wotd_translation_content,
        "WOTD",
    )


# =========================================================
# BINANCE RED PACKET
# =========================================================

def extract_red_packet_codes(content):
    soup = BeautifulSoup(content, "html.parser")

    pattern = re.compile(
        r"^\s*#\s*(\d+)\s+(?:No\s+)?Code\s+Is\s*:?",
        re.I,
    )

    codes = {}

    for p in soup.find_all("p"):
        text = clean(p.get_text(" ", strip=True))
        match = pattern.search(text)

        if not match:
            continue

        number = int(match.group(1))
        code_element = p.select_one("span.copy-text")

        if code_element:
            code = (
                code_element.get("data-original-text")
                or code_element.get_text(" ", strip=True)
            )
        else:
            code = pattern.sub("", text).strip()

        code = clean(code)

        if code:
            codes[number] = code

    return [
        {
            "number": number,
            "code": codes[number],
        }
        for number in sorted(codes, reverse=True)
    ]


def build_red_packet_area(codes, date):
    parts = [
        (
            '<h2 class="wp-block-heading">'
            "Binance Red Packet Codes Today "
            f"<strong>for {html.escape(date)} "
            "(Updated Hourly)</strong>"
            "</h2>"
        ),
        (
            '<p class="wp-block-paragraph">'
            "<strong>Last updated:</strong> "
            f"{html.escape(date)}"
            "</p>"
        ),
    ]

    for item in codes:
        parts.append(
            '<p class="wp-block-paragraph">'
            f"#{item['number']:02d} Code Is:&nbsp;"
            f"{html.escape(item['code'])}"
            "</p>"
        )

    return "\n".join(parts)


def update_red_packet():
    # 1. Fetch codes from MiningCombo
    source = fetch_json(RED_PACKET_SOURCE)
    source_html = source.get("content", {}).get("rendered", "")

    source_codes = extract_red_packet_codes(source_html)

    if not source_codes:
        print("Red Packet: no source codes found. Skip.")
        return

    # 2. Current date = GMT+7
    current_date = readable_date(today())

    # 3. Fetch current MEXC post
    post = get_wp_post(RED_PACKET_POST_ID)
    content = post.get("content", {}).get("raw", "")

    if not content:
        raise RuntimeError("Red Packet post content is empty.")

    soup = BeautifulSoup(content, "html.parser")

    target = soup.find(
        "div",
        id="red-packet-answer-area",
    )

    if not target:
        raise RuntimeError(
            "#red-packet-answer-area not found."
        )

    # 4. Compare current codes
    current_codes = extract_red_packet_codes(str(target))

    # 5. Check whether displayed date is already today
    current_text = clean(target.get_text(" ", strip=True))
    date_is_current = current_date in current_text

    original_changed = not (
        current_codes == source_codes
        and date_is_current
    )

    if original_changed:
        # 6. Rebuild using current GMT+7 date
        new_area = build_red_packet_area(
            source_codes,
            current_date,
        )

        target.clear()

        fragment = BeautifulSoup(
            new_area,
            "html.parser",
        )

        for node in list(fragment.contents):
            target.append(node)

        update_wp_post(
            RED_PACKET_POST_ID,
            str(soup),
        )

        print(
            f"Red Packet updated: "
            f"{len(current_codes)} → {len(source_codes)} codes | "
            f"Date: {current_date}"
        )
    else:
        print(
            f"Red Packet: original post unchanged "
            f"({len(source_codes)} codes, {current_date})."
        )

    # Run even when the original is unchanged so failed translation updates
    # are retried on the next scheduled execution.
    sync_linked_translations(
        post,
        soup,
        sync_red_packet_translation_content,
        "Red Packet",
    )


# =========================================================
# RUN
# =========================================================

LOCALIZED = {
    "es": {
        "months": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
        "wotd": "Respuestas de palabra del día binance de hoy",
        "red": "codigo sobre rojo binance: códigos de hoy",
        "hourly": "Actualizado cada hora", "updated": "Última actualización",
        "theme": "Tema", "activity": "Fechas de la actividad",
        "prize": "Fondo de premios", "code": "Código",
        "waiting": "Próximamente.", "shared": "para repartir",
        "letters": "letras", "answers": "Respuestas", "length": "Número de letras",
    },
    "ru": {
        "months": "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(),
        "wotd": "слово дня бинанс: ответы на сегодня",
        "red": "red packet binance код сегодня",
        "hourly": "Обновляется каждый час", "updated": "Последнее обновление",
        "theme": "Тема", "activity": "Даты активности",
        "prize": "Призовой фонд", "code": "Код",
        "waiting": "Скоро обновим.", "shared": "для распределения",
        "letters": "букв", "answers": "Ответы", "length": "Количество букв",
    },
}

LOCALIZED.update({
    "zh-hant": {
        "wotd": "幣安wotd答案：今日幣安猜字解答",
        "red": "今日幣安紅包代碼",
        "hourly": "每小時更新", "updated": "最後更新",
        "theme": "主題", "activity": "活動日期", "prize": "獎池",
        "code": "代碼", "waiting": "即將更新。",
        "shared": "獎勵供瓜分", "letters": "個字母",
        "answers": "答案", "length": "字母數",
    },
    "ar": {
        "months": "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split(),
        "red": "اكواد صندوق العملات الرقمية بينانس اليوم",
        "hourly": "يتم التحديث كل ساعة", "updated": "آخر تحديث",
        "code": "الرمز", "waiting": "سيتم التحديث قريبًا.",
    },
    "sr": {
        "months": "јануара фебруара марта априла маја јуна јула августа септембра октобра новембра децембра".split(),
        "red": "red packet binance код телеграм — данашњи кодови",
        "hourly": "Ажурира се сваког сата", "updated": "Последње ажурирање",
        "code": "Код", "waiting": "Ускоро.",
    },
    "id": {
        "months": "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split(),
        "wotd": "jawaban wotd binance hari ini",
        "updated": "Terakhir diperbarui", "theme": "Tema",
        "activity": "Periode aktivitas", "prize": "Total hadiah",
        "waiting": "Segera diperbarui.", "shared": "untuk dibagikan",
        "letters": "huruf", "answers": "Jawaban", "length": "Jumlah huruf",
    },
    "vi": {
        "wotd": "Đáp án Binance WOTD hôm nay",
        "updated": "Cập nhật lần cuối", "theme": "Chủ đề",
        "activity": "Thời gian hoạt động", "prize": "Tổng giải thưởng",
        "waiting": "Sẽ sớm cập nhật.", "shared": "được chia sẻ",
        "letters": "chữ cái", "answers": "Đáp án", "length": "Số chữ cái",
    },
    "pt": {
        "months": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(),
        "wotd": "Respostas da Palavra do Dia da Binance de hoje",
        "updated": "Última atualização", "theme": "Tema",
        "activity": "Período da atividade", "prize": "Total de prêmios",
        "waiting": "Em breve.", "shared": "para distribuir",
        "letters": "letras", "answers": "Respostas", "length": "Número de letras",
    },
    "hi": {
        "months": "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
        "wotd": "आज के Binance WOTD के उत्तर",
        "updated": "अंतिम अपडेट", "theme": "विषय",
        "activity": "गतिविधि की तारीखें", "prize": "कुल पुरस्कार",
        "waiting": "जल्द अपडेट होगा।", "shared": "बाँटे जाएंगे",
        "letters": "अक्षर", "answers": "उत्तर", "length": "अक्षरों की संख्या",
    },
})

# Only synchronize the languages enabled for each article.
TRANSLATION_LANGUAGES = {
    "sync_red_packet_translation_content": {"es", "ru", "zh-hant", "ar", "sr"},
    "sync_wotd_translation_content": {"es", "ru", "id", "vi", "pt", "zh-hant", "hi"},
    "sync_red_packet_quiz_translation_content": "*",
}


def normalize_language(value):
    language = str(value).strip().lower().replace("_", "-")
    if language in {"zh-tw", "zh-hk", "zh-mo"} or language.startswith("zh-hant"):
        return "zh-hant"
    if language in LOCALIZED:
        return language
    return language.split("-")[0]


def normalize_digits(value):
    # Hindi/Arabic digits may occur in translated heading/table labels.
    return value.translate(str.maketrans("०१२३४५६७८९٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


# Optional translations for campaign names. Unknown themes use the CURRENT
# English value, so a new campaign can never freeze dates or keep an old theme.
THEME_TRANSLATIONS = {
    "IPOs Are Moving On-Chain": {
        "es": "Las OPI se trasladan a la blockchain",
        "ru": "IPO переходят на блокчейн",
        "id": "IPO Beralih ke Blockchain",
        "vi": "Các đợt IPO đang chuyển lên blockchain",
        "pt": "Os IPOs estão migrando para a blockchain",
        "zh-hant": "IPO 正在轉移至鏈上",
        "hi": "IPO ब्लॉकचेन पर आ रहे हैं",
    },
    "Binance Stock Options": {
        "es": "Opciones sobre acciones de Binance",
        "ru": "Опционы на акции Binance",
        "id": "Opsi Saham Binance",
        "vi": "Quyền chọn cổ phiếu Binance",
        "pt": "Opções de ações da Binance",
        "zh-hant": "幣安股票期權",
        "hi": "Binance स्टॉक ऑप्शंस",
    },
}


def local_date(value, lang):
    if lang in {"es", "pt"}:
        return f"{value.day} de {LOCALIZED[lang]['months'][value.month - 1]} de {value.year}"
    if lang == "zh-hant":
        return f"{value.year}年{value.month}月{value.day}日"
    if lang == "vi":
        return f"ngày {value.day} tháng {value.month} năm {value.year}"
    month = LOCALIZED[lang]["months"][value.month - 1]
    if lang == "ru":
        return f"{value.day} {month} {value.year} года"
    if lang == "sr":
        return f"{value.day}. {month} {value.year}."
    return f"{value.day} {month} {value.year}"


def local_value(value, lang, kind):
    value = clean(value)
    labels = LOCALIZED[lang]
    if not value or value.lower().rstrip(".") == "updating soon":
        return labels["waiting"]
    if kind == "theme":
        if value in THEME_TRANSLATIONS and lang in THEME_TRANSLATIONS[value]:
            return THEME_TRANSLATIONS[value][lang]
        print(
            f"WOTD {lang}: no theme translation for {value!r}; "
            "using current EN theme."
        )
        return value
    match = re.fullmatch(r"(.+?)\s+to be shared!?", value, re.I)
    if match:
        return f"{match.group(1)} {labels['shared']}!"
    # Bare amount/token needs no translation.
    if re.fullmatch(r"[\d\s.,]+\s+[A-Z0-9]+", value):
        return value
    print(
        f"WOTD {lang}: unrecognized prize wording; using current EN value."
    )
    return value


def put_html(target, markup):
    return copy_inner_html(target, BeautifulSoup(markup, "html.parser"))


def current_wotd_metadata_value(value, language, kind):
    """Translation failure must not retain previous campaign metadata."""
    try:
        return local_value(value, language, kind)
    except Exception as exc:
        print(f"WARNING WOTD {language} {kind}: {exc}; using current EN value.")
        return clean(value) or LOCALIZED[language]["waiting"]


def following_block(heading, names):
    """Includes wrapped lists/tables but never crosses the next H1-H3."""
    for node in heading.next_elements:
        name = getattr(node, "name", None)
        if name in {"h1", "h2", "h3"}:
            break
        if name in names:
            return node
    return None


def translated_length_heading(soup, length):
    exact = soup.find(id=f"binance-word-of-the-day-{length}-letter-answers")
    if exact:
        return exact
    candidates = []
    for heading in soup.find_all(["h2", "h3", "h4"]):
        text = normalize_digits(clean(heading.get_text(" ", strip=True))).lower()
        if (re.search(rf"(?<!\d){length}(?!\d)", text)
                and re.search(r"letter|letras?|букв|huruf|chữ cái|ký tự|字母|अक्षर", text)):
            candidates.append(heading)
    if len(candidates) != 1:
        raise RuntimeError(f"Ambiguous/missing {length}-letter heading: {len(candidates)} matches")
    return candidates[0]


def translated_answer_table(soup):
    heading = soup.find(id="binance-word-of-the-day-for-this-week")
    if heading:
        table = following_block(heading, {"table"})
        if table:
            return table
    candidates = []
    for table in soup.find_all("table"):
        lengths = {wotd_row_length(row) for row in table.find_all("tr")}
        if set("345678").issubset(lengths):
            candidates.append(table)
    if len(candidates) != 1:
        raise RuntimeError(f"Ambiguous/missing WOTD table: {len(candidates)} matches")
    return candidates[0]


def update_local_toc(soup, area_id, old_heading_id, heading_id, title):
    for anchor in soup.find_all("a", href=True):
        if anchor["href"] in {
            f"#{area_id}", f"#{heading_id}",
            f"#{old_heading_id}" if old_heading_id else "__none__",
        }:
            anchor.string = title
            if anchor["href"] != f"#{area_id}":
                anchor["href"] = f"#{heading_id}"


def sync_wotd_translation_content(source_soup, translated_soup, language):
    before = str(translated_soup)
    labels = LOCALIZED[language]
    area_id = "binance-wotd-answer-area"
    source_area = source_soup.find(id=area_id)
    area = translated_soup.find(id=area_id)
    # Stable marker is mandatory: do not guess and replace unrelated prose.
    if not source_area or not area:
        raise RuntimeError(f"Missing #{area_id}; restore marker in translation")
    heading = area.find(["h2", "h3"])
    old_id = heading.get("id") if heading else None
    heading_id = old_id or "wotd-current-answers"
    # Read the date from the finalized English area (same date even at midnight).
    match = re.search(r"Last updated:\s*([A-Za-z]+ \d{1,2}, \d{4})",
                      source_area.get_text(" ", strip=True))
    if not match:
        raise RuntimeError("WOTD source date missing")
    d = datetime.strptime(match.group(1), "%B %d, %Y").date()
    title = f"{labels['wotd']} — {local_date(d, language)}"
    if not heading:
        heading = translated_soup.new_tag("h2", id=heading_id)
        area.insert(0, heading)
    heading.string = title
    heading["id"] = heading_id
    update_local_toc(translated_soup, area_id, old_id, heading_id, title)
    # Both heading and Last updated use the finalized EN date, refreshed on
    # every daily run by update_wotd(), even when the answers do not change.
    # Localize each value independently: a new theme/prize cannot freeze dates.
    theme, reward = extract_wotd_current_meta(source_area)
    theme = current_wotd_metadata_value(theme, language, "theme")
    reward = current_wotd_metadata_value(reward, language, "prize")
    activity = ""
    for paragraph in source_area.find_all("p"):
        text = clean(paragraph.get_text(" ", strip=True))
        match = re.match(r"^Activity Dates\s*:\s*(.*)$", text, re.I)
        if match:
            activity = match.group(1)
            break
    activity_display = activity or labels["waiting"]
    try:
        dates = re.fullmatch(
            r"(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})", activity
        )
        if not dates:
            raise ValueError("unrecognized EN activity date format")
        start, end = [datetime.fromisoformat(x).date() for x in dates.groups()]
        activity_display = f"{local_date(start, language)} — {local_date(end, language)}"
    except ValueError as exc:
        print(f"WARNING WOTD {language} activity: {exc}; using current EN value.")
    fields = [
        (labels["theme"], theme),
        (labels["activity"], activity_display),
        (labels["updated"], local_date(d, language)),
        (labels["prize"], reward),
    ]
    markup = str(heading) + "\n" + "\n".join(
        f"<p><strong>{html.escape(key)}:</strong> {html.escape(value)}</p>"
        for key, value in fields
    )
    put_html(area, markup)

    # Table and each answer section fail independently and retry next run.
    try:
        src_table = find_wotd_table(source_soup)
        dst_table = translated_answer_table(translated_soup)
        source_rows = {wotd_row_length(r): r for r in src_table.find_all("tr")}
        target_rows = {wotd_row_length(r): r for r in dst_table.find_all("tr")}
        for length in "345678":
            if length not in source_rows or length not in target_rows:
                raise RuntimeError(f"Missing table row for {length} letters")
        for length in "345678":
            cells = target_rows[length].find_all(["td", "th"])
            cells[0].string = f"{length} {labels['letters']}"
            source_cell = source_rows[length].find_all(["td", "th"])[1]
            copy_inner_html(cells[1], source_cell)
            if clean(cells[1].get_text()).lower() == "updating soon.":
                cells[1].string = labels["waiting"]
        for row in dst_table.find_all("tr"):
            cells = row.find_all("th")
            if len(cells) == 2 and wotd_row_length(row) is None:
                cells[0].string = labels["length"]
                cells[1].string = labels["answers"]
        print(f"WOTD {language}: table 3–8 synchronized")
    except Exception as exc:
        print(f"WARNING WOTD {language} table: {exc}")

    for length in range(3, 9):
        try:
            source_heading = source_soup.find(id=f"binance-word-of-the-day-{length}-letter-answers")
            source_list = following_block(source_heading, {"ul", "ol"}) if source_heading else None
            if not source_list:
                raise RuntimeError("Source list missing")
            target_heading = translated_length_heading(translated_soup, length)
            target_list = following_block(target_heading, {"ul", "ol"})
            if not target_list:
                # Do not erase paragraphs when no list can be identified.
                # Insert a new list immediately after the identified heading.
                target_list = translated_soup.new_tag(source_list.name)
                target_heading.insert_after(target_list)
            copy_inner_html(target_list, source_list)
            for li in target_list.find_all("li"):
                if clean(li.get_text()).lower() == "updating soon.":
                    li.string = labels["waiting"]
            print(f"WOTD {language}: {length}-letter list synchronized")
        except Exception as exc:
            print(f"WARNING WOTD {language} {length}-letter list: {exc}")
    return before != str(translated_soup)


def sync_red_packet_translation_content(source_soup, translated_soup, language):
    before = str(translated_soup)
    area_id = "red-packet-answer-area"
    source_area = source_soup.find(id=area_id)
    area = translated_soup.find(id=area_id)
    if not source_area or not area:
        raise RuntimeError(f"Missing #{area_id}")
    codes = extract_red_packet_codes(str(source_area))
    if not codes:
        raise RuntimeError("No source codes; translation left intact")
    match = re.search(r"Last updated:\s*([A-Za-z]+ \d{1,2}, \d{4})",
                      source_area.get_text(" ", strip=True))
    if not match:
        raise RuntimeError("Red Packet source date missing")
    d = datetime.strptime(match.group(1), "%B %d, %Y").date()
    labels = LOCALIZED[language]
    old_heading = area.find(["h2", "h3"])
    old_id = old_heading.get("id") if old_heading else None
    heading_id = old_id or "red-packet-current-codes"
    title = f"{labels['red']} — {local_date(d, language)} ({labels['hourly']})"
    markup = (
        f'<h2 id="{html.escape(heading_id, quote=True)}">{html.escape(title)}</h2>'
        f"<p><strong>{labels['updated']}:</strong> {local_date(d, language)}</p>"
    )
    for item in codes:
        markup += f"<p>#{item['number']:02d} {labels['code']}: {html.escape(item['code'])}</p>"
    put_html(area, markup)
    update_local_toc(translated_soup, area_id, old_id, heading_id, title)
    return before != str(translated_soup)


def main():
    if os.getenv("RUN_MODE", "update").lower() != "update":
        print("feature.py: skip non-update run.")
        return

    tasks = [
        ("Dropee", update_dropee),
        ("Binance WOTD", update_wotd),
        ("Binance Red Packet", update_red_packet),
        ("Tower", update_tower),
        ("Garden Guard", update_garden_guard),
        ("PandaFiT", update_pandafit),
        ("Pixel Wars", update_pixel_wars),
        ("Gift Kombat", update_gift_kombat),
        ("Bullish Farm", update_bullish_farm),
        ("Binance Red Packet Quiz", update_red_packet_quiz),
        ("Latest News", update_latest_news_posts),
    ]

    for name, task in tasks:
        try:
            task()
        except Exception as e:
            print(f"ERROR {name}: {e}")


if __name__ == "__main__":
    main()
