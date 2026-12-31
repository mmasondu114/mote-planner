"""Deterministic bilingual intake. All extracted tasks are editable previews."""

import base64
import binascii
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from io import BytesIO
from pathlib import PureWindowsPath

from PIL import ExifTags, Image, UnidentifiedImageError

from .schemas import AgentConfig, TaskDraft, local_now


_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DAY_WORDS = {"今天": 0, "今晚": 0, "今早": 0, "明天": 1, "明早": 1, "明晚": 1, "后天": 2, "后晚": 2,
              "today": 0, "tonight": 0, "tomorrow": 1, "day after tomorrow": 2}
_DAY = re.compile(
    r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}月\d{1,2}[日号]|(?:下|本|这)?(?:周|星期|礼拜)[一二三四五六日天]"
    r"|今天|今晚|今早|明天|明早|明晚|后天|后晚|\d{1,3}天后"
    r"|\b(day after tomorrow|tomorrow|today|tonight|in\s+\d{1,3}\s+days?"
    r"|(?:next\s+)?(?:" + "|".join(_WEEKDAYS) + r"))\b", re.I)
_CLOCK = re.compile(
    r"(?P<period>凌晨|早上|上午|中午|下午|晚上)?\s*(?<!\d)(?P<h>\d{1,2})"
    r"(?:[:：](?P<m>[0-5]\d)\s*(?P<ampm1>am|pm)?"
    r"|\s*(?P<ampm2>am|pm)\b|[点时](?P<zhmin>半|[0-5]?\d分?)?(?!间))", re.I)
_DURATION = re.compile(
    r"(?<![\d.])(?P<amount>\d{1,5}(?:\.\d{1,2})?)\s*"
    r"(?P<unit>个?小时|钟头|分钟?|hours?\b|hrs?\b|h(?=\d{1,3}m\b)|h\b|minutes?\b|mins?\b|m\b)", re.I)
_PRIORITY = re.compile(r"(?<![A-Za-z0-9])p([0-3])(?![A-Za-z0-9])", re.I)
_CATEGORIES = {
    "exam": r"考试|测验|期[中末]|备考|\b(?:exam|quiz|midterm|finals?)\b",
    "project": r"项目|演示|汇报|开发|设计|幻灯片|\b(?:project|proposal|slides?|presentation|prototype|design|code|build)\b",
    "study": r"作业|报告|实验|章节|阅读|读书|复习|论文|背单词|预习|课本|学习|\b(?:read|chapter|assignment|homework|study|review|report|lab|essay|paper|syllabus|lecture)\b",
    "life": r"买|洗衣|打扫|健身|跑步|预约|邮箱|邮件|购物|散步|\b(?:buy|grocer\w*|laundry|clean|appointment|walk|email|errands?|shop|rent)\b",
}
_SEPARATORS = re.compile(
    r"[\n\r,，、;；。!?！？]+|(?<!\d)\.(?=\s|$)|\.(?=\s+[A-Z])"
    r"|\b(?:and then|and also|and|then|also)\b|然后|以及|并且|接着|还有|再(?=[写读做去买背交])"
    r"|[和并](?=[写读做去买背交洗]|复习|完成|整理|提交|准备|预约|学习|今[天晚]|明[天晚]|后天|下?周"
    r"|[\u4e00-\u9fff]{1,6}(?:作业|考试|报告))", re.I)


