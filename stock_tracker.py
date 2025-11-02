#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import re
import threading
import time
import json
import requests
import webbrowser
from io import BytesIO
from PIL import Image
from plyer import notification
import pygame
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton, QVBoxLayout,
    QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox, QSystemTrayIcon,
    QFileDialog, QCheckBox, QInputDialog, QComboBox, QDialog,
    QListView, QDialogButtonBox, QMenu
)
from PySide6.QtGui import QIcon, QPixmap, QAction
from PySide6.QtCore import Qt

# ---------- AYARLAR ----------
CHECK_INTERVAL_DEFAULT = 30  # önerilen minimum saniye (rate-limit)
SAVEFILE = "products.json"
ALARM_SOUND = "alarm.wav"  # opsiyonel: kendi mp3/wav koyabilirsin

# ---------- MARKA / API ----------
def detect_brand(url):
    u = url.lower()
    if "zara" in u:
        return "zara"
    if "bershka" in u:
        return "bershka"
    if "pullandbear" in u or "pull-bear" in u or "pull and bear" in u:
        return "pullandbear"
    if "stradivarius" in u:
        return "stradivarius"
    return None

def extract_product_id(url):
    m = re.search(r"(\d{5,12})", url)
    return m.group(1) if m else None

def api_base_for_brand(brand):
    mapping = {
        "zara": "www.zara.com",
        "bershka": "www.bershka.com",
        "pullandbear": "www.pullandbear.com",
        "stradivarius": "www.stradivarius.com"
    }
    return mapping.get(brand)

def get_api_url(brand, product_id):
    base = api_base_for_brand(brand)
    if not base:
        return None
    # endpoint formatı: https://www.<brand>.com/tr/products?productIds=ID
    return f"https://{base}/tr/products?productIds={product_id}"

def get_product_url(brand, product_id):
    """Ürün sayfası URL'sini oluştur - API endpoint'ini kullan (en güvenilir)"""
    base = api_base_for_brand(brand)
    if not base:
        return None
    # API endpoint'i tarayıcıda da çalışır ve JSON yerine HTML gösterir
    return f"https://{base}/tr/products?productIds={product_id}"

def get_product_details(brand, product_id):
    url = get_api_url(brand, product_id)
    if not url:
        return None, None, []
    try:
        r = requests.get(url, timeout=8)
        data = r.json()
        product = data.get("products", [{}])[0]
        name = product.get("name", f"{brand} {product_id}")
        images = product.get("images") or []
        image_url = images[0].get("url") if images else None
        sizes = product.get("sizes") or []
        return name, image_url, sizes
    except Exception:
        return None, None, []

# ---------- UI ÜRÜN WIDGET ----------
class ProductWidget(QWidget):
    def __init__(self, info):
        super().__init__()
        self.info = info 
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout()
        self.img_label = QLabel()
        self.img_label.setFixedSize(60, 80)
        layout.addWidget(self.img_label)

        text = QLabel(f"{self.info.get('label','-')}\n{self.info['brand']} | {self.info['product_id']}")
        text.setStyleSheet("font-weight:bold; color:#ff1a8c;")
        layout.addWidget(text)
        self.setLayout(layout)

    def set_image_from_url(self, url):
        try:
            resp = requests.get(url, timeout=8, headers={'User-Agent': 'Mozilla/5.0'})
            img = Image.open(BytesIO(resp.content)).convert("RGB")
            img = img.resize((60, 80), Image.Resampling.LANCZOS)
            # PIL Image'i QPixmap'e dönüştür
            img_bytes = BytesIO()
            img.save(img_bytes, format='PNG')
            img_bytes.seek(0)
            pix = QPixmap()
            pix.loadFromData(img_bytes.getvalue())
            self.img_label.setPixmap(pix)
        except Exception as e:
            # Hata durumunda placeholder göster
            self.img_label.setText("📷")

