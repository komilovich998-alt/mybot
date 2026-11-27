"""
AI TEST BOT — Claude + Gemini + OpenRouter (3 zanjirli)
========================================================
AI zanjiri: avval Claude, keyin Gemini, oxirida OpenRouter.
Qaysi kalit mavjud bo'lsa o'sha ishlaydi; ikkitasi bo'lsa birinchisi
xato bersa avtomatik keyingisiga o'tadi.

Kalitlar (hammasi ixtiyoriy, kamida bittasi kerak):
  BOT_TOKEN            — @BotFather tokeni (MAJBURIY)
  ANTHROPIC_API_KEY    — https://console.anthropic.com/settings/keys (pullik)
  GEMINI_API_KEY       — https://aistudio.google.com/apikey (BEPUZ, tavsiya!)
  OPENROUTER_API_KEY   — https://openrouter.ai/keys (bepul limit bilan)

Localda:
  export BOT_TOKEN="..."
  export GEMINI_API_KEY="..."
  python bot.py

Renderda: Environment Variables ga shu kalitlarni qo'shing.
"""

import json
import logging
import os
import sys

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

# ================== SOZLAMALAR ==================
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

CLAUDE_MODEL = "claude-sonnet-4-5"
GEMINI_MODEL = "gemini-2.0-flash"   # AI Studio bepul limitiga ega
OPENROUTER_MODEL = "google/gemini-2.0-flash-exp:free"

FANLAR = [
    "Matematika", "Fizika", "Kimyo", "Biologiya",
    "Tarix", "Geografiya", "Ona tili", "Ingliz tili",
    "Informatika", "Huquq asoslari",
]

FAN_TANLASH, SAVOL_JAVOB = range(2)

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ================== AI KLIENTLAR ==================
anthropic_client = None
gemini_client = None      # Gemini ham OpenAI-mos interfeys orqali ishlaydi
openrouter_client = None

if ANTHROPIC_API_KEY:
    from anthropic import AsyncAnthropic
    anthropic_client = AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

if GEMINI_API_KEY:
    # Gemini OpenAI-mos endpoint: alohida SDK shart emas
    from openai import AsyncOpenAI
    gemini_client = AsyncOpenAI(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        api_key=GEMINI_API_KEY,
    )

if OPENROUTER_API_KEY:
    from openai import AsyncOpenAI
    openrouter_client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY,
    )


# ================== AI CHAQIRUV ZANJIRI ==================
async def _claude(prompt: str, max_tokens: int, temp: float) -> str:
    resp = await anthropic_client.messages.create(
        model=CLAUDE_MODEL, max_tokens=max_tokens, temperature=temp,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()


async def _gemini(prompt: str, max_tokens: int, temp: float) -> str:
    resp = await gemini_client.chat.completions.create(
        model=GEMINI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=temp, max_tokens=max_tokens,
    )
    return resp.choices[0].message.content.strip()


async def _openrouter(prompt: str, max_tokens: int, temp: float) -> str:
    resp = await openrouter_client.chat.completions.create(
        model=OPENROUTER_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=temp, max_tokens=max_tokens,
    )
    return resp.choices[0].message.content.strip()


async def ai_sorash(prompt: str, max_tokens: int = 600, temp: float = 1.0) -> str:
    """Zanjir bo'ylab urinadi: Claude -> Gemini -> OpenRouter."""
    zanjir = []
    if anthropic_client:
        zanjir.append(("Claude", _claude))
    if gemini_client:
        zanjir.append(("Gemini", _gemini))
    if openrouter_client:
        zanjir.append(("OpenRouter", _openrouter))

    if not zanjir:
        raise RuntimeError(
            "AI kaliti yo'q! GEMINI_API_KEY (bepul), ANTHROPIC_API_KEY "
            "yoki OPENROUTER_API_KEY dan kamida bittasini qo'ying."
        )

    oxirgi_xato = None
    for nom, funksiya in zanjir:
        try:
            return await funksiya(prompt, max_tokens, temp)
        except Exception as e:
            logger.warning(f"{nom} ishlamadi, keyingisiga o'tamiz: {e}")
            oxirgi_xato = e
    raise RuntimeError(f"Barcha AI provayderlar xato berdi: {oxirgi_xato}")


# ================== SAVOL VA IZOHHO ==================
async def ai_savol_yarat(fan: str, qiyinlik: str, oldingi_mavzular: list) -> dict:
    mavzu_qatori = ", ".join(oldingi_mavzular[-5:]) if oldingi_mavzular else "yo'q"
    prompt = f"""Sen O'zbekiston maktab/universitet darajasidagi tajribali o'qituvchisan.
"{fan}" fanidan {qiyinlik} darajadagi BITTA yopiq tipdagi test savoli tuz.
Oldingi savollar mavzulari (ularni TAKRORLAMA): {mavzu_qatori}.

FAQAT quyidagi JSON formatida javob ber, boshqa hech narsa yozma:
{{
  "savol": "savol matni",
  "variantlar": ["A) ...", "B) ...", "C) ...", "D) ..."],
  "togri_index": 0,
  "izoh": "to'g'ri javob qisqa tushuntirishi",
  "mavzu": "savol tegib kelgan mavzu nomi"
}}
togri_index: 0=A, 1=B, 2=C, 3=D. Savol o'zbek tilida bo'lsin."""

    matn = await ai_sorash(prompt, max_tokens=700, temp=1.0)
    if "```" in matn:
        matn = matn.split("```")[1]
        if matn.startswith("json"):
            matn = matn[4:]
    return json.loads(matn)


async def ai_javob_tekshir(fan, savol, togri_javob, izoh,
                           foydalanuvchi_javobi, togri_mi) -> str:
    holat = "TO'G'RI ✅" if togri_mi else "NOTO'G'RI ❌"
    prompt = f"""Fan: {fan}
Savol: {savol}
To'g'ri javob: {togri_javob}
Tushuntirish: {izoh}
Foydalanuvchi javobi: {foydalanuvchi_javobi}

Foydalanuvchi javobi {holat}. 2-3 gapdan iborat do'stona izoh yoz:
- to'g'ri bo'lsa: qisqa rag'bat + chuqurlashtirish uchun maslahat
- noto'g'ri bo'lsa: qaysi qismda xato qilgan bo'lishi mumkinligi va mavzuni qanday o'rganish kerakligi
Faqat izoh yoz. O'zbek tilida."""
    return await ai_sorash(prompt, max_tokens=400, temp=0.7)


# ================== HANDLERLAR ==================
def fan_klaviaturasi() -> InlineKeyboardMarkup:
    tugmalar, row = [], []
    for fan in FANLAR:
        row.append(InlineKeyboardButton(fan, callback_data=f"fan:{fan}"))
        if len(row) == 2:
            tugmalar.append(row)
            row = []
    if row:
        tugmalar.append(row)
    return InlineKeyboardMarkup(tugmalar)


async def fan_tanlash_korsat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📚 *Mock imtihon botiga xush kelibsiz!*\n\n"
        "Biron bir fanni tanlang — AI sizga darajangizga mos savollar "
        "beradi va har bir javobni tushuntiradi.",
        parse_mode="Markdown",
        reply_markup=fan_klaviaturasi(),
    )
    return FAN_TANLASH


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await fan_tanlash_korsat(update, context)


