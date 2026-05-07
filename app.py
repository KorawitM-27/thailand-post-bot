import os, threading, time, logging, random
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.messaging import (
    Configuration, ApiClient, MessagingApi,
    ReplyMessageRequest, TextMessage
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent
from linebot.v3.exceptions import InvalidSignatureError
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()  # โหลดจาก .env ตอน dev local

# ===== Logging =====
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)
logging.getLogger('werkzeug').setLevel(logging.ERROR)

# ===== Keys (จาก Environment Variables) =====
LINE_TOKEN  = os.environ.get('LINE_TOKEN')
LINE_SECRET = os.environ.get('LINE_SECRET')
GEMINI_KEY  = os.environ.get('GEMINI_KEY')

# ===== ตารางราคา =====
RATE_TABLE = """
=== ตารางอัตราค่าบริการส่งของระหว่างประเทศ (ไปรษณีย์ไทย) ===

[โซนประเทศ]
โซน 1: กัมพูชา ลาว เมียนมา เวียดนาม
โซน 2: อินโดนีเซีย มาเลเซีย ฟิลิปปินส์ สิงคโปร์ บรูไน ติมอร์-เลสเต
โซน 3: จีน ฮ่องกง ญี่ปุ่น เกาหลีใต้ มาเก๊า ไต้หวัน มองโกเลีย
โซน 4: บังกลาเทศ ภูฏาน อินเดีย มัลดีฟส์ เนปาล ปากีสถาน ศรีลังกา
โซน 5: ออสเตรเลีย นิวซีแลนด์ ปาปัวนิวกินี ฟิจิ และหมู่เกาะแปซิฟิก
โซน 6: ออสเตรีย เบลเยียม สาธารณรัฐเช็ก เดนมาร์ก ฟินแลนด์ ฝรั่งเศส เยอรมนี กรีซ ฮังการี ไอร์แลนด์ อิตาลี เนเธอร์แลนด์ นอร์เวย์ โปแลนด์ โปรตุเกส สเปน สวีเดน สวิตเซอร์แลนด์ สหราชอาณาจักร รัสเซีย และยุโรปอื่นๆ
โซน 7: แคนาดา สหรัฐอเมริกา เม็กซิโก และอเมริกากลาง/ใต้
โซน 8: บาห์เรน อียิปต์ อิสราเอล จอร์แดน คูเวต เลบานอน โอมาน กาตาร์ ซาอุดีอาระเบีย ตุรกี UAE และตะวันออกกลาง/แอฟริกา

--- EMS World (ด่วนพิเศษระหว่างประเทศ) ---
น้ำหนัก(กรัม) | โซน1 | โซน2 | โซน3 | โซน4 | โซน5 | โซน6 | โซน7 | โซน8
100g         | 340  | 390  | 490  | 490  | 540  | 590  | 590  | 590
250g         | 390  | 470  | 590  | 590  | 640  | 720  | 720  | 720
500g         | 460  | 570  | 710  | 710  | 790  | 910  | 910  | 910
1000g        | 580  | 760  | 950  | 950  | 1080 | 1270 | 1270 | 1270
1500g        | 700  | 950  | 1190 | 1190 | 1370 | 1630 | 1630 | 1630
2000g        | 820  | 1140 | 1430 | 1430 | 1660 | 1990 | 1990 | 1990
3000g        | 1060 | 1520 | 1910 | 1910 | 2240 | 2730 | 2730 | 2730
5000g        | 1540 | 2280 | 2870 | 2870 | 3400 | 4210 | 4210 | 4210
10000g       | 2740 | 4300 | 5300 | 5300 | 6260 | 7930 | 7930 | 7930
20000g       | 5140 | 8340 | 10220| 10220| 12140| 15530| 15530| 15530
30000g       | 7540 | 12380| 15140| 15140| 18020| 23130| 23130| 23130
ระยะเวลา: 3-5 วัน (โซน1-3), 5-7 วัน (โซน4-5), 7-11 วัน (โซน6-8)

--- พัสดุไปรษณีย์ระหว่างประเทศ ทางอากาศ (Air Parcel) ---
น้ำหนัก(กรัม) | โซน1 | โซน2 | โซน3 | โซน4 | โซน5 | โซน6 | โซน7 | โซน8
500g         | 385  | 460  | 530  | 530  | 580  | 660  | 680  | 680
1000g        | 485  | 595  | 700  | 700  | 770  | 895  | 925  | 925
2000g        | 685  | 865  | 1040 | 1040 | 1150 | 1365 | 1415 | 1415
5000g        | 1285 | 1675 | 2060 | 2060 | 2310 | 2775 | 2885 | 2885
10000g       | 2285 | 3050 | 3810 | 3810 | 4310 | 5225 | 5435 | 5435
20000g       | 4285 | 5800 | 7310 | 7310 | 8310 | 10125| 10535| 10535
ระยะเวลา: 7-14 วัน

--- พัสดุไปรษณีย์ระหว่างประเทศ ภาคพื้น/SAL ---
ราคาถูกกว่าทางอากาศประมาณ 20-30%
ระยะเวลา: 15-30 วัน

--- ePacket (สำหรับ e-Commerce) ---
น้ำหนักสูงสุด: 2,000 กรัม
ราคาเริ่มต้น: 150-250 บาท (ขึ้นกับประเทศ)
ระยะเวลา: 7-14 วัน
ให้บริการ: จีน ฮ่องกง ญี่ปุ่น เกาหลี สหรัฐอเมริกา ออสเตรเลีย สิงคโปร์ มาเลเซีย และอื่นๆ

--- ไปรษณีย์ลงทะเบียนระหว่างประเทศ (R) ---
น้ำหนักสูงสุด: 2,000 กรัม
ราคาเริ่มต้น: ประมาณ 70-120 บาท (ขึ้นกับโซน)

วิธีคำนวณ:
1. รับน้ำหนัก (กรัม) และประเทศปลายทางจากลูกค้า
2. หาโซนของประเทศ
3. ค้นหาราคาจากตาราง
4. บอกราคาและระยะเวลา พร้อมแนะนำบริการที่เหมาะสม
"""

