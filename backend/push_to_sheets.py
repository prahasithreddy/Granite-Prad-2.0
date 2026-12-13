"""
Granite AI Voice Pipeline - Google Sheets Lead Pusher
Pushes curated buyer leads with normalized phone numbers and sales pitch context
from granite.sqlite3 to the Google Sheets Voice Agent webhook.
"""

import sys
import sqlite3
import json
import re
import urllib.request
import urllib.error
from pathlib import Path

WEBHOOK_URL = "https://script.google.com/macros/s/AKfycbz-Ewgn406HjohLT4flEN_VhIHZ0MA8L-Sw_tVysaRB6qVrb_oGQt1R9bGnD2t_ou50fg/exec"
DB_PATH = Path(__file__).parent / "data" / "granite.sqlite3"


def clean_phone(p: str, country: str) -> str:
    if not p:
        return ""
    digits = re.sub(r"[^0-9]", "", p)
    if country == "GB":
        if digits.startswith("44"):
            return "+" + digits
        if digits.startswith("0"):
            return "+44" + digits[1:]
        return "+44" + digits
    else:
        if digits.startswith("91") and len(digits) >= 12:
            return "+" + digits
        if digits.startswith("0"):
            return "+91" + digits[1:]
        if len(digits) == 10:
            return "+91" + digits
        if digits.startswith("86"):
            return "+" + digits
        return "+91" + digits


def get_pitch(country: str) -> str:
    if country == "GB":
        return "Direct Indian quarry exporter container supply for UK fabricators & stone yards; competitive pricing on 20mm & 30mm slabs"
    return "Wholesale factory-direct supply for premium granite slabs, rough blocks, and commercial project tiles with timely dispatch"


def get_contact_person(name: str | None, role: str | None) -> str:
    if name and name.strip():
        return name.strip()
    if role and "General" not in role and "Phone" not in role and "Chat" not in role:
        return role.strip()
    return "Procurement / Purchase Head"


def fetch_leads():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    query = """
    SELECT 
        b.id as buyer_id,
        b.name as company_name,
        b.country,
        b.website,
        b.priority,
        b.quality_score,
        c.id as contact_id,
        c.name as contact_name,
        c.role as contact_role,
        c.phone,
        c.email
    FROM contacts c
    JOIN buyers b ON c.buyer_id = b.id
    WHERE c.phone IS NOT NULL AND c.phone != ''
    ORDER BY b.priority ASC, b.quality_score DESC, b.name ASC
    """

    rows = cur.execute(query).fetchall()
    seen_phones = {}
    for r in rows:
        phone = clean_phone(r["phone"], r["country"])
        if not phone:
            continue
        cp = get_contact_person(r["contact_name"], r["contact_role"])
        pitch = get_pitch(r["country"])
        products = (
            "Indian Granite Slabs, Rough Blocks & Countertops"
            if r["country"] == "GB"
            else "Granite Slabs, Cut-to-Size Blocks & Tiles"
        )
        lead = {
            "action": "add",
            "leadId": r["contact_id"][:8],
            "customerName": f"{cp} ({r['company_name']})",
            "companyName": r["company_name"],
            "contactPerson": cp,
            "role": r["contact_role"] or "General Contact",
            "phoneNumber": phone,
            "email": r["email"] or "",
            "country": r["country"],
            "priority": r["priority"],
            "qualityScore": r["quality_score"],
            "productsToPitch": products,
            "callPurpose": f"Product Pitch: {products} - {pitch}",
            "pitchHook": pitch,
            "website": r["website"] or "",
            "callStatus": "Pending",
        }
        if phone in seen_phones:
            existing = seen_phones[phone]
            if lead["email"] and not existing["email"]:
                seen_phones[phone] = lead
            elif lead["contactPerson"] != "Procurement / Purchase Head" and existing["contactPerson"] == "Procurement / Purchase Head":
                seen_phones[phone] = lead
        else:
            seen_phones[phone] = lead

    return list(seen_phones.values())


def push_payload(payload: dict) -> tuple[bool, str]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        WEBHOOK_URL,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "Granite-Pusher/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp_text = resp.read().decode("utf-8")
            return True, resp_text
    except urllib.error.HTTPError as e:
        return False, f"HTTP Error {e.code}: {e.reason}"
    except Exception as e:
        return False, str(e)


def main():
    leads = fetch_leads()
    print(f"Loaded {len(leads)} valid calling leads from {DB_PATH.name}.")
    print(f"Target Google Apps Script Webhook: {WEBHOOK_URL}")
    print("-" * 60)

    # 1. Try bulk push first (fastest)
    print(f"Attempting bulk push of all {len(leads)} leads...")
    bulk_payload = {"action": "bulk_add", "leads": leads}
    ok, res = push_payload(bulk_payload)
    if ok:
        print(f"Bulk push succeeded! Response: {res}")
        return

    # If bulk push failed with 401:
    if "401" in res or "Unauthorized" in res:
        print(f"\nWebhook rejected connection: {res}")
        print("\n=== GOOGLE APPS SCRIPT SETUP REQUIRED ===")
        print("1. In your Google Sheet, click Extensions > Apps Script.")
        print("2. Paste the code from 'docs/google-apps-script.js'.")
        print("3. Click 'Deploy' > 'New deployment' (or Manage deployments > Edit).")
        print("4. Select type 'Web app'.")
        print("5. Set 'Execute as' to 'Me' and 'Who has access' to 'Anyone'.")
        print("6. Click Deploy and copy the Web App URL.")
        print("7. Re-run: python backend/push_to_sheets.py")
        sys.exit(1)

    # Fallback to single push
    print(f"Bulk push error ({res}), trying sequential push...")
    success_count = 0
    for i, lead in enumerate(leads, start=1):
        ok, res = push_payload(lead)
        if ok:
            success_count += 1
            print(f"[{i}/{len(leads)}] Pushed {lead['companyName'][:28]} ({lead['phoneNumber']})")
        else:
            print(f"[{i}/{len(leads)}] Failed {lead['companyName'][:28]}: {res}")

    print(f"\nFinished: {success_count}/{len(leads)} leads successfully sent.")


if __name__ == "__main__":
    main()
