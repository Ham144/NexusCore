from __future__ import annotations

import json
from pathlib import Path

NO_AUTH_IDS = {"n8n-email-formater", "n8n-penggunaan-app"}

APP_ADVISOR_METADATA = {
    "invoice-csi": {
        "capabilities": [
            "scan invoice CSI",
            "mencatat barang masuk gudang",
            "mencatat barang keluar gudang",
            "transfer order",
            "delivery order",
            "purchase order receive",
            "manajemen dokumen invoice",
        ],
        "useCases": [
            "memproses pergerakan barang dari invoice organisasi CSI",
            "scan dokumen gudang CSI dan melihat history scan",
        ],
        "audiences": ["gudang CSI"],
        "keywords": ["invoice csi", "scan invoice", "barang masuk", "barang keluar", "gudang", "csi"],
        "limitations": [
            "khusus dokumen organisasi CSI",
            "host live 192.168.169.6",
            "scan gudang, bukan kirim faktur pajak; faktur pajak di TaxSync",
        ],
    },
    "invoice-ril": {
        "capabilities": [
            "scan invoice RIL",
            "mencatat barang masuk gudang",
            "mencatat barang keluar gudang",
            "transfer order",
            "delivery order",
            "purchase order receive",
            "manajemen dokumen invoice",
        ],
        "useCases": [
            "memproses pergerakan barang dari invoice organisasi RIL",
            "scan dokumen gudang RIL dan melihat history scan",
        ],
        "audiences": ["gudang RIL"],
        "keywords": ["invoice ril", "scan invoice", "barang masuk", "barang keluar", "gudang", "ril"],
        "limitations": [
            "khusus dokumen organisasi RIL",
            "host live 192.168.169.8",
            "scan gudang, bukan kirim faktur pajak; faktur pajak di TaxSync",
        ],
    },
    "catur-pos": {
        "capabilities": ["point of sale", "transaksi penjualan", "promo", "diskon", "invoice outlet"],
        "useCases": ["melayani transaksi penjualan di outlet", "mengelola promo dan diskon POS"],
        "audiences": ["kasir", "outlet", "admin POS"],
        "keywords": ["pos", "kasir", "outlet", "penjualan", "promo", "diskon", "catur pos"],
    },
    "csi-super-pos": {
        "capabilities": ["point of sale", "transaksi kasir outlet", "promo"],
        "useCases": ["melayani transaksi penjualan melalui CSI Super POS"],
        "audiences": ["kasir", "outlet"],
        "keywords": ["super pos", "kasir", "outlet", "penjualan"],
        "limitations": ["tool baca CSI BOT belum dipasang"],
    },
    "service-log-ril": {
        "capabilities": [
            "mencatat barang return RIL",
            "mencatat proses service RIL",
            "TTB service",
            "customer service",
            "overview status harian",
        ],
        "useCases": [
            "mencatat barang yang dikembalikan atau masuk proses service",
            "melihat status return, vendor, ready, completed",
        ],
        "audiences": ["service", "gudang"],
        "keywords": ["service ril", "return", "retur", "barang rusak", "perbaikan", "ttb", "service log"],
    },
    "claim-service": {
        "capabilities": [
            "mencatat dan memantau claim service",
            "filter claim per customer, warehouse, vendor, status, tanggal",
            "ringkasan status claim",
        ],
        "useCases": ["menangani claim yang berkaitan dengan Service Log", "mencari TTB atau claim id"],
        "audiences": ["service"],
        "keywords": ["claim", "klaim", "service", "garansi", "ttb", "vendor"],
    },
    "e-form": {
        "capabilities": [
            "membuat form",
            "workflow approval",
            "melacak persetujuan",
            "daftar template form",
            "tugas approval yang masih berjalan",
        ],
        "useCases": [
            "mengajukan form yang membutuhkan persetujuan",
            "memantau status approval",
        ],
        "audiences": ["staf", "approver"],
        "keywords": ["form", "e-form", "eform", "approval", "persetujuan", "workflow", "pengajuan"],
    },
    "s-bit": {
        "capabilities": [
            "membuat sales order",
            "membuat SO",
            "sales force automation",
            "kunjungan GPS",
            "agenda sales",
            "customer toko",
        ],
        "useCases": [
            "membuat sales order (SO) untuk customer toko di aplikasi s-bit",
            "mencatat kunjungan sales dan put order",
        ],
        "audiences": ["sales", "telesales"],
        "keywords": ["s-bit", "sbit", "buat so", "buat sales order", "membuat so", "sales order", "so", "sfa", "kunjungan"],
        "limitations": ["satu-satunya aplikasi untuk membuat sales order baru"],
    },
    "petty-cash": {
        "capabilities": ["mencatat kas kecil gudang", "memantau arus kas kecil", "budget gudang", "bukti kas"],
        "useCases": ["mencatat pemasukan dan pengeluaran petty cash warehouse", "melihat jurnal kas kecil"],
        "audiences": ["gudang", "kasir", "admin"],
        "keywords": ["petty cash", "kas kecil", "cashflow", "pengeluaran", "warehouse"],
    },
    "antrian": {
        "capabilities": [
            "mengelola antrian gudang",
            "booking dock",
            "kendaraan dan vendor",
            "papan antrian gudang",
        ],
        "useCases": ["melihat atau mengatur antrean layanan gudang", "booking kedatangan kendaraan"],
        "audiences": ["gudang"],
        "keywords": ["antrian", "antrean", "gudang", "jadwal", "dock", "booking", "wqms"],
    },
    "stok-opname": {
        "capabilities": [
            "mencatat stok opname",
            "membandingkan hasil hitung stok",
            "selisih hitung vs NAV",
            "delegasi SKU",
            "koreksi akhir",
        ],
        "useCases": ["melakukan dan memeriksa hasil stok opname gudang", "melihat SKU yang masih selisih"],
        "audiences": ["gudang", "inventory"],
        "keywords": ["stok opname", "stock opname", "hitung stok", "selisih stok", "opname"],
    },
    "bukti-scan": {
        "capabilities": [
            "menyimpan bukti scan",
            "arsip hasil scan CSI",
            "mengelola dokumen bukti scan",
        ],
        "useCases": [
            "mengelola dokumen hasil scan CSI",
            "mencari arsip bukti scan Catur Sukses Internasional",
        ],
        "audiences": ["staf CSI"],
        "keywords": ["bukti scan", "buktiscan", "buktiScan", "dokumen scan", "arsip", "scan"],
        "limitations": [
            "khusus Catur Sukses Internasional",
            "bukan invoice WMS dan bukan stok opname",
            "tool baca live belum dipasang; identitas aplikasi dari katalog CSI WORK",
        ],
    },
    "n8n-email-formater": {
        "capabilities": [
            "TaxSync CSI",
            "TaxSync RIL",
            "unggah PDF faktur pajak",
            "kirim email faktur pajak ke customer",
            "cocokkan NIK 16 digit ke master email customer",
            "kelola customer faktur CSI dan RIL",
            "unggah CSV customer faktur",
            "atur pengirim, subjek, isi, CC, dan BCC email faktur",
            "lihat riwayat blast faktur",
            "unduh ZIP PDF yang gagal terkirim",
        ],
        "useCases": [
            "mengirim faktur pajak CSI atau RIL ke email customer",
            "membuka TaxSync CSI di /csi atau TaxSync RIL di /ril",
            "memperbaiki customer yang tidak ketemu saat blast faktur",
            "mengunduh faktur yang emailnya gagal untuk dikirim manual",
        ],
        "audiences": ["tax", "accounting", "admin"],
        "keywords": [
            "taxsync",
            "taxsync csi",
            "taxsync ril",
            "faktur pajak",
            "faktur pajak csi",
            "faktur pajak ril",
            "kirim faktur",
            "kirim faktur csi",
            "kirim faktur ril",
            "pdf faktur",
            "email faktur",
            "blast faktur",
            "nik faktur",
            "n8n email formater",
            "customer faktur",
            "gagal terkirim",
            "zip faktur",
        ],
        "limitations": [
            "UI staf adalah TaxSync, bukan editor n8n",
            "CSI di /csi dan RIL di /ril, jangan dicampur",
            "bukan scan invoice gudang; invoice CSI/RIL untuk pergerakan barang",
            "bukan master customer toko NAV; customer_lookup tidak mencari email faktur",
            "nama file PDF: NIK 16 digit saja, atau NIK di bagian kedua setelah tanda strip",
            "jika customer tidak ditemukan atau email gagal, unduh ZIP lalu kirim manual",
            "unggah dan kirim faktur di kartu chat CSI BOT setelah staf menekan Kirim faktur",
        ],
        "deepLinks": [
            {"title": "TaxSync CSI", "url": "http://192.168.169.3:5679/csi"},
            {"title": "TaxSync RIL", "url": "http://192.168.169.3:5679/ril"},
        ],
    },
    "n8n-penggunaan-app": {
        "capabilities": [
            "rekap aktivitas user per aplikasi",
            "rangkuman penggunaan s-bit, MIDCSI, e-form, invoice, service log, dan antrian",
            "siapkan rekap pemakaian aplikasi lalu unduh file dari pesan asisten",
            "lihat user yang masih aktif atau pending di saya",
            "siapa memakai invoice CSI atau invoice RIL",
            "siapa memakai s-bit, e-form, antrian, service log, atau MIDCSI",
            "jalankan rekap manual lewat form tanggal",
            "kirim rekap bulanan otomatis",
        ],
        "useCases": [
            "melihat siapa yang memakai aplikasi internal dalam rentang tanggal",
            "mengunduh rangkuman penggunaan invoice, e-form, s-bit, atau antrian",
            "memantau aktivitas user 30 hari terakhir",
        ],
        "audiences": ["manajer", "IT", "admin"],
        "keywords": [
            "rekap penggunaan",
            "penggunaan aplikasi",
            "aktivitas user",
            "pemakaian aplikasi",
            "siapa memakai",
            "frekuensi",
            "usage aplikasi",
            "frekuensi penggunaan",
            "recap aktivitas",
            "n8n penggunaan app",
            "excel pemakaian",
            "penggunaan invoice csi",
            "penggunaan invoice ril",
            "penggunaan s-bit",
            "penggunaan e-form",
            "penggunaan antrian",
            "penggunaan service log",
            "penggunaan midcsi",
            "siapa memakai invoice csi",
            "siapa memakai invoice ril",
            "siapa memakai s-bit",
            "siapa memakai e-form",
            "siapa memakai antrian",
            "invoice csi",
            "invoice ril",
            "s-bit",
            "e-form",
            "antrian",
            "service log",
            "midcsi",
        ],
        "limitations": [
            "laporan pemakaian user, bukan data live satu aplikasi",
            "bukan sales_orders untuk status SO, bukan eform_my_tasks untuk tugas harian",
            "form manual: Dari Tanggal, Hingga Tanggal, pilih aplikasi, lalu siapkan rekap di kartu chat",
            "jadwal otomatis tiap bulan pukul 08.00 memakai 30 hari terakhir",
            "aplikasi yang direkap: s-bit, MIDCSI, e-form CSI, e-form RIL, invoice CSI, invoice RIL, service log, antrian",
            "UI staf adalah form rekap di chat CSI BOT, bukan editor n8n",
            "staf menekan Siapkan rekap di kartu chat; hasilnya jadi pesan asisten; unduhan file dari pesan itu",
        ],
        "deepLinks": [
            {
                "title": "Form rekap manual",
                "url": "http://192.168.169.3:5678/form/3767bebf-8af6-4499-a9a3-ddf53e609f21",
            }
        ],
    },
    "midcsi": {
        "capabilities": ["data produk NAV", "stok dan harga live", "data customer toko", "status sales order", "layanan SOAP"],
        "useCases": ["mencari stok, harga, customer, dan status order NAV"],
        "audiences": ["staf", "IT", "telesales"],
        "keywords": ["midcsi", "produk", "customer", "status order", "soap", "nav", "stok", "harga"],
        "limitations": ["tool HTTP NAV/SOAP; bukan tempat membuat sales order; SO baru dibuat di s-bit"],
    },
}


