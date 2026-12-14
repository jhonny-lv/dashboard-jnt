"""
Screenshot halaman "每日概览 / Daily Overview" dashboard, lalu kirim ke grup Feishu lewat bot aplikasi.

Yang dikirim ke grup:
  1. Teks: judul + jam + link dashboard
  2. Gambar (preview cepat di chat)
  3. File PNG asli resolusi HD (tidak dikompres Feishu, tajam saat di-zoom)

Mode (env MODE):
  send        -> ambil screenshot dan kirim ke grup (default)
  list-chats  -> tampilkan daftar grup tempat bot berada (untuk cari CHAT_ID)

Env:
  FEISHU_APP_ID, FEISHU_APP_SECRET   wajib
  FEISHU_CHAT_ID                     wajib untuk mode send (boleh banyak, pisah koma)
  DASHBOARD_URL                      opsional, default dashboard GitHub Pages
  LANG_DASH                          opsional: zh / id / en (default zh = 中文)
  THEME                              opsional: light / dark (default light)
  SCALE                              opsional: ketajaman gambar, default 3 (HD)
  TUNGGU_SAMPAI                      opsional, "HH:MM" WIB: tunggu sampai jam ini sebelum screenshot
"""

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

API = "https://open.feishu.cn/open-apis"
WIB = timezone(timedelta(hours=7))

APP_ID = os.environ.get("FEISHU_APP_ID", "").strip()
APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "").strip()
CHAT_IDS = [c.strip() for c in os.environ.get("FEISHU_CHAT_ID", "").split(",") if c.strip()]
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "").strip() or "https://jhonny-lv.github.io/dashboard-jnt/"
LANG_DASH = (os.environ.get("LANG_DASH", "") or "zh").strip()
THEME = (os.environ.get("THEME", "") or "light").strip()
SCALE = float(os.environ.get("SCALE", "") or 3)
TUNGGU_SAMPAI = os.environ.get("TUNGGU_SAMPAI", "").strip()
MODE = (os.environ.get("MODE", "") or "send").strip()

TAB_DAILY_OVERVIEW = 9  # tombol menu "Daily Overview / 每日概览"
BATAS_GAMBAR_MB = 10    # batas Feishu untuk gambar
BATAS_FILE_MB = 30      # batas Feishu untuk file


def stop(msg):
    print(f"GAGAL: {msg}")
    sys.exit(1)


def cek_respon(r, langkah):
    try:
        data = r.json()
    except ValueError:
        stop(f"{langkah}: respon bukan JSON (HTTP {r.status_code}): {r.text[:300]}")
    if data.get("code") != 0:
        stop(f"{langkah}: code={data.get('code')} msg={data.get('msg')}")
    return data


# ---------------- Feishu ----------------

def ambil_token():
    if not APP_ID or not APP_SECRET:
        stop("FEISHU_APP_ID / FEISHU_APP_SECRET belum diisi di GitHub Secrets.")
    r = requests.post(
        f"{API}/auth/v3/tenant_access_token/internal",
        json={"app_id": APP_ID, "app_secret": APP_SECRET},
        timeout=30,
    )
    return cek_respon(r, "Ambil token")["tenant_access_token"]


def daftar_grup(token):
    print("Grup tempat bot berada:")
    page_token, total = "", 0
    while True:
        params = {"page_size": 100}
        if page_token:
            params["page_token"] = page_token
        r = requests.get(f"{API}/im/v1/chats", headers={"Authorization": f"Bearer {token}"},
                         params=params, timeout=30)
        data = cek_respon(r, "Ambil daftar grup")["data"]
        for g in data.get("items", []):
            total += 1
            print(f"  - {g.get('name')}  ->  CHAT_ID: {g.get('chat_id')}")
        if not data.get("has_more"):
            break
        page_token = data.get("page_token", "")
    if total == 0:
        print("  (kosong) Bot belum dimasukkan ke grup mana pun.")


def upload_gambar(token, path):
    with open(path, "rb") as f:
        r = requests.post(f"{API}/im/v1/images", headers={"Authorization": f"Bearer {token}"},
                          data={"image_type": "message"},
                          files={"image": (os.path.basename(path), f, "image/png")}, timeout=120)
    return cek_respon(r, "Upload gambar")["data"]["image_key"]


def upload_file(token, path):
    with open(path, "rb") as f:
        r = requests.post(f"{API}/im/v1/files", headers={"Authorization": f"Bearer {token}"},
                          data={"file_type": "stream", "file_name": os.path.basename(path)},
                          files={"file": (os.path.basename(path), f, "image/png")}, timeout=120)
    return cek_respon(r, "Upload file HD")["data"]["file_key"]


