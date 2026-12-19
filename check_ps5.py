import os, json, re, requests
from playwright.sync_api import sync_playwright

TELEGRAM_TOKEN = os.environ["9059544302:AAGBae2Dg0ilRAYCNjPrpJs91QYG4I65tsA"]
CHAT_ID = os.environ["7338949737"]

PRODUCTS = [
    {"store": "Sony Store", "model": "PS5 Slim Disc",    "url": "https://store.sony.co.th/th/products/ps5-console-e-disc-edition?utm_source=chatgpt.com", "max_price": 21000},
    {"store": "Power Buy",  "model": "PS5 Slim Digital", "url": "https://www.powerbuy.co.th/th/product/SONY-PlayStation-5-PS5-Digital-Edition-Game-Console-825-GB-CFI-2118-B01-310042?utm_source=chatgpt.com", "max_price": 19000},
    {"store": "Power Buy",  "model": "PS5 Slim Disc",    "url": "https://www.powerbuy.co.th/th/product/SONY-PlayStation-5-PS5-Ultra-HD-Blu-ray-Game-Console-1-TB-CFI-2118-A01-310040?utm_source=chatgpt.com", "max_price": 21000},
    {"store": "Banana",     "model": "PS5 Slim Digital", "url": "https://www.bnn.in.th/th/p/gaming-gear/console/playstation-0/sony-playstation-5-slim-digital-edition-4948872415903_zgkkyq?utm_source=chatgpt.com", "max_price": 19000},
    {"store": "Banana",     "model": "PS5 Slim Disc",    "url": "https://www.bnn.in.th/th/p/shop-by-brand-1/sony-playstation-5-slim-disc-edition-4948872415927_z966ng?utm_source=chatgpt.com", "max_price": 21000},
    {"store": "HomePro",    "model": "PS5 Slim Digital", "url": "https://www.homepro.co.th/m/p/1306436?lang=th&utm_source=chatgpt.com", "max_price": 19000},
    {"store": "HomePro",    "model": "PS5 Slim Disc",    "url": "https://www.homepro.co.th/m/p/1306437?utm_source=chatgpt.com", "max_price": 21000},
    {"store": "JIB",        "model": "PS5 Slim Digital", "url": "https://www.jib.co.th/web/product/readProduct/81740/1652/GAME-CONSOLE--เครื่องเล่นเกม--SONY-PLAYSTATION-5-SLIM-E-CHASSIS---825GB-DIGITAL-EDITION-CFI-2118-B01?utm_source=chatgpt.com", "max_price": 19000},
    {"store": "JIB",        "model": "PS5 Slim Disc",    "url": "https://www.jib.co.th/web/product/readProduct/82892/x?utm_source=chatgpt.com", "max_price": 21000},
]

OUT_WORDS = ["สินค้าหมด", "หมดชั่วคราว", "out of stock", "แจ้งเตือนเมื่อมีสินค้า", "sold out"]
BUY_WORDS = ["เพิ่มลงตะกร้า", "หยิบใส่ตะกร้า", "add to cart", "ซื้อเลย", "buy now"]

def notify(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": False},
        timeout=20,
    )
    print("telegram:", r.status_code)

def parse_prices(text):
    found = re.findall(r"(\d{1,3}(?:,\d{3})+|\d{4,6})", text)
    nums = [int(x.replace(",", "")) for x in found]
    return [n for n in nums if 8000 <= n <= 30000]

def check(page, item):
    page.goto(item["url"], wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(3000)
    body = page.inner_text("body").lower()
    has_buy = any(w in body for w in BUY_WORDS)
    has_out = any(w in body for w in OUT_WORDS)
    prices = parse_prices(body)
    return (has_buy and not has_out), (min(prices) if prices else None)

def main():
    state = json.load(open("state.json")) if os.path.exists("state.json") else {}
    summary = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(locale="th-TH", user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"))
        page = ctx.new_page()
        for item in PRODUCTS:
            if item["url"].startswith("ใส่"):
                continue
            key = f'{item["store"]}|{item["model"]}'
            try:
                in_stock, price = check(page, item)
            except Exception as e:
                print("ERROR", key, e)
                summary.append(f'⚠️ {key}: เช็คไม่ได้')
                continue
            was = state.get(key, False)
            ok_price = price is None or price <= item["max_price"]
            if in_stock and not was and ok_price:
                notify(f'🎮 พบสินค้าที่น่าจะสั่งซื้อได้!\n'
                       f'ร้าน: {item["store"]}\nรุ่น: {item["model"]}\n'
                       f'ราคา: {f"{price:,} บาท" if price else "ตรวจราคาเองในหน้าเว็บ"}\n'
                       f'ลิงก์: {item["url"]}')
            state[key] = in_stock
            summary.append(f'{"✅" if in_stock else "❌"} {key}'
                           + (f' ({price:,})' if price else ''))
        browser.close()
    json.dump(state, open("state.json", "w"), ensure_ascii=False, indent=1)

    from datetime import datetime, timezone
    if datetime.now(timezone.utc).hour in (21, 22) and summary:
        notify("📋 สรุปสถานะ PS5 รอบเช้า\n" + "\n".join(summary))

if __name__ == "__main__":
    main()
