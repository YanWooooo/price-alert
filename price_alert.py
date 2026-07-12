"""
整点价位提醒：TQQQ + 布伦特原油
数据由 curl 从 Yahoo Finance API 拉取，Python 只做点位判断和邮件发送。

使用方式（GitHub Actions）：
  python price_alert.py --tqqq=85.23 --bz=71.45
  python price_alert.py --init   # 仅初始化 state，不报警

环境变量：
  QQ_SMTP_USER: QQ邮箱地址
  QQ_SMTP_PASS: QQ邮箱 SMTP 授权码
  ALERT_TO:     接收提醒的邮箱（默认同 QQ_SMTP_USER）
"""

import os
import sys
import json
import smtplib
import argparse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
import math

# ---------- 配置 ----------

SYMBOLS = {
    "TQQQ":      ("TQQQ",      "--tqqq"),
    "布伦特原油": ("BZ=F",      "--bz"),
}

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")

SMTP_SERVER = "smtp.qq.com"
SMTP_PORT = 465


# ---------- 工具函数 ----------

def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def get_whole_number(price):
    return int(math.floor(price))


def build_alert_body(alerts):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"📊 整点价位提醒 — {now}",
        "─" * 42,
    ]
    for a in alerts:
        direction = "📈 上破" if a["price"] > a["old_whole"] else "📉 下破"
        lines.append(f"")
        lines.append(f"  【{a['name']}】{direction} ${a['whole']}")
        lines.append(f"  从 ${a['old_whole']} → ${a['whole']}，现价 ${a['price']:.2f}")
        lines.append(f"")
    lines.append("─" * 42)
    lines.append("下次检查: 约5分钟后")
    return "\n".join(lines)


def send_email(subject, body):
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


# ---------- 主逻辑 ----------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tqqq", type=float, help="TQQQ 当前价格")
    parser.add_argument("--bz", type=float, help="布伦特原油当前价格")
    parser.add_argument("--init", action="store_true", help="初始化模式：只写入 state，不报警")
    args = parser.parse_args()

    prices = {}
    if args.tqqq is not None:
        prices["TQQQ"] = args.tqqq
    if args.bz is not None:
        prices["布伦特原油"] = args.bz

    if not prices:
        print("[ERROR] 未提供任何价格，请使用 --tqqq=X.XX --bz=X.XX")
        sys.exit(1)

    state = load_state()

    # --init 模式：写入初始状态，不发邮件
    if args.init:
        for name, price in prices.items():
            state[name] = get_whole_number(price)
            print(f"[INIT] {name}: ${price}，初始点位 = {state[name]}")
        save_state(state)
        print("[OK] 初始化完成")
        return

    # 正常模式：检测跨越整点
    alerts = []
    for name, price in prices.items():
        current_whole = get_whole_number(price)
        last_whole = state.get(name)

        if last_whole is None:
            state[name] = current_whole
            print(f"[INIT] {name}: ${price}，初始点位 = {current_whole}")
            continue

        if current_whole != last_whole:
            alerts.append({
                "name": name,
                "code": SYMBOLS[name][0],
                "price": price,
                "whole": current_whole,
                "old_whole": last_whole,
            })
            state[name] = current_whole
            print(f"[ALERT] {name}: ${price}，{last_whole} → {current_whole}")
        else:
            print(f"[OK] {name}: ${price}，仍在 {current_whole} 区间")

    if alerts:
        subject_parts = []
        for a in alerts:
            direction = "↑" if a["price"] > a["old_whole"] else "↓"
            subject_parts.append(f"{a['name']}{direction}${a['whole']}")
        subject = f"📊 触发: {' | '.join(subject_parts)}"
        body = build_alert_body(alerts)
        send_email(subject, body)

    save_state(state)


if __name__ == "__main__":
    main()