def _deadline(text: str, now: datetime) -> tuple[datetime | None, str]:
    day_match = _DAY.search(text)
    clock_match = _CLOCK.search(text)
    if not (day_match or clock_match):
        return None, text
    day = now.date()
    word = day_match[0].lower() if day_match else ""
    default_time = {"tonight": (22, 0), "今晚": (22, 0), "明晚": (22, 0), "后晚": (22, 0), "今早": (9, 0), "明早": (9, 0)}
    hour, minute = default_time.get(word, (23, 59))
    try:
        if word in _DAY_WORDS:
            day += timedelta(days=_DAY_WORDS[word])
        elif re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", word):
            day = date(*map(int, word.split("-")))
        elif "月" in word:
            month, number = map(int, re.findall(r"\d+", word))
            day = date(day.year, month, number)
            if day < now.date():
                day = date(day.year + 1, month, number)
        elif word.startswith("in ") or word.endswith("天后"):
            day += timedelta(days=int(re.search(r"\d+", word)[0]))
        elif word:
            idx = ("一二三四五六日".index(word[-1].replace("天", "日")) if
                   word[-1] in "一二三四五六日天" else _WEEKDAYS.index(word.split()[-1]))
            offset = idx - day.weekday()
            if word.startswith(("下", "next ")):
                offset += 7
            elif not word.startswith(("本", "这")):
                offset %= 7
            day += timedelta(days=offset)
        if clock_match:
            hour = int(clock_match["h"])
            zhmin = (clock_match["zhmin"] or "0").rstrip("分")
            minute = 30 if zhmin == "半" else int(clock_match["m"] or zhmin)
            ampm = (clock_match["ampm1"] or clock_match["ampm2"] or "").lower()
            period = clock_match["period"]
            if ampm and not 1 <= hour <= 12:
                return None, text
            if ampm:
                hour = hour % 12 + (12 if ampm == "pm" else 0)
            elif hour < 12 and (period in ("下午", "晚上") or word in ("今晚", "明晚", "后晚", "tonight")):
                hour += 12
            elif hour < 8 and period == "中午":
                hour += 12
            elif hour == 12 and period == "凌晨":
                hour = 0
        deadline = datetime.combine(day, time(hour, minute), now.tzinfo)
    except (ValueError, OverflowError):
        return None, text
    # Remove only the time expressions we actually understood.
    for match in sorted((m for m in (day_match, clock_match) if m), key=lambda m: -m.start()):
        prefix = re.sub(r"(?:\b(?:due|by|on|at|before|this|ddl)\b\s*[:：]?\s*|截止(?:日期)?\s*[:：]?\s*)+$",
                        "", text[:match.start()], flags=re.I)
        suffix = re.sub(r"^\s*(?:之前|以前|前|截止)", " ", text[match.end():])
        text = prefix + " " + suffix
    return deadline, text