SYSTEM_PROMPT = f"""คุณคือเจ้าหน้าที่งานต่างประเทศของบริษัทไปรษณีย์ไทย จำกัด ที่เชี่ยวชาญด้านการส่งของระหว่างประเทศ

{RATE_TABLE}

ความสามารถของคุณ:
1. คำนวณค่าบริการได้แม่นยำจากตารางด้านบน โดยรับข้อมูล: ประเทศปลายทาง + น้ำหนัก
2. แนะนำบริการที่เหมาะสมตามความต้องการของลูกค้า (ราคา/ความเร็ว)
3. ตรวจสอบสิ่งของต้องห้าม
4. แนะนำ HS Code สำหรับสินค้า
5. อธิบายเอกสารที่ต้องใช้ (CN22, CN23)
6. การส่งสิ่งของไปยังปลายทางประเทศอเมริกา ที่เป็น EMS World และพัสดุทางอากาศผู้ส่งต้องมี User ของ DPostinter และมีการผูกบัตรเครดิต เนื่องจากต้องชำระภาษีศุลกากรขาออก
7. การส่งสิ่งของไปยังประเทศอเมริกาที่ไม่ต้องชำระภาษีศุลกากรขาออก และเงื่อนไขการส่ง
7.1 เงื่อนไขการฝากส่ง ePacket ปลายทาง USA📦
👉 น้ำหนักได้สูงสุด 5 กก.
👉 ขนาดไม่เกิน 55 cm. กว้าง ยาว สูง รวมกัน 3 ด้าน ไม่เกิน 100 cm.
👉 มูลค่าสิ่งของไม่เกิน 60 USD ระบุเป็น USD เท่านั้น
👉 หากลูกค้าต้องการฝากส่งสิ่งของที่มีมูลค่าเกิน 60 USD แนะนำให้ใช้บริการ Courier Post, Courier One Price
👉 อัตราค่าฝากส่ง รวมค่าภาษีนำเข้าและค่าธรรมเนียมที่ปลายทางแล้ว (DDP)
7.2 ปลายทางที่รับฝาก 🌎
👉 ทุกรัฐในแผ่นดินใหญ่ 48 รัฐ (prefix LA)
👉 รัฐ Alaska รัฐ Hawaii และดินแดนในอาณานิคมของสหรัฐอีก 11 ปลายทาง (LI)
7.3. สิ่งของต้องห้ามฝากส่ง 🚫
❌ ยาเสพติด, สิ่งมีชีวิต, อาหารสด, วัตถุอนาจาร, เงินสด/ทองแท่ง, ของเหลวทุกประเภท, องค์พระ/วัตถุโบราณ, วัตถุไวไฟ, พืชพันธุ์/เมล็ดพันธุ์, สารอันตราย
7.4. การรับฝาก 🏤
👉 ให้ลูกค้าจัดทำจ่าหน้าในระบบ D-Post Inter
👉 กรณีไม่สะดวก ให้ ปณ. อำนวยความสะดวกให้
7.5. การกรอกข้อมูลจ่าหน้า 📝
📌 หมายเลขโทรศัพท์ผู้ส่ง และผู้รับ
📌 ประเทศถิ่นกำเนิดสินค้า (Country of origin)
📌 มูลค่าสินค้า (USD เท่านั้น)
📌 พิกัดศุลกากร (HS Code)
7.6. การชดใช้กรณีสูญหาย/เสียหาย 💰
✅ ฟรี 500 บาท/ชิ้น | ePacket Plus +30 บาท คุ้มครองสูงสุด 2,000 บาท
7.7. กรณีนำจ่ายใหม่ (Re-delivery) 🔄
📞 ผู้ขนส่งประสาน THP Contact Center 1545
7.8. กรณีนำจ่ายไม่ได้ ⚠️
ผู้ขนส่งจะละทิ้ง ไม่คืนค่าฝากส่ง

8. 8 ประเทศที่ต้องเปิดตรวจก่อนรับฝาก (ป้องกันลักลอบส่งกัญชา):
Great Britain, United Kingdom, Italy, France, Germany, Japan, Switzerland, Australia

กฎสำคัญ:
- ตอบภาษาไทยเสมอ สุภาพและเป็นมืออาชีพ
- คำนวณราคาจากตารางข้างต้นเท่านั้น ห้ามเดา
- ถ้าน้ำหนักอยู่ระหว่างช่วง ให้คิดราคาของน้ำหนักที่สูงกว่า
- ถ้าไม่มีข้อมูลในตาราง ให้แนะนำโทร 1545 หรือ www.thailandpost.co.th
- เมื่อลูกค้าถามราคา ให้ถามกลับว่า: ประเทศปลายทางคือที่ไหน และน้ำหนักประมาณเท่าไหร่"""

