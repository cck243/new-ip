"""IP Locator - Python backend (standard library only, no pip install needed).

Run locally:  python app.py   ->  http://localhost:5000
Hosted (Render etc.): start command  python app.py   (PORT is read from the environment)
"""
import ipaddress
import json
import os
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", 5000))
UA = {"User-Agent": "Mozilla/5.0 (compatible; ip-locator-app/2.0)"}


def get_json(url, timeout=5):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def norm(ip=None, city=None, region=None, postal=None, country=None, cc=None,
         lat=None, lon=None, tz=None, isp=None):
    return dict(ip=ip, city=city, region=region, postal=postal, country=country,
                country_code=cc, lat=lat, lon=lon, timezone=tz, isp=isp)


# ---- Location providers (each returns a normalized dict or None) ----
def p_ipwho(ip):
    d = get_json(f"https://ipwho.is/{ip}")
    if d.get("success") is False:
        return None
    c = d.get("connection") or {}
    return norm(d.get("ip"), d.get("city"), d.get("region"), d.get("postal"),
                d.get("country"), d.get("country_code"), d.get("latitude"),
                d.get("longitude"), (d.get("timezone") or {}).get("id"),
                c.get("isp") or c.get("org"))


def p_ipapi_co(ip):
    d = get_json(f"https://ipapi.co/{ip}/json/" if ip else "https://ipapi.co/json/")
    if d.get("error"):
        return None
    return norm(d.get("ip"), d.get("city"), d.get("region"), d.get("postal"),
                d.get("country_name"), d.get("country_code"), d.get("latitude"),
                d.get("longitude"), d.get("timezone"), d.get("org"))


def p_ip_api(ip):
    f = "status,message,country,countryCode,regionName,city,zip,lat,lon,timezone,isp,query"
    d = get_json(f"http://ip-api.com/json/{ip}?fields={f}")
    if d.get("status") != "success":
        return None
    return norm(d.get("query"), d.get("city"), d.get("regionName"), d.get("zip"),
                d.get("country"), d.get("countryCode"), d.get("lat"), d.get("lon"),
                d.get("timezone"), d.get("isp"))


def p_ipinfo(ip):
    d = get_json(f"https://ipinfo.io/{ip}/json" if ip else "https://ipinfo.io/json")
    if d.get("error") or not d.get("loc"):
        return None
    lat, lon = d["loc"].split(",")
    return norm(d.get("ip"), d.get("city"), d.get("region"), d.get("postal"),
                d.get("country"), d.get("country"), float(lat), float(lon),
                d.get("timezone"), d.get("org"))


def p_geojs(ip):
    d = get_json(f"https://get.geojs.io/v1/ip/geo/{ip}.json" if ip
                 else "https://get.geojs.io/v1/ip/geo.json")
    if not d.get("latitude"):
        return None
    return norm(d.get("ip"), d.get("city"), d.get("region"), "", d.get("country"),
                d.get("country_code"), float(d["latitude"]), float(d["longitude"]),
                d.get("timezone"), d.get("organization_name"))


def p_freeipapi(ip):
    d = get_json(f"https://freeipapi.com/api/json/{ip}")
    if not d.get("latitude"):
        return None
    return norm(d.get("ipAddress"), d.get("cityName"), d.get("regionName"),
                d.get("zipCode"), d.get("countryName"), d.get("countryCode"),
                d.get("latitude"), d.get("longitude"), d.get("timeZone"), "")


PROVIDERS = [p_ipwho, p_ip_api, p_ipinfo, p_ipapi_co, p_geojs, p_freeipapi]


def reverse_geocode(lat, lon):
    try:
        q = urllib.parse.urlencode({"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 14})
        return get_json("https://nominatim.openstreetmap.org/reverse?" + q, timeout=4).get("display_name", "")
    except Exception:
        return ""


def lookup(ip):
    errors = []
    for p in PROVIDERS:
        try:
            res = p(ip)
            if res and res.get("lat") is not None and res.get("lon") is not None:
                res["nearby_area"] = reverse_geocode(res["lat"], res["lon"])
                res["source"] = p.__name__[2:]
                return {"ok": True, "data": res}
            errors.append(f"{p.__name__}: no result")
        except Exception as e:
            errors.append(f"{p.__name__}: {e}")
    return {"ok": False, "error": "The location services did not respond.", "details": errors}


def is_public(a):
    return not (a.is_private or a.is_loopback or a.is_reserved or a.is_link_local
                or a.is_multicast or a.is_unspecified)


STATIC = {"/": ("index.html", "text/html"),
          "/style.css": ("static/style.css", "text/css"),
          "/script.js": ("static/script.js", "application/javascript")}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def send(self, code, body=b"", ctype="application/json", head=False):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def visitor_ip(self):
        xff = self.headers.get("X-Forwarded-For", "")
        cand = xff.split(",")[0].strip() if xff else self.client_address[0]
        try:
            a = ipaddress.ip_address(cand)
            return str(a) if is_public(a) else ""
        except ValueError:
            return ""

    def route(self, head=False):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/api/lookup":
            ip = urllib.parse.parse_qs(url.query).get("ip", [""])[0].strip()
            if not ip:
                ip = self.visitor_ip()          # "my IP"
            else:
                try:
                    a = ipaddress.ip_address(ip)
                except ValueError:
                    return self.send(400, {"ok": False, "validation": True,
                                           "error": "That is not a valid IP address. Example: 8.8.8.8"}, head=head)
                if not is_public(a):
                    return self.send(400, {"ok": False, "validation": True,
                                           "error": "Private or local IP addresses have no location. Try a public IP."}, head=head)
                ip = str(a)
            return self.send(200, lookup(ip), head=head)
        if url.path == "/health":
            return self.send(200, {"status": "ok"}, head=head)
        if url.path == "/favicon.ico":
            return self.send(204, b"", "image/x-icon", head=head)
        if url.path in STATIC:
            name, ctype = STATIC[url.path]
            with open(os.path.join(BASE, name), "rb") as fh:
                return self.send(200, fh.read(), ctype, head=head)
        self.send(404, "Not found", "text/plain", head=head)

    def do_GET(self):
        self.route()

    def do_HEAD(self):
        self.route(head=True)

    def log_message(self, fmt, *args):
        print("  ", fmt % args, flush=True)


if __name__ == "__main__":
    print(f"IP Locator running -> http://localhost:{PORT}  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