def _projects_path() -> Path:
    root = Path(__file__).resolve().parents[1]
    for relative in ("data/projects.json", "catalog/projects.json"):
        path = root / relative
        if path.is_file():
            return path
    return root / "data" / "projects.json"


def _projects() -> list[dict]:
    path = _projects_path()
    if not path.is_file():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    return rows if isinstance(rows, list) else []


def _room_payload(project: dict, index: int) -> dict | None:
    app_id = str(project.get("id") or "").strip()
    if not app_id:
        return None
    meta = APP_ADVISOR_METADATA.get(app_id) or {}
    return {
        "id": app_id,
        "title": project.get("title") or app_id,
        "description": project.get("description") or "",
        "kind": "app",
        "url": project.get("url") or "",
        "iconUrl": project.get("iconUrl") or None,
        "authRequired": app_id not in NO_AUTH_IDS,
        "sortOrder": index,
        "active": True,
        **meta,
    }


def seed_catalog() -> None:
    from app.knowledge_store import room_exists, room_tombstoned, save_room

    for index, project in enumerate(_projects()):
        payload = _room_payload(project, index)
        if not payload:
            continue
        room_id = str(payload["id"])
        if room_tombstoned(room_id) or room_exists(room_id):
            continue
        save_room(payload)


def seed_catalog_if_empty() -> None:
    from app.knowledge_store import list_rooms

    if list_rooms(include_inactive=True, seed=False):
        seed_catalog()
        return
    seed_catalog()


