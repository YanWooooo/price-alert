"""
整点价位提醒：TQQQ + 布伦特原油(BZ)
每5分钟检查一次，价格跨越整数关口时通过QQ邮箱发送提醒。

使用方式：
  python price_alert.py

环境变量（在 GitHub Actions Secrets 中配置）：
  QQ_SMTP_USER: QQ邮箱地址（如 920780502@qq.com）
  QQ_SMTP_PASS: QQ邮箱 SMTP 授权码（非密码）
  ALERT_TO:     接收提醒的邮箱（默认同 QQ_SMTP_USER）
"""

import os
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
import math

try:
    import yfinance as yf
except ImportError:
    import subprocess
    import sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "yfinance"])
    import yfinance as yf

# ---------- 配置 ----------
SYMBOLS = {
    "TQQQ": "TQQQ",
    "布伦特原油": "BZ=F",
}

STATE_FILE = os.path.join(os.path.dirname(__file__), "state.json")

SMTP_SERVER = "smtp.qq.com"
SMTP_PORT = 465

# ---------- 函数 ----------

def load_state():
    """加载上次整点位记录"""
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    """保存整点位记录"""
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def get_prices():
    """获取 TQQQ 和布伦特原油实时价"""
    results = {}
    all_symbols = list(SYMBOLS.values())
    tickers = yf.Tickers(" ".join(all_symbols))

    current_time = datetime.now()

    for name, code in SYMBOLS.items():
        try:
            ticker = tickers.tickers[code]
            # 获取最近一次交易价格
            info = ticker.fast_info
            price = info.get("lastPrice") or info.get("regularMarketPrice") or info.get("previousClose")
            if price is None:
                # fallback: 用 history
                hist = ticker.history(period="1d", interval="1m")
                if not hist.empty:
                    price = float(hist["Close"].iloc[-1])
            if price:
                results[name] = {
                    "price": round(float(price), 2),
                    "code": code,
                    "time": current_time.strftime("%Y-%m-%d %H:%M"),
                }
        except Exception as e:
            print(f"[ERROR] 获取 {name} ({code}) 失败: {e}")

    return results


def get_whole_number(price):
    """取整（向下取整，TQQQ价位用整数，BZ也用整数）"""
    return int(math.floor(price))


def send_email(subject, body):
    """通过QQ邮箱SMTP发送提醒"""
    user = os.environ.get("QQ_SMTP_USER")
    password = os.environ.get("QQ_SMTP_PASS")
    to_addr = os.environ.get("ALERT_TO", user)

    if not user or not password:
        print("[SKIP] QQ邮箱未配置，跳过发送")
        return False

    msg = MIMEMultipart()
    msg["From"] = user
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain", "utf-8"))

    try:
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT) as server:
            server.login(user, password)
            server.sendmail(user, [to_addr], msg.as_string())
        print(f"[OK] 邮件已发送 → {to_addr}")
        return True
    except Exception as e:
        print(f"[ERROR] 邮件发送失败: {e}")
        return False


def build_alert_body(alerts):
    """构建提醒邮件正文"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"⏰ 整点价位提醒 — {now}", "-" * 30]
    for a in alerts:
        direction = "上破" if a["price"] > a["old_whole"] else "下破"
        lines.append(f"{a['name']}({a['code']}): {direction} ${a['whole']}，现价 ${a['price']}")
    return "\n".join(lines)


# ---------- 主逻辑 ----------

def main():
    state = load_state()
    prices = get_prices()
    alerts = []

    for name, data in prices.items():
        price = data["price"]
        current_whole = get_whole_number(price)
        last_whole = state.get(name)

        # 首次运行：只记录，不报警
        if last_whole is None:
            state[name] = current_whole
            print(f"[INIT] {name}: ${price}，初始整点位 = {current_whole}")
            continue

        # 跨越整点
        if current_whole != last_whole:
            alerts.append({
                "name": name,
                "code": data["code"],
                "price": price,
                "whole": current_whole,
                "old_whole": last_whole,
            })
            state[name] = current_whole
            print(f"[ALERT] {name}: ${price}，{last_whole} → {current_whole}")
        else:
            print(f"[OK] {name}: ${price}，仍在 {current_whole} 区间")

    if alerts:
        subject = f"📊 整点提醒: {' / '.join(f'{a[\"name\"]}${a[\"whole\"]}' for a in alerts)}"
        body = build_alert_body(alerts)
        send_email(subject, body)

    save_state(state)


if __name__ == "__main__":
    main()