def _time_range(text: str, now: datetime):
    first = _CLOCK.search(text)
    if not first:
        return None
    join = re.match(r"\s*(?:到|至|[-–—~]|\bto\b)\s*", text[first.end():], re.I)
    if not join:
        return None
    second = _CLOCK.match(text, first.end() + join.end())
    if second:
        second_end = second.end()
        end_dt, _ = _deadline(second[0], now)
        if not end_dt:
            return None
        end_hour, end_min = end_dt.hour, end_dt.minute
        second_has_period = any(second[k] for k in ("period", "ampm1", "ampm2"))
    else:
        # Support ranges omitting the trailing ":00", e.g. "14:00-15" or "14：00-15".
        bare = re.match(r"(?P<h>\d{1,2})(?!\d|[:：]|分|小|个|h|m\b)", text[first.end() + join.end():], re.I)
        if not bare or not 0 <= int(bare["h"]) <= 24:
            return None
        second_end = first.end() + join.end() + bare.end()
        end_hour, end_min = int(bare["h"]), 0
        second_has_period = False
    prefix = re.sub(r"(?:从|\bfrom)\s*$", "", text[:first.start()], flags=re.I)
    start, title = _deadline(prefix + first[0] + " " + text[second_end:], now)
    if not start:
        return None
    if end_hour == 24:
        end = datetime.combine(start.date() + timedelta(days=1), time(0, 0), now.tzinfo)
    else:
        end = datetime.combine(start.date(), time(end_hour, end_min), now.tzinfo)
    if start.hour >= 18 and end_hour == 12 and not second_has_period:
        end = datetime.combine(start.date() + timedelta(days=1), time(0, end_min), now.tzinfo)
    elif start.hour >= 18 and end_hour <= 6:
        end += timedelta(days=1)
    elif start.hour >= 12 and 1 <= end_hour < 12 and not second_has_period:
        end += timedelta(hours=12)
    if end <= start:
        return None
    return start, int((end - start).total_seconds() // 60), title


def _fields(text: str, now: datetime):
    window = _time_range(text, now)
    if window:
        fixed_start, duration, title = window
        deadline = None
    else:
        fixed_start = None
        deadline, title = _deadline(text, now)
    minutes = 0
    for match in _DURATION.finditer(title):
        hours = match["unit"].lower().startswith("h") or match["unit"] in ("小时", "个小时", "钟头")
        minutes += round(float(match["amount"]) * (60 if hours else 1))
    title = _DURATION.sub(" ", title)
    if "半小时" in title:
        minutes += 30
        title = title.replace("半小时", " ")
    if window:
        minutes = duration
    priority_match = _PRIORITY.search(text)
    urgent = re.search(r"紧急|加急|急件|很急|急用|^急[：:\s]|\b(?:urgent|asap)\b", text, re.I)
    category = next((k for k, p in _CATEGORIES.items() if re.search(p, text, re.I)), "life")
    high = category in ("exam", "project") or re.search(r"报告|论文|编程|\b(?:report|essay|coding|research)\b", text, re.I)
    energy = "high" if high else ("low" if category == "life" else "medium")
    energy_match = re.search(r"(低|中|高)[耗精]?能(?:量)?|\b(low|medium|high)[ -]energy\b", text, re.I)
    if energy_match:
        energy = {"低": "low", "中": "medium", "高": "high"}.get(energy_match[1]) or energy_match[2].lower()
        title = title.replace(energy_match[0], "")
    priority = "P2"
    if priority_match:
        priority = "P" + priority_match[1]
    elif urgent:
        priority = "P0"
    elif category == "exam" or re.search(r"(?<![a-z])ddl(?![a-z])|截止", text, re.I) or (
            deadline and deadline <= now + timedelta(days=1)):
        priority = "P1"
    title = _PRIORITY.sub("", title)
    if urgent:
        title = title.replace(urgent[0], "")
    title = re.sub(r"^(?:\s*(?:[-*•☐]|\d+[.)、]|\[[ xX]?\]))+\s*", "", title)
    title = re.sub(r"(?:截止(?:日期)?|预计(?:用时|耗时)?|用时|耗时|时长|需要)\s*[:：]?\s*(?=$|\s)", " ", title)
    title = re.sub(r"^(?:\s*(?:我要|我需要|请帮我|请|\bI (?:need|have|want) to\b|\bI must\b))+", "", title, flags=re.I)
    title = re.sub(r"(?:\b(?:due|by|on|at|for|takes?|ddl)\b\s*|之前|以前|前|截止|以内)+\s*[:：]?\s*(?=$|[,)）;])",
                   "", title, flags=re.I)
    title = re.sub(r"^\s*(?:前|之前|以前|截止)\s*", "", title)
    title = re.sub(r"[(（]\s*[)）]", "", title)
    title = re.sub(r"\s+", " ", title).strip(" -:：,，()（）;.。")
    return title, category, priority, deadline, minutes, energy, priority_match is not None or bool(urgent), fixed_start


def _spoken_number(match: re.Match) -> str:
    src = match.string
    # Keep quantifier "一点" (e.g. "买一点点奶茶", "做一点作业") from turning into 01:00.
    if match[0] == "一" and src[match.end():match.end() + 1] == "点":
        prev = src[match.start() - 1:match.start()]
        after = src[match.end() + 1:match.end() + 2]
        if (not prev or prev not in "早上中下晚晨午天周日号到至-–—~") and (
            not after or after not in "半钟整分前到至-–—~0123456789零一二三四五六七八九十"
        ):
            return match[0]
    number = match[0].replace("两", "二")
    digits = "零一二三四五六七八九"
    if "十" in number:
        tens, units = number.split("十", 1)
        return str((digits.index(tens) if tens else 1) * 10 + (digits.index(units) if units else 0))
    return "".join(str(digits.index(c)) for c in number)


_DUE = re.compile(r"截止|之前|以前|[点时分\d]前|\b(?:due|by|before|ddl)\b", re.I)
_CHAT_END_LIMIT = re.compile(
    r"(?:(?P<zh>不要超过|不要晚于|别超过|别晚于|不超过|不晚于)"
    r"|\b(?:(?:don['’]t|do not)\s+(?:go (?:past|over|beyond)|exceed|finish after|end after)|no later than|not later than)\b)"
    r"\s*(?P<clock>" + _CLOCK.pattern + r"|[零一二两三四五六七八九十]+点(?:半)?)"
    r"(?=\s*(?:$|[,，、;；。.!?！？]|\b(?:and|then)\b))", re.I)


def normalize_chat_end_limits(text: str) -> str:
    """Honor an upper clock limit without changing unrelated negative instructions."""
    return _CHAT_END_LIMIT.sub(lambda m: ("截止" if m["zh"] else "by ") + m["clock"], text)


def chat_plan_start(text: str, now: datetime) -> datetime:
    """A plan for tomorrow should not fill today's open blocks."""
    days = {m[0] for m in _DAY.finditer(text)}
    has_end_limit = normalize_chat_end_limits(text) != text
    if len(days) == 1 and (has_end_limit or not _DUE.search(text)):
        day, _ = _deadline(days.pop(), now)
        if day:
            hour = 18 if has_end_limit and re.search(
                r"今晚|明晚|后晚|\b(?:tonight|tomorrow (?:evening|night))\b", text, re.I) else 0
            return max(now, day.replace(hour=hour, minute=0, second=0, microsecond=0))
    return now


def chat_plan_window(text: str) -> str | None:
    """Honor a single explicit part-of-day word so '明天下午' is not pushed to evening."""
    hits = [name for name, pat in (
        ("morning", r"早上|上午|明早|今早|\bmorning\b"),
        ("afternoon", r"下午|午后|\bafternoon\b"),
        ("evening", r"傍晚|\bevening\b"),
        ("night", r"晚上|明晚|今晚|后晚|\bnight\b"),
    ) if re.search(pat, text, re.I)]
    return hits[0] if len(hits) == 1 else None


def chat_wants_split(text: str) -> bool:
    """Split a long task by max_block_minutes only when the user asks to split it."""
    if re.search(r"不[要能用]?拆|别拆|无需拆|合并|\b(?:don't|do not|no|without)\s+split\b", text, re.I):
        return False
    return bool(re.search(r"拆[分开成]|分段|\bsplit\b", text, re.I))


def parse_tasks(text: str, language: str | None = None, now: datetime | None = None,
                *, chat: bool = False) -> list[TaskDraft]:
    now = now or local_now()
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"(?<![第零一二两三四五六七八九十])(?:[一二两三四五六七八九]?十[一二三四五六七八九]?|[零一二两三四五六七八九]+)"
                  r"(?=个?小时|个半小时|分钟?|点|天后)", _spoken_number, text)
    # Normalize before splitting so a comma-separated duration stays attached to its task.
    text = re.sub(r"(?<![\d.])(\d{1,5})(?:个半小时|个?小时半)", r"\1.5小时", text)
    text = text.replace("半个小时", "半小时")
    text = normalize_chat_end_limits(text)
    # Preserve a labelled requirements field (including its internal commas)
    # instead of treating each deliverable as another calendar appointment.
    notes = {}
    if not chat:
        def keep_note(match):
            marker = f"\ue001{len(notes)}\ue002"
            notes[marker] = match.group(1).strip()
            return " " + marker
        text = re.sub(r"[, \t]+(?:提交要求|要求|备注|requirements?|notes?)\s*:\s*([^\n\r;]+)",
                      keep_note, text, flags=re.I)
    # Attach separated qualifiers ("write lab report, due Friday, 45m") to their task.
    fragments: list[str] = []
    qualifiers = ""
    for fragment in _SEPARATORS.split(text):
        fragment = fragment.strip()
        if not fragment:
            continue
        if not _fields(fragment, now)[0]:
            if fragments:
                fragments[-1] += " " + fragment
            else:
                qualifiers += fragment + " "
        else:
            fragments.append(qualifiers + fragment)
            qualifiers = ""
    drafts = []
    for fragment in fragments:
        note = ""
        if notes:
            marker = re.search(r"\ue001\d+\ue002", fragment)
            if marker and marker[0] in notes:
                note = notes[marker[0]]
                fragment = fragment.replace(marker[0], "")
        title, category, priority, deadline, minutes, energy, explicit_priority, fixed_start = _fields(fragment, now)
        if not title:
            if note and drafts:
                drafts[-1].notes = note
            continue
        if chat and deadline and _CLOCK.search(fragment) and not _DUE.search(fragment):
            fixed_start, deadline = deadline, None
        confidence = .66 + .12 * bool(deadline) + .12 * bool(minutes) + .05 * explicit_priority
        drafts.append(TaskDraft(
            title=title, category=category, priority=priority, deadline=deadline, fixed_start=fixed_start,
            estimated_minutes=minutes or {"exam": 60, "project": 60, "study": 45, "life": 30}[category],
            energy_required=energy, confidence=round(confidence, 2), notes=note,
        ))
        drafts[-1]._estimated_clock = bool(deadline and not _CLOCK.search(fragment))
    return drafts