KNOWLEDGE_PRIMERS = [
    {
        "appId": "bukti-scan",
        "title": "buktiScan adalah arsip bukti scan CSI",
        "summary": "buktiScan menyimpan dan mengelola hasil scan Catur Sukses Internasional.",
        "content": (
            "buktiScan adalah aplikasi arsip bukti scan Catur Sukses Internasional di http://192.168.169.27. "
            "Dipakai staf CSI untuk menyimpan dan mengelola hasil scan. "
            "Invoice CSI, invoice RIL, dan stok opname adalah aplikasi lain. "
            "buktiScan belum punya tool baca live di CSI BOT; jawaban identitas aplikasi datang dari katalog."
        ),
    },
    {
        "appId": "invoice-csi",
        "title": "invoice CSI untuk scan gudang CSI",
        "summary": "Scan invoice, transfer order, delivery order, dan purchase order organisasi CSI.",
        "content": (
            "invoice CSI adalah aplikasi scan invoice dan pergerakan barang gudang organisasi CSI di http://192.168.169.6. "
            "Fitur: scan masuk/keluar, transfer order, delivery order, purchase order receive, dokumen, history. "
            "Bukan invoice RIL."
        ),
    },
    {
        "appId": "invoice-ril",
        "title": "invoice RIL untuk scan gudang RIL",
        "summary": "Scan invoice dan pergerakan barang gudang organisasi RIL.",
        "content": (
            "invoice RIL adalah aplikasi scan invoice gudang organisasi RIL di http://192.168.169.8. "
            "Kode sama dengan invoice CSI, host berbeda. Bukan invoice CSI."
        ),
    },
    {
        "appId": "s-bit",
        "title": "s-bit membuat sales order baru",
        "summary": "SFA: kunjungan, agenda, customer, put order menjadi SO.",
        "content": (
            "s-bit adalah Sales Force Automation. Sales membuat sales order baru di sini. "
            "UI live di https://192.168.169.4, backend http://192.168.169.4:1990. "
            "MIDCSI menyimpan status order NAV; s-bit yang membuat SO."
        ),
    },
    {
        "appId": "e-form",
        "title": "e-form adalah workflow approval",
        "summary": "Form, pengajuan, dan status persetujuan.",
        "content": "e-form adalah workflow engine CSI di http://192.168.169.24. Dipakai untuk form, pengajuan, dan memantau approval.",
    },
    {
        "appId": "antrian",
        "title": "antrian gudang WQMS",
        "summary": "Booking dock, kendaraan, vendor, papan antrian.",
        "content": "antrian adalah warehouse queue management di http://192.168.169.11. Dipakai untuk booking dock dan antrian gudang.",
    },
    {
        "appId": "stok-opname",
        "title": "stok opname hitung rak",
        "summary": "Scan hitung stok, selisih, compare NAV.",
        "content": "stok opname mencatat hitungan rak, selisih, compare NAV, dan delegasi SKU. UI http://192.168.169.26.",
    },
    {
        "appId": "service-log-ril",
        "title": "service log RIL return dan service",
        "summary": "Input return/service, TTB, customer, overview status.",
        "content": "service log RIL mencatat barang return dan proses service di http://192.168.169.44.",
    },
    {
        "appId": "claim-service",
        "title": "claim service cache",
        "summary": "Daftar claim, filter customer/WL/vendor/status.",
        "content": "claim service menampilkan daftar claim MySQL dan cache Redis. UI dan backend produksi di http://192.168.169.26:8080. CSI BOT membaca daftar claim dan ringkasan status lewat tool claim_list dan claim_status_summary. Bukan service log RIL.",
    },
    {
        "appId": "petty-cash",
        "title": "petty cash kas kecil gudang",
        "summary": "Jurnal kas kecil, budget, bukti.",
        "content": "petty cash mencatat arus kas kecil gudang di http://192.168.169.20. CSI BOT hanya membaca jurnal.",
    },
    {
        "appId": "n8n-email-formater",
        "title": "TaxSync kirim faktur pajak CSI dan RIL",
        "summary": "Unggah PDF faktur, cocokkan NIK, kirim email customer, riwayat, unduh gagal.",
        "content": (
            "TaxSync adalah aplikasi staf untuk faktur pajak. TaxSync CSI di http://192.168.169.3:5679/csi. TaxSync RIL di http://192.168.169.3:5679/ril. "
            "Staf mengunggah banyak PDF sekaligus. Nama file memakai NIK 16 digit, misalnya 0618776165307000.pdf, "
            "atau NIK di bagian kedua seperti 04002600444090642 - 0618776165307000 - PT CONTOH - 20 Oktober 2026 - SI CSI 26 10 16970 1.pdf. "
            "NIK dipakai mencari customer faktur. Jika email ketemu, PDF dikirim. Jika customer tidak ditemukan atau email gagal, file masuk Gagal terkirim dan bisa diunduh ZIP untuk kirim manual. "
            "TaxSync juga mengelola master customer faktur (nama, email, NIK, CC, BCC), unggah CSV, pengaturan From/subject/isi email, dan riwayat blast. "
            "CSI dan RIL terpisah. Ini bukan scan invoice gudang dan bukan customer toko NAV. "
            "Staf tidak membuka editor n8n. Form TaxSync ada di chat CSI BOT. Unggah PDF dan kirim email setelah staf menekan Kirim faktur."
        ),
    },
    {
        "appId": "n8n-penggunaan-app",
        "title": "Rekap penggunaan aplikasi internal",
        "summary": "Rekap aktivitas user s-bit, MIDCSI, e-form, invoice, service log, dan antrian.",
        "content": (
            "Rekap penggunaan aplikasi merangkum aktivitas user, bukan data live satu aplikasi. "
            "Form manual di kartu chat CSI BOT: isi Dari Tanggal, Hingga Tanggal, pilih s-bit, MIDCSI, e-form CSI, e-form RIL, invoice CSI, invoice RIL, catatan return service, atau antrian, lalu tekan Siapkan rekap. "
            "Setiap baris biasanya nama user, tanggal dan jam aktivitas terakhir WIB, serta hitungan status. "
            "s-bit: completed, in progress, rejected. MIDCSI: completed, pending, canceled. "
            "e-form: qty request, approved/reject, pending di saya, kolom per template. "
            "invoice CSI/RIL: invoice sudah selesai atau belum, dari barang keluar. "
            "service log: membuat, ke vendor, ready, complete. "
            "antrian: created, perubahan lapangan, finished, canceled, in progress. "
            "Tanpa tanggal, rentang bawaan 30 hari. Jadwal otomatis tiap bulan pukul 08.00. "
            "Jangan pakai sales_orders atau eform_my_tasks untuk laporan pemakaian ini. Staf tidak membuka editor n8n. Form rekap di chat CSI BOT menyiapkan file setelah staf menekan Siapkan rekap. Hasilnya jadi pesan asisten, lalu staf menekan Unduh file. Form n8n produksi hanya menampilkan Form Submitted."
        ),
    },
    {
        "appId": "midcsi",
        "title": "MIDCSI tool SOAP dan NAV",
        "summary": "Satu tool HTTP untuk stok, harga, customer, status order NAV.",
        "content": (
            "MIDCSI adalah tool HTTP SOAP/NAV di http://192.168.169.3:7047. "
            "Dipakai untuk stok, harga, customer toko, dan status sales order. "
            "CSI BOT tetap berjalan jika tool ini mati. SO baru dibuat di s-bit."
        ),
    },
]


def seed_knowledge_primers() -> None:
    from app.knowledge_store import list_docs, room_is_active, save_doc

    existing = {(doc.get("appId"), doc.get("title")) for doc in list_docs()}
    titles = {doc.get("title") for doc in list_docs()}
    for primer in KNOWLEDGE_PRIMERS:
        if primer["title"] in titles or (primer["appId"], primer["title"]) in existing:
            continue
        if not room_is_active(str(primer.get("appId") or "")):
            continue
        save_doc(
            {
                "title": primer["title"],
                "summary": primer["summary"],
                "content": primer["content"],
                "appId": primer["appId"],
                "docType": "howto",
                "visibility": "internal",
            }
        )
