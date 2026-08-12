#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ابزار استخراج داده‌های گوگل ترندز و خروجی اکسل
-------------------------------------------------
استفاده:
    python3 trends_to_excel.py --keywords "کلمه۱,کلمه۲,کلمه۳" --geo IR --timeframe "today 3-m"

پارامترها:
    --keywords    الزامی. لیست کلمات کلیدی جدا شده با کاما (هر تعداد؛ خودکار به گروه‌های ۵تایی تقسیم می‌شود)
    --geo         اختیاری. کد کشور مثل IR, US, "" برای جهانی (پیش‌فرض: "" یعنی جهانی)
    --timeframe   اختیاری. بازه زمانی گوگل ترندز (پیش‌فرض: "today 3-m")
                  نمونه‌ها: "now 7-d" | "today 1-m" | "today 3-m" | "today 12-m" | "2024-01-01 2024-06-01"
    --output      اختیاری. مسیر فایل خروجی (پیش‌فرض: خودکار با تاریخ امروز ساخته می‌شود)

خروجی: یک فایل اکسل با شیت‌های:
    - Interest Over Time      : روند امتیاز جستجو در طول زمان برای همه کلمات
    - Interest By Region      : میزان علاقه/جستجو به تفکیک منطقه/کشور
    - Related_<کلمه>          : جستجوهای مرتبط (پرطرفدار + رو به رشد) برای هر کلمه