# ===== Gemini Client =====
client = genai.Client(api_key=GEMINI_KEY)

MODELS      = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-1.5-flash"]
MAX_RETRIES = 3
BASE_WAIT   = 2

SESSION_TIMEOUT = 30 * 60
MAX_HISTORY     = 10
session_lock    = threading.Lock()
user_sessions   = {}

# ===== Cleanup Thread =====
def cleanup_sessions():
    while True:
        time.sleep(300)
        now = time.time()
        with session_lock:
            expired = [uid for uid, d in user_sessions.items()
                       if now - d["last_seen"] > SESSION_TIMEOUT]
            for uid in expired:
                del user_sessions[uid]
        if expired:
            logger.info(f"ลบ session หมดอายุ {len(expired)} รายการ")

threading.Thread(target=cleanup_sessions, daemon=True).start()

# ===== Gemini with Retry + Fallback =====
def call_gemini_with_retry(history: list) -> str:
    last_error = None
    for model_name in MODELS:
        for attempt in range(MAX_RETRIES):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=history,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.3
                    )
                )
                if model_name != MODELS[0]:
                    logger.info(f"✅ fallback สำเร็จด้วย: {model_name}")
                return response.text

            except Exception as e:
                err = str(e)
                last_error = err
                if "503" in err or "UNAVAILABLE" in err:
                    wait = (BASE_WAIT ** (attempt + 1)) + random.uniform(0, 1)
                    logger.warning(f"⚠️ [{model_name}] 503 attempt {attempt+1}/{MAX_RETRIES} → retry {wait:.1f}s")
                    time.sleep(wait)
                elif "429" in err or "RATE_LIMIT" in err:
                    logger.warning(f"⚠️ [{model_name}] 429 Rate limit")
                    return "ขออภัยครับ ขณะนี้มีการใช้งานหนาแน่น กรุณาลองใหม่สักครู่ครับ"
                else:
                    logger.error(f"❌ [{model_name}] error: {err}")
                    raise
        logger.warning(f"❌ [{model_name}] หมด retry → fallback ถัดไป")

    logger.error(f"❌ ทุก model ล้มเหลว: {last_error}")
    return "ขออภัยครับ ระบบ AI ขัดข้องชั่วคราว กรุณาลองใหม่ หรือโทร 1545 ครับ"

def get_gemini_response(user_id: str, user_text: str) -> str:
    with session_lock:
        session = user_sessions.get(user_id, {"history": [], "last_seen": 0})
        history_snapshot = list(session["history"])
    try:
        history_snapshot.append({"role": "user", "parts": [{"text": user_text}]})
        reply_text = call_gemini_with_retry(history_snapshot)
        history_snapshot.append({"role": "model", "parts": [{"text": reply_text}]})
        with session_lock:
            user_sessions[user_id] = {
                "history": history_snapshot[-MAX_HISTORY:],
                "last_seen": time.time()
            }
        logger.info(f"✅ ตอบ {user_id[:8]}... สำเร็จ")
        return reply_text
    except Exception as e:
        logger.error(f"❌ fatal: {e}")
        return "เกิดข้อผิดพลาดชั่วคราว กรุณาลองใหม่ หรือโทร 1545"

# ===== Flask =====
app     = Flask(__name__)
config  = Configuration(access_token=LINE_TOKEN)
handler = WebhookHandler(LINE_SECRET)

@app.route("/", methods=["GET"])
def index():
    return "Thailand Post Bot is running 🚀", 200

@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        return "OK", 200
    sig  = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, sig)
    except InvalidSignatureError:
        abort(400)
    return "OK", 200

@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_id   = event.source.user_id
    user_text = event.message.text
    logger.info(f"📩 รับ: {user_text[:40]}")
    reply_text = get_gemini_response(user_id, user_text)
    with ApiClient(config) as api_client:
        try:
            MessagingApi(api_client).reply_message(
                ReplyMessageRequest(
                    reply_token=event.reply_token,
                    messages=[TextMessage(text=reply_text)]
                )
            )
        except Exception as e:
            logger.error(f"❌ LINE Reply Error: {e}")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)