# ---------- ANA UYGULAMA ----------
class StockApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Stok Takip - GitHub Ready")
        self.setFixedSize(480, 640)
        self.products = {}  
        self.threads = {}
        self.check_interval = CHECK_INTERVAL_DEFAULT

        self.setup_ui()
        self.init_tray()
        self.load_products_on_start()

    def setup_ui(self):
        self.setStyleSheet("""
            QWidget { background: #fff0f6; }
            QLineEdit { border: 2px solid #ff99cc; padding:6px; border-radius:8px; background:white; }
            QPushButton { background:#ff66b2; color:white; padding:8px; border-radius:10px; }
            QPushButton:hover { background:#ff4da6; }
        """)
        layout = QVBoxLayout()

        title = QLabel("💗Stok Takip (Zara/Bershka/P&B/Stradi)")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size:16px; font-weight:bV XC6C75FG678old; color:#ff1a8c;")
        layout.addWidget(title)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Ürün URL'si yapıştır (örn: https://www.zara.com/...)")
        layout.addWidget(self.url_input)

        btn_layout = QHBoxLayout()
        add_btn = QPushButton("➕ Listeye Ekle")
        add_btn.clicked.connect(self.on_add_clicked)
        btn_layout.addWidget(add_btn)

        load_btn = QPushButton("📂 Yükle")
        load_btn.clicked.connect(self.on_load_clicked)
        btn_layout.addWidget(load_btn)

        save_btn = QPushButton("💾 Kaydet")
        save_btn.clicked.connect(self.on_save_clicked)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)

        
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.on_item_double_clicked)
        self.list_widget.itemClicked.connect(self.on_item_clicked)
        layout.addWidget(self.list_widget)
        
        # Sil butonu
        delete_btn = QPushButton("🗑️ Seçili Ürünü Sil")
        delete_btn.clicked.connect(self.on_delete_clicked)
        layout.addWidget(delete_btn)

        
        cfg_layout = QHBoxLayout()
        self.interval_combo = QComboBox()
        self.interval_combo.addItems(["30","45","60","120"])
        self.interval_combo.setCurrentText(str(self.check_interval))
        self.interval_combo.currentTextChanged.connect(self.on_interval_changed)
        cfg_layout.addWidget(QLabel("Kontrol aralığı (s):"))
        cfg_layout.addWidget(self.interval_combo)

        self.sound_check = QCheckBox("Sesli alarm")
        self.sound_check.setChecked(True)
        cfg_layout.addWidget(self.sound_check)
        layout.addLayout(cfg_layout)

        self.setLayout(layout)

    def init_tray(self):
        icon = QIcon.fromTheme("applications-internet")
        self.tray = QSystemTrayIcon(icon)
        menu = QMenu()
        show_act = QAction("Göster", self)
        quit_act = QAction("Çıkış", self)
        show_act.triggered.connect(self.show)
        quit_act.triggered.connect(self.close_all)
        menu.addAction(show_act)
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray.showMessage("Stok Takip", "Uygulama arka planda çalışıyor 💗")

    def close_all(self):
        for k in list(self.products.keys()):
            self.stop_tracking(k)
        QApplication.quit()
        sys.exit(0)

    # ---------- product key ----------
    def product_key(self, brand, pid):
        return f"{brand}|{pid}"

    # ---------- add ----------
    def on_add_clicked(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Hata", "URL gir.")
            return
        brand = detect_brand(url)
        if not brand:
            QMessageBox.warning(self, "Hata", "Desteklenen marka değil (Zara/Bershka/Pull&Bear/Stradivarius).")
            return
        pid = extract_product_id(url)
        if not pid:
            QMessageBox.warning(self, "Hata", "URL'den product id alınamadı.")
            return

        label, ok = QInputDialog.getText(self, "Etiket", "Bu ürüne kısa bir etiket ver (opsiyonel):")
        if not ok:
            return

        # beden filtresi seç (dialog)
        dlg = SizeChoiceDialog()
        if dlg.exec() != QDialog.Accepted:
            return
        notify_sizes = dlg.get_selected_sizes()  # [] veya ["M","L"]
        notify_any = dlg.any_size_selected()

        info = {
            "brand": brand,
            "product_id": pid,
            "label": label or f"{brand} {pid}",
            "notify_sizes": notify_sizes,
            "notify_any_size": notify_any
        }
        key = self.product_key(brand, pid)
        if key in self.products:
            QMessageBox.information(self, "Zaten var", "Bu ürün zaten listede.")
            return

        item = QListWidgetItem()
        widget = ProductWidget(info)
        item.setSizeHint(widget.sizeHint())
        self.list_widget.addItem(item)
        self.list_widget.setItemWidget(item, widget)

        self.products[key] = {"info": info, "widget_item": item, "widget": widget}
        threading.Thread(target=self.try_set_image, args=(key,), daemon=True).start()
        t = threading.Thread(target=self.track_loop, args=(key,), daemon=True)
        self.threads[key] = t
        t.start()

    def try_set_image(self, key):
        info = self.products[key]["info"]
        name, image_url, sizes = get_product_details(info["brand"], info["product_id"])
        if image_url:
            self.products[key]["widget"].set_image_from_url(image_url)

    def on_interval_changed(self, text):
        try:
            sec = int(text)
            self.check_interval = sec
        except:
            pass

    # ---------- save/load ----------
    def on_save_clicked(self):
        arr = []
        for k, v in self.products.items():
            arr.append(v["info"])
        try:
            with open(SAVEFILE, "w", encoding="utf-8") as f:
                json.dump(arr, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, "Kaydedildi", f"{SAVEFILE} kaydedildi.")
        except Exception as e:
            QMessageBox.warning(self, "Hata", f"Kaydedilemedi: {e}")

    def on_load_clicked(self):
        fp, _ = QFileDialog.getOpenFileName(self, "JSON yükle", ".", "JSON Files (*.json)")
        if not fp:
            return
        try:
            with open(fp, "r", encoding="utf-8") as f:
                arr = json.load(f)
            self.load_from_array(arr)
            QMessageBox.information(self, "Yüklendi", "Takip listesi yüklendi.")
        except Exception as e:
            QMessageBox.warning(self, "Hata", f"Yüklenemedi: {e}")

    def load_from_array(self, arr):
        for info in arr:
            brand = info.get("brand")
            pid = info.get("product_id")
            if not brand or not pid:
                continue
            key = self.product_key(brand, pid)
            if key in self.products:
                continue
            item = QListWidgetItem()
            widget = ProductWidget(info)
            item.setSizeHint(widget.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, widget)
            self.products[key] = {"info": info, "widget_item": item, "widget": widget}
            threading.Thread(target=self.try_set_image, args=(key,), daemon=True).start()
            t = threading.Thread(target=self.track_loop, args=(key,), daemon=True)
            self.threads[key] = t
            t.start()

    def load_products_on_start(self):
        p = Path(SAVEFILE)
        if p.exists():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    arr = json.load(f)
                self.load_from_array(arr)
            except:
                pass

    # ---------- stop ----------
    def stop_tracking(self, key):
        if key in self.products:
            self.products.pop(key, None)
    
    # ---------- delete ----------
    def on_delete_clicked(self):
        current_item = self.list_widget.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Uyarı", "Silinecek ürün seçin.")
            return
        
        # Hangi ürünün silineceğini bul
        for key, data in list(self.products.items()):
            if data["widget_item"] == current_item:
                msg_box = QMessageBox(self)
                msg_box.setWindowTitle("Sil")
                msg_box.setText(f"'{data['info'].get('label', 'Ürün')}' ürününü silmek istediğinize emin misiniz?")
                msg_box.setIcon(QMessageBox.Question)
                evet_btn = msg_box.addButton("Evet", QMessageBox.YesRole)
                hayir_btn = msg_box.addButton("Hayır", QMessageBox.NoRole)
                msg_box.setDefaultButton(hayir_btn)
                msg_box.exec()
                
                if msg_box.clickedButton() == evet_btn:
                    # Takibi durdur
                    self.stop_tracking(key)
                    # Listeden kaldır
                    row = self.list_widget.row(current_item)
                    self.list_widget.takeItem(row)
                    QMessageBox.information(self, "Silindi", "Ürün listeden kaldırıldı.")
                return
        
        QMessageBox.warning(self, "Hata", "Ürün bulunamadı.")
    
    def on_item_clicked(self, item):
        """Tek tıklama - ürün sayfasını aç"""
        # Hangi ürünün tıklandığını bul
        for key, data in self.products.items():
            if data["widget_item"] == item:
                info = data["info"]
                product_url = get_product_url(info["brand"], info["product_id"])
                if product_url:
                    webbrowser.open(product_url)
                else:
                    QMessageBox.warning(self, "Hata", "Ürün URL'si oluşturulamadı.")
                return
    
    def on_item_double_clicked(self, item):
        # Çift tıklama ile de silme için
        self.on_delete_clicked()

    # ---------- takip döngüsü ----------
    def track_loop(self, key):
        info = self.products.get(key)["info"]
        brand = info["brand"]
        pid = info["product_id"]
        label = info.get("label")
        while key in self.products:
            name, image_url, sizes = get_product_details(brand, pid)
            in_stock = [s.get("name") for s in sizes if s.get("availability") == "in_stock"]
            notify = False
            notified_sizes = []
            if info.get("notify_any_size", False) and in_stock:
                notify = True
                notified_sizes = in_stock
            else:
                for s in info.get("notify_sizes", []):
                    if s in in_stock:
                        notify = True
                        notified_sizes.append(s)
            if notify:
                msg = f"{label or name}\nBedenler: {', '.join(notified_sizes or in_stock)}"
                notification.notify(title="STOK GELDİ 💗", message=msg, timeout=8)
                self.tray.showMessage("Stok Geldi", msg)
                if self.sound_check.isChecked():
                    try:
                        # pygame mixer; ALARM_SOUND opsiyonel - eğer dosya yoksa sistem beep
                        if Path(ALARM_SOUND).exists():
                            pygame.mixer.init()
                            pygame.mixer.music.load(ALARM_SOUND)
                            pygame.mixer.music.play()
                        else:
                            QApplication.beep()
                    except:
                        QApplication.beep()
                self.stop_tracking(key)
                break
            time.sleep(self.check_interval)

# ---------- beden seçme dialog ----------
class SizeChoiceDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Beden Seç (boş = her beden)")
        self.setFixedSize(320,240)
        layout = QVBoxLayout()
        self.info_label = QLabel("Belirli bedenler seçersen sadece onlar için bildirim alırsın.\nBoş bırakırsan tüm bedenlerde bildirim gelir.")
        layout.addWidget(self.info_label)
        self.checks = {}
        sizes = ["XS","S","M","L","XL","XXL"]
        row = QHBoxLayout()
        for i, s in enumerate(sizes):
            cb = QCheckBox(s)
            row.addWidget(cb)
            self.checks[s] = cb
        layout.addLayout(row)
        self.any_box = QCheckBox("Her bedende bildirim (any size)")
        self.any_box.setChecked(True)
        layout.addWidget(self.any_box)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)
        self.setLayout(layout)

    def get_selected_sizes(self):
        if self.any_size_selected():
            return []
        return [s for s, cb in self.checks.items() if cb.isChecked()]

    def any_size_selected(self):
        return self.any_box.isChecked()

# ---------- MAIN ----------
def main():
    app = QApplication(sys.argv)
    w = StockApp()
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