"""

import argparse
import sys
import time
from datetime import datetime

import pandas as pd

try:
    from pytrends.request import TrendReq
except ImportError:
    print("کتابخانه pytrends نصب نیست. دستور زیر را اجرا کنید:")
    print("    pip install pytrends --break-system-packages")
    sys.exit(1)


def chunk_list(lst, size):
    """تقسیم لیست به گروه‌های n تایی (گوگل ترندز حداکثر ۵ کلمه در هر درخواست قبول می‌کند)"""
    for i in range(0, len(lst), size):
        yield lst[i:i + size]


def build_pytrends_client(retries=3, backoff=0.5):
    return TrendReq(
        hl="fa-IR",
        tz=210,
        retries=retries,
        backoff_factor=backoff,
        requests_args={"headers": {"User-Agent": "Mozilla/5.0"}},
    )


def fetch_all(keywords, geo, timeframe, sleep_between=1.5):
    """
    برای هر گروه ۵تایی از کلمات، سه نوع داده می‌گیرد:
    interest_over_time, interest_by_region, related (topics + queries)
    و همه را با هم ادغام می‌کند.
    """
    pytrends = build_pytrends_client()

    all_iot = []          # interest over time (لیستی از DataFrame ها برای ادغام)
    all_ibr = {}          # interest by region -> keyword: Series
    related_data = {}     # keyword -> {"top_queries":df, "rising_queries":df, "top_topics":df, "rising_topics":df}

    groups = list(chunk_list(keywords, 5))
    for gi, group in enumerate(groups, start=1):
        print(f"[{gi}/{len(groups)}] در حال دریافت داده برای: {group}")
        try:
            pytrends.build_payload(group, cat=0, timeframe=timeframe, geo=geo, gprop="")
        except Exception as e:
            print(f"  خطا در ساخت درخواست برای {group}: {e}")
            continue

        # --- Interest over time ---
        try:
            iot = pytrends.interest_over_time()
            if not iot.empty:
                if "isPartial" in iot.columns:
                    iot = iot.drop(columns=["isPartial"])
                all_iot.append(iot)
        except Exception as e:
            print(f"  خطا در interest_over_time برای {group}: {e}")

        time.sleep(sleep_between)

        # --- Interest by region ---
        try:
            ibr = pytrends.interest_by_region(resolution="COUNTRY", inc_low_vol=True, inc_geo_code=False)
            for kw in group:
                if kw in ibr.columns:
                    all_ibr[kw] = ibr[kw]
        except Exception as e:
            print(f"  خطا در interest_by_region برای {group}: {e}")

        time.sleep(sleep_between)

        # --- Related topics & queries ---
        try:
            rt = pytrends.related_topics()
            rq = pytrends.related_queries()
            for kw in group:
                entry = {"top_queries": None, "rising_queries": None, "top_topics": None, "rising_topics": None}
                if kw in rq and rq[kw] is not None:
                    entry["top_queries"] = rq[kw].get("top")
                    entry["rising_queries"] = rq[kw].get("rising")
                if kw in rt and rt[kw] is not None:
                    entry["top_topics"] = rt[kw].get("top")
                    entry["rising_topics"] = rt[kw].get("rising")
                related_data[kw] = entry
        except Exception as e:
            print(f"  خطا در related topics/queries برای {group}: {e}")

        time.sleep(sleep_between)

    # ادغام همه‌ی interest_over_time ها (ممکن است چند گروه با ایندکس تاریخ مشترک باشند)
    if all_iot:
        merged_iot = pd.concat(all_iot, axis=1)
        merged_iot = merged_iot.loc[:, ~merged_iot.columns.duplicated()]
    else:
        merged_iot = pd.DataFrame()

    if all_ibr:
        merged_ibr = pd.DataFrame(all_ibr)
        merged_ibr.index.name = "Region"
    else:
        merged_ibr = pd.DataFrame()

    return merged_iot, merged_ibr, related_data


def safe_sheet_name(name, prefix="Related_", used_names=None):
    """اکسل نام شیت را حداکثر ۳۱ کاراکتر قبول می‌کند و کاراکترهای خاص ممنوع‌اند"""
    if used_names is None:
        used_names = set()
    bad_chars = ["\\", "/", "*", "?", ":", "[", "]"]
    clean = name
    for ch in bad_chars:
        clean = clean.replace(ch, "")
    full = f"{prefix}{clean}"[:31]
    base = full
    counter = 1
    while full in used_names:
        suffix = f"_{counter}"
        full = base[: 31 - len(suffix)] + suffix
        counter += 1
    used_names.add(full)
    return full


def write_excel(iot_df, ibr_df, related_data, output_path):
    used_sheet_names = set()
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        # شیت روند زمانی
        if not iot_df.empty:
            iot_df.to_excel(writer, sheet_name="Interest Over Time")
        else:
            pd.DataFrame({"note": ["داده‌ای برای روند زمانی یافت نشد"]}).to_excel(
                writer, sheet_name="Interest Over Time", index=False
            )
        used_sheet_names.add("Interest Over Time")

        # شیت مناطق
        if not ibr_df.empty:
            ibr_df.to_excel(writer, sheet_name="Interest By Region")
        else:
            pd.DataFrame({"note": ["داده‌ای برای مناطق یافت نشد"]}).to_excel(
                writer, sheet_name="Interest By Region", index=False
            )
        used_sheet_names.add("Interest By Region")

        # شیت‌های مرتبط برای هر کلمه
        for kw, entry in related_data.items():
            sheet_name = safe_sheet_name(kw, prefix="Rel_", used_names=used_sheet_names)
            frames = []
            for label, key in [
                ("جستجوهای پرطرفدار مرتبط", "top_queries"),
                ("جستجوهای رو به رشد مرتبط", "rising_queries"),
                ("موضوعات پرطرفدار مرتبط", "top_topics"),
                ("موضوعات رو به رشد مرتبط", "rising_topics"),
            ]:
                df = entry.get(key)
                if df is not None and not df.empty:
                    header = pd.DataFrame({df.columns[0]: [f"--- {label} ---"]})
                    frames.append(header)
                    frames.append(df)

            if frames:
                combined = pd.concat(frames, ignore_index=True, sort=False)
                combined.to_excel(writer, sheet_name=sheet_name, index=False)
            else:
                pd.DataFrame({"note": [f"داده مرتبطی برای «{kw}» یافت نشد"]}).to_excel(
                    writer, sheet_name=sheet_name, index=False
                )

    print(f"\nفایل اکسل ساخته شد: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="استخراج داده‌های گوگل ترندز و ساخت فایل اکسل")
    parser.add_argument("--keywords", required=True, help="کلمات کلیدی جدا شده با کاما، مثال: هوش مصنوعی,بیت‌کوین")
    parser.add_argument("--geo", default="", help="کد کشور مثل IR یا US (خالی = جهانی)")
    parser.add_argument("--timeframe", default="today 3-m", help='بازه زمانی، مثال: "now 7-d", "today 3-m", "today 12-m"')
    parser.add_argument("--output", default=None, help="مسیر فایل خروجی اکسل")
    args = parser.parse_args()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    if not keywords:
        print("حداقل یک کلمه کلیدی باید بدهید.")
        sys.exit(1)

    if args.output:
        output_path = args.output
    else:
        today = datetime.now().strftime("%Y-%m-%d")
        output_path = f"google_trends_report_{today}.xlsx"

    print(f"کلمات کلیدی: {keywords}")
    print(f"منطقه: {args.geo or 'جهانی'} | بازه زمانی: {args.timeframe}")

    iot_df, ibr_df, related_data = fetch_all(keywords, args.geo, args.timeframe)
    write_excel(iot_df, ibr_df, related_data, output_path)


if __name__ == "__main__":
    main()
