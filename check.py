import os, json, re, requests
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# ===== แก้ตรงนี้: ใส่ URL จริงและราคาสูงสุดที่ยอมรับ =====
PRODUCTS = [
    {"store": "Sony Store", "model": "PS5 Slim Digital", "url": "https://store.sony.co.th/collections/console/products/playstation%C2%AE5-console-digital-e-chassis-cfi-2118-b01", "max_price": 19000},
    {"store": "Sony Store", "model": "PS5 Slim Disc",    "url": "https://store.sony.co.th/collections/console/products/ps5-console-e-disc-edition", "max_price": 21000},
    {"store": "Power Buy",  "model": "PS5 Slim Digital", "url": "https://www.powerbuy.co.th/th/product/SONY-PlayStation-5-PS5-Digital-Edition-Game-Console-825-GB-CFI-2118-B01-310042", "max_price": 19000},
    {"store": "Power Buy",  "model": "PS5 Slim Disc",    "url": "https://www.powerbuy.co.th/th/product/SONY-PlayStation-5-PS5-Ultra-HD-Blu-ray-Game-Console-1-TB-CFI-2118-A01-310040", "max_price": 21000},
    {"store": "Banana",     "model": "PS5 Slim Digital", "url": "https://www.bnn.in.th/th/p/gaming-gear/console/playstation-0/sony-playstation-5-slim-digital-edition-4948872415903_zgkkyq", "max_price": 19000},
    {"store": "Banana",     "model": "PS5 Slim Disc",    "url": "https://www.bnn.in.th/th/p/shop-by-brand-1/sony-playstation-5-slim-disc-edition-4948872415927_z966ng", "max_price": 21000},
    {"store": "HomePro",    "model": "PS5 Slim Digital", "url": "https://www.homepro.co.th/m/p/1306436?lang=th&utm_", "max_price": 19000},
    {"store": "HomePro",    "model": "PS5 Slim Disc",    "url": "https://www.homepro.co.th/m/p/1306437", "max_price": 21000},
    {"store": "JIB",        "model": "PS5 Slim Digital", "url": "https://www.jib.co.th/web/product/readProduct/81740/1652/GAME-CONSOLE--เครื่องเล่นเกม--SONY-PLAYSTATION-5-SLIM-E-CHASSIS---825GB-DIGITAL-EDITION-CFI-2118-B01", "max_price": 19000},
    {"store": "JIB",        "model": "PS5 Slim Disc",    "url": "https://www.jib.co.th/web/product/readProduct/82892/x", "max_price": 21000},
]

OUT_WORDS = ["สินค้าหมด", "หมดชั่วคราว", "out of stock", "เตือนเมื่อมีสินค้า", "sold out",]
BUY_WORDS = ["เพิ่มลงตะกร้า", "หยิบใส่ตะกร้า", "add to cart", "ซื้อเลย", "buy now", "ซื้อตอนนี้", "ใส่รถเข็น", "ซื้อสินค้า",]
# ===== หน้า collection ที่ต้องเฝ้า (สินค้าใหม่จะโผล่ที่นี่) =====
COLLECTIONS = [
    {"store": "Sony Store", "url": "https://store.sony.co.th/th/collections/console"},
]
PS5_PATTERN = re.compile(r"ps\s?5|playstation\s?®?\s?5|เพลย์สเตชั่น\s?5", re.I)

def notify(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": text},
        timeout=20,
    )
    print("telegram:", r.status_code)


def parse_prices(text):
    found = re.findall(r"(\d{1,3}(?:,\d{3})+|\d{4,6})", text)
    nums = [int(x.replace(",", "")) for x in found]
    return [n for n in nums if 8000 <= n <= 30000]