def kirim(token, chat_id, msg_type, content):
    r = requests.post(f"{API}/im/v1/messages", headers={"Authorization": f"Bearer {token}"},
                      params={"receive_id_type": "chat_id"},
                      json={"receive_id": chat_id, "msg_type": msg_type, "content": json.dumps(content)},
                      timeout=30)
    cek_respon(r, f"Kirim {msg_type} ke {chat_id}")


# ---------------- Screenshot ----------------

def tunggu_jam():
    """Workflow dijadwalkan sedikit lebih awal; di sini ditunggu sampai jam tepat."""
    if not TUNGGU_SAMPAI:
        return
    jam, menit = (int(x) for x in TUNGGU_SAMPAI.split(":"))
    sekarang = datetime.now(WIB)
    target = sekarang.replace(hour=jam, minute=menit, second=0, microsecond=0)
    detik = (target - sekarang).total_seconds()
    if 0 < detik <= 45 * 60:
        print(f"Menunggu sampai {TUNGGU_SAMPAI} WIB ({int(detik)} detik)...")
        time.sleep(detik)


def ambil_screenshot(path):
    from playwright.sync_api import sync_playwright

    print(f"Membuka {DASHBOARD_URL} (bahasa={LANG_DASH}, tema={THEME}, skala={SCALE}x)")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(
            viewport={"width": 1920, "height": 1600},  # cukup tinggi supaya halaman tidak diperkecil
            device_scale_factor=SCALE,                 # 3x = gambar HD, tajam saat di-zoom
            timezone_id="Asia/Jakarta",
            locale="zh-CN",
        )
        # Set bahasa & tema seperti pilihan di dashboard, sebelum halaman dibuka
        page.add_init_script(
            f"try{{localStorage.setItem('lang','{LANG_DASH}');localStorage.setItem('theme','{THEME}')}}catch(e){{}}"
        )
        page.goto(DASHBOARD_URL, wait_until="networkidle", timeout=120_000)

        # Buka menu Daily Overview / 每日概览
        page.click(f'#nav button[data-i="{TAB_DAILY_OVERVIEW}"]')

        # Tunggu data live dari Google Sheets selesai dimuat (tanda: jam "更新于 hh:mm:ss" muncul)
        try:
            page.wait_for_function(
                "/\\d\\d:\\d\\d/.test(document.getElementById('live').textContent)", timeout=90_000
            )
        except Exception:
            stop("Data dashboard tidak termuat dalam 90 detik (cek link Google Sheets).")

        page.wait_for_timeout(4000)  # tunggu animasi angka & grafik selesai
        # Potong dari atas area utama sampai bawah kartu terakhir (tanpa menu kiri & ruang kosong)
        m = page.locator("main").bounding_box()
        isi = page.locator(f"#p{TAB_DAILY_OVERVIEW}").bounding_box()
        tinggi = isi["y"] + isi["height"] - m["y"] + 24
        page.screenshot(path=path, animations="disabled",
                        clip={"x": m["x"], "y": m["y"], "width": m["width"], "height": tinggi})
        browser.close()

    mb = os.path.getsize(path) / 1024 / 1024
    print(f"Screenshot tersimpan: {path} ({mb:.1f} MB)")
    return mb


# ---------------- Utama ----------------

def main():
    if MODE == "list-chats":
        daftar_grup(ambil_token())
        return

    if not CHAT_IDS:
        stop("FEISHU_CHAT_ID belum diisi. Jalankan mode list-chats dulu untuk mencarinya.")

    tunggu_jam()
    waktu = datetime.now(WIB)
    path = f"Daily_Overview_{waktu.strftime('%Y-%m-%d_%H%M')}.png"
    mb = ambil_screenshot(path)
    if mb > BATAS_FILE_MB:
        stop(f"Screenshot {mb:.1f} MB, melebihi batas Feishu {BATAS_FILE_MB} MB. Turunkan SCALE.")

    token = ambil_token()
    image_key = upload_gambar(token, path) if mb <= BATAS_GAMBAR_MB else None
    file_key = upload_file(token, path)

    teks = (f"📊 每日概览 · Daily Overview\n"
            f"🕒 {waktu.strftime('%d/%m/%Y %H:%M')} WIB\n"
            f"🔗 {DASHBOARD_URL}\n"
            f"📎 原图高清文件见下方 / File HD asli di bawah")

    for chat_id in CHAT_IDS:
        kirim(token, chat_id, "text", {"text": teks})
        if image_key:
            kirim(token, chat_id, "image", {"image_key": image_key})
        kirim(token, chat_id, "file", {"file_key": file_key})
        print(f"Terkirim ke {chat_id}")


if __name__ == "__main__":
    main()
