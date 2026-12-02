"""IP Locator - Python backend (no extra packages needed).

Run:  python app.py
Open: http://localhost:5000
"""
import ipaddress
import json
import os
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", 5000))
UA = {"User-Agent": "ip-locator-app/1.0"}


def get_json(url, timeout=8):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# Each provider returns a normalized dict, or None if it failed.
def p_ipwho(ip):
    d = get_json(f"https://ipwho.is/{ip}")
    if d.get("success") is False:
        return None
    c = d.get("connection") or {}
    return dict(ip=d.get("ip"), city=d.get("city"), region=d.get("region"),
                postal=d.get("postal"), country=d.get("country"),
                lat=d.get("latitude"), lon=d.get("longitude"),
                timezone=(d.get("timezone") or {}).get("id"),
                isp=c.get("isp") or c.get("org"))


def p_ipapi(ip):
    d = get_json(f"https://ipapi.co/{ip}/json/" if ip else "https://ipapi.co/json/")
    if d.get("error"):
        return None
    return dict(ip=d.get("ip"), city=d.get("city"), region=d.get("region"),
                postal=d.get("postal"), country=d.get("country_name"),
                lat=d.get("latitude"), lon=d.get("longitude"),
                timezone=d.get("timezone"), isp=d.get("org"))


def p_geojs(ip):
    d = get_json(f"https://get.geojs.io/v1/ip/geo/{ip}.json" if ip
                 else "https://get.geojs.io/v1/ip/geo.json")
    if not d.get("latitude"):
        return None
    return dict(ip=d.get("ip"), city=d.get("city"), region=d.get("region"),
                postal="", country=d.get("country"),
                lat=float(d["latitude"]), lon=float(d["longitude"]),
                timezone=d.get("timezone"), isp=d.get("organization_name"))


def p_freeipapi(ip):
    d = get_json(f"https://freeipapi.com/api/json/{ip}")
    if not d.get("latitude"):
        return None
    return dict(ip=d.get("ipAddress"), city=d.get("cityName"),
                region=d.get("regionName"), postal=d.get("zipCode"),
                country=d.get("countryName"), lat=d.get("latitude"),
                lon=d.get("longitude"), timezone=d.get("timeZone"), isp="")


PROVIDERS = [p_ipwho, p_ipapi, p_geojs, p_freeipapi]


def reverse_geocode(lat, lon):
    try:
        q = urllib.parse.urlencode({"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 14})
        return get_json("https://nominatim.openstreetmap.org/reverse?" + q).get("display_name", "")
    except Exception:
        return ""


def lookup(ip):
    errors = []
    for p in PROVIDERS:
        try:
            res = p(ip)
            if res and res.get("lat") is not None:
                res["nearby_area"] = reverse_geocode(res["lat"], res["lon"])
                res["source"] = p.__name__
                return {"ok": True, "data": res}
            errors.append(f"{p.__name__}: no result")
        except Exception as e:
            errors.append(f"{p.__name__}: {e}")
    return {"ok": False, "error": "All location services failed.", "details": errors}


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/api/lookup":
            ip = urllib.parse.parse_qs(url.query).get("ip", [""])[0].strip()
            if ip:
                try:
                    ip = str(ipaddress.ip_address(ip))
                except ValueError:
                    return self.send(400, {"ok": False, "error": "Not a valid IP address. Example: 8.8.8.8"})
                a = ipaddress.ip_address(ip)
                if a.is_private or a.is_loopback or a.is_reserved:
                    return self.send(400, {"ok": False, "error": "Private/local IP addresses have no location. Use a public IP."})
            return self.send(200, lookup(ip))

        files = {"/": ("index.html", "text/html"),
                 "/style.css": ("static/style.css", "text/css"),
                 "/script.js": ("static/script.js", "application/javascript")}
        if url.path in files:
            name, ctype = files[url.path]
            with open(os.path.join(BASE, name), "rb") as fh:
                return self.send(200, fh.read(), ctype)
        self.send(404, "Not found", "text/plain")

    def log_message(self, fmt, *args):
        print("  ", fmt % args)


if __name__ == "__main__":
    print(f"IP Locator running -> http://localhost:{PORT}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