def check(page, item):
    page.goto(item["url"], wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    body = page.inner_text("body").lower()
    has_buy = any(w in body for w in BUY_WORDS)
    has_out = any(w in body for w in OUT_WORDS)
    prices = parse_prices(body)
    return (has_buy and not has_out), (min(prices) if prices else None)

def scan_collection(page, col):
    """คืนค่า dict {url สินค้า: {"title":..., "in_stock":...}} หรือ None ถ้าโหลดไม่ได้"""
    page.goto(col["url"], wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    for _ in range(6):                      # เลื่อนลงให้สินค้าโหลดครบ
        page.mouse.wheel(0, 4000)
        page.wait_for_timeout(1200)
    links = page.eval_on_selector_all(
        "a[href*='/products/']",
        """els => els.map(a => {
            let card = a.closest('li, article, div') || a;
            return {href: a.href.split('?')[0],
                    text: (a.innerText || '').trim(),
                    card: (card.innerText || '').trim()};
        })""")
    found = {}
    for l in links:
        title = l["text"] or l["card"][:80]
        blob = (l["card"] + " " + l["text"] + " " + l["href"])
        if not PS5_PATTERN.search(blob):
            continue
        low = l["card"].lower()
        sold_out = any(w in low for w in OUT_WORDS)
        entry = found.setdefault(l["href"], {"title": title[:80].replace("\n", " "), "in_stock": False})
        entry["in_stock"] = entry["in_stock"] or (not sold_out)
    return found

def main():
    state = json.load(open("state.json")) if os.path.exists("state.json") else {}
    summary = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(locale="th-TH", user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"))
        ctx.route("**/*", lambda route: route.abort()
                  if route.request.resource_type in ("image", "media", "font")
                  else route.continue_())
        page = ctx.new_page()
        for item in PRODUCTS:
            if item["url"].startswith("ใส่"):
                continue
            key = f'{item["store"]}|{item["model"]}'
            try:
                in_stock, price = check(page, item)
            except Exception as e:
                print("ERROR", key, e)
                summary.append(f"⚠️ {key}: เช็คไม่ได้")
                continue
            was = state.get(key, False)
            ok_price = price is None or price <= item["max_price"]
            if in_stock and not was and ok_price:
                price_text = f"{price:,} บาท" if price else "ตรวจราคาเองในหน้าเว็บ"
                notify(f'🎮 พบสินค้าที่น่าจะสั่งซื้อได้!\n'
                       f'ร้าน: {item["store"]}\nรุ่น: {item["model"]}\n'
                       f'ราคา: {price_text}\nลิงก์: {item["url"]}')
            state[key] = in_stock
            summary.append(f'{"✅" if in_stock else "❌"} {key}'
                           + (f" ({price:,})" if price else ""))
        for col in COLLECTIONS:
            ckey = f'COL|{col["url"]}'
            try:
                found = scan_collection(page, col)
            except Exception as e:
                print("ERROR collection", col["url"], e)
                summary.append(f'⚠️ {col["store"]} collection: เช็คไม่ได้')
                continue
            seen = state.get(ckey, {})
            for href, info in found.items():
                old = seen.get(href)
                if old is None:
                    notify(f'🆕 พบสินค้า PS5 ใหม่ในหน้า {col["store"]}!\n'
                           f'ชื่อ: {info["title"]}\n'
                           f'สถานะ: {"น่าจะพร้อมซื้อ" if info["in_stock"] else "ขึ้นหน้าแล้วแต่ยังไม่พร้อมซื้อ/หมด"}\n'
                           f'ลิงก์: {href}')
                elif info["in_stock"] and not old.get("in_stock"):
                    notify(f'🎮 {col["store"]}: สินค้าพร้อมซื้อแล้ว!\n'
                           f'ชื่อ: {info["title"]}\nลิงก์: {href}')
                seen[href] = info
            state[ckey] = seen
            summary.append(f'🔎 {col["store"]} collection: พบ PS5 {len(found)} รายการ')            
        browser.close()

    # สรุปสถานะวันละครั้ง ในรอบแรกของวันใหม่ (หลังเที่ยงคืนเวลาไทย)
    th_now = datetime.now(timezone(timedelta(hours=7)))
    today = th_now.strftime("%Y-%m-%d")
    if state.get("_last_summary") != today and summary:
        notify("📋 สรุปสถานะ PS5 ประจำวัน\n" + "\n".join(summary))
        state["_last_summary"] = today

    json.dump(state, open("state.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
