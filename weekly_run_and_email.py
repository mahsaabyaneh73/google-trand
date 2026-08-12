#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
اجرای هفتگی + ارسال ایمیل خودکار
-----------------------------------
این اسکریپت trends_to_excel.py را اجرا می‌کند و فایل اکسل نتیجه را
به‌عنوان پیوست ایمیل می‌فرستد. آن را با cron هر هفته اجرا کنید (راهنما در README.md).

قبل از استفاده، تنظیمات زیر را با اطلاعات خودتان پر کنید (یا به‌صورت
متغیر محیطی ENV ست کنید که امن‌تر است).
"""

import os
import smtplib
import subprocess
import sys
from datetime import datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# ---------- تنظیمات (ترجیحاً از متغیرهای محیطی بخوانید) ----------
KEYWORDS = os.environ.get("TRENDS_KEYWORDS", "هوش مصنوعی,بیت‌کوین,طلا")
GEO = os.environ.get("TRENDS_GEO", "IR")
TIMEFRAME = os.environ.get("TRENDS_TIMEFRAME", "today 3-m")

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "your_email@gmail.com")
SMTP_PASS = os.environ.get("SMTP_PASS", "your_app_password")  # از App Password استفاده کنید، نه پسورد اصلی
EMAIL_TO = os.environ.get("EMAIL_TO", "recipient@example.com")
# -------------------------------------------------------------


def run_trends_script():
    today = datetime.now().strftime("%Y-%m-%d")
    output_path = f"google_trends_report_{today}.xlsx"
    cmd = [
        sys.executable,
        os.path.join(os.path.dirname(__file__), "trends_to_excel.py"),
        "--keywords", KEYWORDS,
        "--geo", GEO,
        "--timeframe", TIMEFRAME,
        "--output", output_path,
    ]
    print("در حال اجرا:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    return output_path


def send_email(attachment_path):
    msg = MIMEMultipart()
    msg["From"] = SMTP_USER
    msg["To"] = EMAIL_TO
    msg["Subject"] = f"گزارش هفتگی گوگل ترندز - {datetime.now().strftime('%Y-%m-%d')}"
    msg.attach(MIMEText("گزارش هفتگی گوگل ترندز پیوست شده است.", "plain", "utf-8"))

    with open(attachment_path, "rb") as f:
        part = MIMEApplication(f.read(), Name=os.path.basename(attachment_path))
    part["Content-Disposition"] = f'attachment; filename="{os.path.basename(attachment_path)}"'
    msg.attach(part)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        server.send_message(msg)

    print(f"ایمیل با موفقیت به {EMAIL_TO} ارسال شد.")


if __name__ == "__main__":
    path = run_trends_script()
    send_email(path)
