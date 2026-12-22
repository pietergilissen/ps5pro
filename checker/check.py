import json
import os
import re
import smtplib
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from urllib.robotparser import RobotFileParser

BASE = os.path.dirname(__file__)
RETAILERS = json.load(open(os.path.join(BASE, "retailers.json"), encoding="utf-8"))
UA = "NZ-PS5-Pro-Stock-Watch/1.0 (personal stock checker; contact: stockwatch@example.invalid)"
TIMEOUT = 20

def fetch(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.status, r.read().decode("utf-8", errors="replace"), r.geturl()

def robots_allowed(url):
    p = urllib.parse.urlparse(url)
    robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
    try:
        status, body, _ = fetch(robots_url)
        if status != 200:
            return False, "Could not verify robots.txt; skipped"
        rp = RobotFileParser()
        rp.set_url(robots_url)
        rp.parse(body.splitlines())
        if not rp.can_fetch(UA, url):
            return False, "robots.txt disallows automated access"
        delay = rp.crawl_delay(UA) or rp.crawl_delay("*")
        if delay and delay > 300:
            return False, f"robots.txt requests {delay}s crawl delay; skipped"
        return True, ""
    except Exception as e:
        return False, f"Could not verify robots.txt ({type(e).__name__}); skipped"

def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()

def price_from(text):
    m = re.search(r"(?:NZD\s*)?\$\s?([0-9][0-9,]*(?:\.\d{2})?)", text, re.I)
    return "$" + m.group(1) if m else None

def product_context(html):
    # Lightweight extraction without executing retailer JavaScript.
    plain = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    plain = re.sub(r"(?s)<[^>]+>", " ", plain)
    plain = clean(plain)
    match = re.search(r".{0,700}(?:PS5\s*Pro|PlayStation\s*5\s*Pro).{0,1800}", plain, re.I)
    return match.group(0) if match else ""

def structured_status(html):
    # Only accept JSON-LD where the Product name itself identifies PS5 Pro.
    scripts = re.findall(r'(?is)<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html)
    for raw in scripts:
        try:
            data = json.loads(raw.strip())
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            obj = stack.pop()
            if isinstance(obj, list):
                stack.extend(obj)
            elif isinstance(obj, dict):
                stack.extend(obj.get("@graph", []) if isinstance(obj.get("@graph"), list) else [])
                name = str(obj.get("name", "")).lower()
                if "ps5 pro" not in name and "playstation 5 pro" not in name:
                    continue
                offers = obj.get("offers")
                offers = offers if isinstance(offers, list) else [offers]
                for offer in offers:
                    if isinstance(offer, dict):
                        av = str(offer.get("availability", "")).lower()
                        if "instock" in av:
                            return "available", "Product-specific JSON-LD reports InStock"
                        if "outofstock" in av or "soldout" in av:
                            return "out_of_stock", "Product-specific JSON-LD reports OutOfStock"
    return None, None

def classify(html):
    context = product_context(html)
    if not context:
        return "unknown", None, "PS5 Pro product text not found in fetched page HTML"
    price = price_from(context)
    strong, detail = structured_status(html)
    if strong:
        return strong, price, detail
    low = context.lower()
    out_words = ("out of stock", "sold out", "currently unavailable", "not available online", "no stock available")
    buy_words = ("add to cart", "add to trolley", "add to bag", "buy now", "available for delivery", "in stock")
    out_hit = any(x in low for x in out_words)
    buy_hit = any(x in low for x in buy_words)
    if out_hit and not buy_hit:
        return "out_of_stock", price, "Explicit out-of-stock wording in PS5 Pro page context"
    if buy_hit and not out_hit:
        return "available_unverified", price, "Purchase wording found; manual stock confirmation required"
    if out_hit and buy_hit:
        return "unknown", price, "Conflicting availability wording"
    return "unknown", price, "No clear PS5 Pro stock signal in fetched HTML"

def check_retailer(retailer):
    url = retailer["url"]
    allowed, reason = robots_allowed(url)
    if not allowed:
        return result(retailer, "blocked", None, reason, None, url)
    try:
        status, html, final_url = fetch(url, {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-NZ,en;q=0.9"
        })
        state, price, detail = classify(html)
        return result(retailer, state, price, detail, status, final_url)
    except urllib.error.HTTPError as e:
        state = "blocked" if e.code in (401, 403, 412, 429) else "unknown"
        return result(retailer, state, None, f"HTTP {e.code}; no bypass attempted", e.code, url)
    except Exception as e:
        return result(retailer, "unknown", None, f"Fetch failed: {type(e).__name__}", None, url)

def result(retailer, status, price, detail, http_status, url):
    return {
        "id": retailer["id"], "name": retailer["name"], "url": url,
        "status": status, "price": price, "detail": detail,
        "http_status": http_status, "checked_at": datetime.now(timezone.utc).isoformat()
    }

def send_alert(retailer):
    host = os.getenv("SMTP_HOST", "").strip()
    to_addr = os.getenv("ALERT_EMAIL", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip() or os.getenv("SMTP_USERNAME", "").strip()
    if not all((host, to_addr, sender)):
        print("Email skipped: SMTP secrets are not fully configured")
        return
    msg = EmailMessage()
    msg["Subject"] = f"PS5 Pro stock signal: {retailer['name']}"
    msg["From"] = sender
    msg["To"] = to_addr
    label = "CONFIRMED AVAILABLE" if retailer["status"] == "available" else "UNVERIFIED AVAILABILITY SIGNAL"
    msg.set_content(
        f"{label}\n\nRetailer: {retailer['name']}\nPrice shown: {retailer['price'] or 'Not detected'}\n"
        f"Details: {retailer['detail']}\nProduct page: {retailer['url']}\n\n"
        "Please verify stock and delivery/collection availability on the retailer website before paying or travelling."
    )
    port = int(os.getenv("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.starttls()
        username = os.getenv("SMTP_USERNAME", "")
        password = os.getenv("SMTP_PASSWORD", "")
        if username:
            smtp.login(username, password)
        smtp.send_message(msg)

def main():
    old = {}
    gist_id = os.getenv("GIST_ID", "").strip()
    token = os.getenv("GIST_TOKEN", "").strip()
    if not gist_id or not token:
        raise SystemExit("GIST_ID and GIST_TOKEN secrets are required")
    # Read prior state from the Gist to suppress repeat emails.
    req = urllib.request.Request(
        f"https://api.github.com/gists/{gist_id}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": UA}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            gist = json.loads(r.read().decode())
        old_text = gist.get("files", {}).get("state.json", {}).get("content", "{}")
        old_data = json.loads(old_text or "{}")
        old = {x.get("id"): x for x in old_data.get("retailers", [])}
    except Exception as e:
        print(f"Could not read prior Gist state: {type(e).__name__}; treating this as first run")
    results = []
    for retailer in RETAILERS:
        item = check_retailer(retailer)
        results.append(item)
        prev = old.get(retailer["id"], {}).get("status")
        if item["status"] in ("available", "available_unverified") and prev not in ("available", "available_unverified"):
            try:
                send_alert(item)
                print(f"Alert attempted for {retailer['name']}: {item['status']}")
            except Exception as e:
                print(f"Email failed for {retailer['name']}: {type(e).__name__}")
        # Small spacing between requests to avoid bursting requests at the same retailer host.
        time.sleep(1)
    payload = json.dumps({
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "retailers": results
    }, indent=2)
    body = json.dumps({"files": {"state.json": {"content": payload}}}).encode()
    update = urllib.request.Request(
        f"https://api.github.com/gists/{gist_id}",
        data=body,
        method="PATCH",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": UA
        }
    )
    with urllib.request.urlopen(update, timeout=20) as r:
        print(f"Gist updated: HTTP {r.status}")
    for item in results:
        print(f"{item['name']}: {item['status']} — {item['detail']}")

if __name__ == "__main__":
    main()
