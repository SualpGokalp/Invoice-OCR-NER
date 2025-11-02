# -*- coding: utf-8 -*-
import argparse
import json
from db import (
    init_db, list_invoices, get_invoice, update_invoice,
    soft_delete, restore, purge, search_invoices
)

def cmd_init(args):
    init_db()
    print("✓ DB hazır (data/invoices.db).")

def cmd_list(args):
    rows = list_invoices(missing_only=args.missing, include_deleted=args.all, limit=args.limit)
    for r in rows:
        mark = "[DELETED] " if r["is_deleted"] else ""
        print(f"- {mark}{r['file']} | no={r['invoice_number']} | date={r['invoice_date']} | total={r['total_amount']} | missing={r['missing']}")

def cmd_show(args):
    r = get_invoice(args.file, include_deleted=True)
    if not r:
        print("Bulunamadı.")
        return
    print(json.dumps(r, ensure_ascii=False, indent=2))

def cmd_edit(args):
    fields = {}
    for k in ["invoice_number","invoice_date","vendor_name","vendor_details","total_amount"]:
        v = getattr(args, k)
        if v is not None:
            fields[k] = v
    ok = update_invoice(args.file, fields)
    print("✓ Güncellendi." if ok else "X Güncellenemedi.")

def cmd_delete(args):
    soft_delete(args.file)
    print("✓ Silindi (soft delete).")

def cmd_restore(args):
    restore(args.file)
    print("✓ Geri alındı.")

def cmd_purge(args):
    purge(args.file)
    print("✓ Kalıcı olarak silindi.")

def cmd_search(args):
    rows = search_invoices(args.query, include_deleted=args.all)
    for r in rows:
        mark = "[DELETED] " if r["is_deleted"] else ""
        print(f"- {mark}{r['file']} | {r['vendor_name']} | no={r['invoice_number']} | date={r['invoice_date']} | total={r['total_amount']} | missing={r['missing']}")

def main():
    parser = argparse.ArgumentParser(description="Invoices DB yönetimi")
    sub = parser.add_subparsers(dest="cmd")

    p = sub.add_parser("init", help="DB oluştur")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("list", help="kayıtları listele")
    p.add_argument("--missing", action="store_true", help="sadece eksik alanı olanlar")
    p.add_argument("--all", action="store_true", help="silinmişler dahil")
    p.add_argument("--limit", type=int, default=None)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="tek kaydı göster")
    p.add_argument("file")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("edit", help="tek kaydı alan bazlı güncelle")
    p.add_argument("file")
    p.add_argument("--invoice_number")
    p.add_argument("--invoice_date")     # YYYY-MM-DD
    p.add_argument("--vendor_name")
    p.add_argument("--vendor_details")
    p.add_argument("--total_amount")     # 123.45
    p.set_defaults(func=cmd_edit)

    p = sub.add_parser("delete", help="soft delete")
    p.add_argument("file")
    p.set_defaults(func=cmd_delete)

    p = sub.add_parser("restore", help="soft deleted geri al")
    p.add_argument("file")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("purge", help="kalıcı sil")
    p.add_argument("file")
    p.set_defaults(func=cmd_purge)

    p = sub.add_parser("search", help="metin arama (vendor/number/details)")
    p.add_argument("query")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_search)

    args = parser.parse_args()
    if not getattr(args, "func", None):
        parser.print_help()
        return
    args.func(args)

if __name__ == "__main__":
    main()