async def fan_tanlandi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    fan = query.data.split(":", 1)[1]
    context.user_data.update(fan=fan, ball=0, savollar_soni=0, mavzular=[])

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🟢 Oson", callback_data="qiy:Oson"),
         InlineKeyboardButton("🟡 O'rta", callback_data="qiy:O'rta"),
         InlineKeyboardButton("🔴 Qiyin", callback_data="qiy:Qiyin")],
        [InlineKeyboardButton("🔄 Boshqa fan", callback_data="back")],
    ])
    await query.edit_message_text(
        f"✅ Fan: *{fan}*\n\nQiyinlik darajasini tanlang:",
        parse_mode="Markdown", reply_markup=kb,
    )
    return SAVOL_JAVOB


async def savol_yubor(update: Update, context: ContextTypes.DEFAULT_TYPE,
                      query=None):
    fan = context.user_data["fan"]
    qiyinlik = context.user_data.get("qiyinlik", "O'rta")

    try:
        savol_obj = await ai_savol_yarat(
            fan, qiyinlik, context.user_data.get("mavzular", []))
    except Exception as e:
        logger.error(f"AI xatosi: {e}")
        xabar = "⚠️ Savol yaratishda xatolik. Qaytadan urinib ko'ring."
        if query:
            await query.edit_message_text(xabar)
        else:
            await update.effective_message.reply_text(xabar)
        return SAVOL_JAVOB

    context.user_data["joriy_savol"] = savol_obj
    mavzu = savol_obj.get("mavzu", "noma'lum")
    context.user_data.setdefault("mavzular", []).append(mavzu)

    raqam = context.user_data["savollar_soni"] + 1
    ball = context.user_data["ball"]
    matn = (
        f"*{fan}* | {qiyinlik} | №{raqam}\n"
        f"Mavzu: _{mavzu}_\n"
        f"🏆 Ball: {ball}/{raqam - 1}\n\n"
        f"*Savol:* {savol_obj['savol']}\n\n"
        + "\n".join(savol_obj["variantlar"])
    )
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("A", callback_data="javob:0"),
        InlineKeyboardButton("B", callback_data="javob:1"),
        InlineKeyboardButton("C", callback_data="javob:2"),
        InlineKeyboardButton("D", callback_data="javob:3"),
    ]])
    if query:
        await query.edit_message_text(matn, parse_mode="Markdown", reply_markup=kb)
    else:
        await update.effective_message.reply_text(
            matn, parse_mode="Markdown", reply_markup=kb)
    return SAVOL_JAVOB