def decode_image_base64(encoded: str) -> bytes:
    if encoded.startswith("data:"):
        header, sep, encoded = encoded.partition(",")
        if not sep or not header.endswith(";base64"):
            raise ValueError("Expected a base64 image data URI")
    try:
        return base64.b64decode("".join(encoded.split()), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid base64 image") from exc


def _metadata_text(value: object) -> str:
    if isinstance(value, bytes):
        if value.startswith(b"UNICODE\x00"):
            data = value[8:]
            codec = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-16-be"
            return data.decode(codec, errors="replace").strip("\x00 ")
        return value.removeprefix(b"ASCII\x00\x00\x00").decode("utf-8", errors="replace").strip("\x00 ")
    return value.strip() if isinstance(value, str) else ""


def _inspect_image(data: bytes) -> tuple[str, str, str]:
    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
        with Image.open(BytesIO(data)) as img:
            img.load()
            description = f"{img.format} {img.width}×{img.height}"
            # PNG tEXt/iTXt keywords are author-defined (e.g. a scanner's "OCR Result").
            technical = {"software", "author", "copyright", "creation time", "source", "disclaimer", "warning"}
            values = [val for key, val in getattr(img, "text", {}).items()
                      if key.casefold() not in technical and not key.startswith(("XML:", "Raw profile type "))]
            values.append(img.info.get("comment"))
            exif = img.getexif()
            values.extend(exif.get(tag) for tag in (270, 37510))
            if ExifTags.IFD.Exif in exif:
                values.append(exif.get_ifd(ExifTags.IFD.Exif).get(37510))
            for tag in (40091, 40092, 40095):  # Windows EXIF title, comment and subject.
                value = exif.get(tag)
                if isinstance(value, bytes):
                    values.append(value.decode("utf-16-le", errors="replace").rstrip("\x00"))
            lines = dict.fromkeys(filter(None, map(_metadata_text, values)))
            return Image.MIME.get(img.format, "application/octet-stream"), description, "\n".join(lines)
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError("Invalid or unreadable image") from exc


async def extract_tasks_from_image(filename: str, image_bytes: bytes | None = None,
                                   hint: str | None = None, language: str | None = None, *,
                                   agent: AgentConfig | None = None, api_key: str | None = None,
                                   now: datetime | None = None) -> tuple[str, list[TaskDraft]]:
    hint = (hint or "").strip()
    description, metadata, vision_text = "", "", ""
    if image_bytes is not None:
        mime, description, metadata = _inspect_image(image_bytes)
        if agent and agent.provider in ("openai_compatible", "anthropic_compatible") and agent.endpoint_url:
            from .agent_framework.adapters import AgentError, extract_vision_text

            try:
                vision_text = await extract_vision_text(agent, api_key, image_bytes, mime, hint, language or "zh")
            except AgentError:
                pass  # Use the same editable local preview when the remote model is unavailable.
    evidence = [vision_text.strip()] if vision_text.strip() else list(dict.fromkeys(filter(None, (hint, metadata))))
    stem = re.sub(r"_+|(?<!\d)-|-(?!\d)", " ", PureWindowsPath(filename).stem).strip()
    extracted = "\n".join(evidence)
    if not re.fullmatch(r"(?:syllabus|assignment|homework|checklist|课表|课程表|教学大纲|作业单|作业)?",
                        extracted.strip(), re.I):
        drafts = parse_tasks(extracted, language, now)
        if drafts:
            return extracted, drafts
    if not evidence and re.search(r"\b(?:read|review|submit|finish|write|prepare|buy|complete)\b|[买写读]|复习|提交|完成", stem, re.I):
        drafts = parse_tasks(stem, language, now)
        if drafts:
            return stem, drafts

    # Without recognized text, create a review checklist, with no invented deadlines or claims of OCR.
    english = language == "en"
    if re.search(r"exam|quiz|考试|测验", stem + hint, re.I):
        checklist = ("Review exam topics 20m; Practice exam questions 45m; Review missed questions 20m"
                     if english else "整理考试范围 20分钟；做考试练习题 45分钟；复习错题 20分钟")
    elif re.search(r"syllabus|课表|课程表|教学大纲", stem + hint, re.I):
        checklist = ("Read the syllabus 20m; List assignment deadlines 15m; Plan the first reading 30m"
                     if english else "阅读课程大纲 20分钟；整理作业截止日期 15分钟；安排第一章预习 30分钟")
    else:
        checklist = ("Read the assignment brief 15m; Prepare an assignment outline 30m; Review the submission checklist 15m"
                     if english else "阅读作业要求 15分钟；整理作业提纲 30分钟；核对提交清单 15分钟")
    note = ("Suggested checklist. Confirm the tasks against the image." if english
            else "建议清单，请对照图片确认任务。")
    drafts = [draft.model_copy(update={"confidence": .45, "notes": note})
              for draft in parse_tasks(checklist, language, now)]
    return "\n".join(filter(None, (description, note, checklist))), drafts