async def qiyinlik_tanlandi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["qiyinlik"] = query.data.split(":", 1)[1]
    return await savol_yubor(update, context, query=query)


async def keyingi_savol(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
        return await savol_yubor(update, context, query=query)
    return await savol_yubor(update, context)


async def javob_qabul(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    savol_obj = context.user_data.get("joriy_savol")
    if not savol_obj:
        await query.edit_message_text("Avval savol oling: /next yoki /start")
        return SAVOL_JAVOB

    tanlangan = int(query.data.split(":")[1])
    togri_index = savol_obj["togri_index"]
    togri_mi = tanlangan == togri_index

    context.user_data["savollar_soni"] += 1
    if togri_mi:
        context.user_data["ball"] += 1

    huruf = "ABCD"[tanlangan]
    togri_huruf = "ABCD"[togri_index]
    foydalanuvchi_javobi = savol_obj["variantlar"][tanlangan]
    togri_javob = savol_obj["variantlar"][togri_index]

    try:
        ai_izoh = await ai_javob_tekshir(
            context.user_data["fan"], savol_obj["savol"], togri_javob,
            savol_obj.get("izoh", ""), foydalanuvchi_javobi, togri_mi)
    except Exception:
        ai_izoh = savol_obj.get("izoh", "")

    natija = (
        f"{'✅ TO\'G\'RI!' if togri_mi else '❌ NOTO\'G\'RI'}\n\n"
        f"Sizning javobingiz: {huruf}) — "
        f"{'to\'g\'ri' if togri_mi else f'to\'g\'risi {togri_huruf})'}\n"
        f"To'g'ri javob: {togri_javob}\n\n"
        f"💡 {ai_izoh}\n\n"
        f"🏆 Natija: {context.user_data['ball']}/{context.user_data['savollar_soni']}"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("➡️ Keyingi savol", callback_data="next")],
        [InlineKeyboardButton("🔄 Fan o'zgartirish", callback_data="back")],
    ])
    await query.edit_message_text(natija, reply_markup=kb)
    return SAVOL_JAVOB


async def statistika(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ball = context.user_data.get("ball", 0)
    soni = context.user_data.get("savollar_soni", 0)
    foiz = round(ball / soni * 100) if soni else 0
    baho = ("🏆 A'lo!" if foiz >= 85 else
            "👍 Yaxshi!" if foiz >= 65 else
            "📚 O'rtacha" if foiz >= 45 else
            "💪 Yana mashq qiling!")
    await update.message.reply_text(
        f"📊 *Statistikangiz*\n\nSavollar: {soni}\nTo'g'ri: {ball}\n"
        f"Ko'rsatkich: {foiz}%\n\n{baho}",
        parse_mode="Markdown")


async def orqaga(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    return await fan_tanlash_korsat(update, context)


async def bekor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Imtihon bekor qilindi. Qaytadan boshlash uchun /start bosing.")
    return ConversationHandler.END


# ================== ISHGA TUSHIRISH ==================
def main():
    if not BOT_TOKEN:
        print("XATO: BOT_TOKEN muhit o'zgaruvchisi yo'q!")
        sys.exit(1)

    mavjud = [n for n, c in [("Claude", anthropic_client),
                             ("Gemini", gemini_client),
                             ("OpenRouter", openrouter_client)] if c]
    if not mavjud:
        print("XATO: Kamida bitta AI kaliti kerak! "
              "Bepul uchun GEMINI_API_KEY qo'ying: aistudio.google.com/apikey")
        sys.exit(1)

    print(f"🤖 Bot ishga tushdi (AI zanjiri: {' -> '.join(mavjud)})")

    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CallbackQueryHandler(fan_tanlandi, pattern=r"^fan:"),
        ],
        states={
            FAN_TANLASH: [CallbackQueryHandler(fan_tanlandi, pattern=r"^fan:")],
            SAVOL_JAVOB: [
                CallbackQueryHandler(qiyinlik_tanlandi, pattern=r"^qiy:"),
                CallbackQueryHandler(javob_qabul, pattern=r"^javob:"),
                CallbackQueryHandler(keyingi_savol, pattern=r"^next"),
                CallbackQueryHandler(orqaga, pattern=r"^back"),
                CommandHandler("next", keyingi_savol),
                CommandHandler("stat", statistika),
            ],
        },
        fallbacks=[CommandHandler("start", start), CommandHandler("cancel", bekor)],
    )
    app.add_handler(conv)

    port = int(os.getenv("PORT", "8080"))
    external_url = os.getenv("RENDER_EXTERNAL_URL")

    if external_url:
        app.run_webhook(
            listen="0.0.0.0", port=port,
            url_path=BOT_TOKEN,
            webhook_url=f"{external_url}/{BOT_TOKEN}",
        )
    else:
        app.run_polling()


if __name__ == "__main__":
    main()
