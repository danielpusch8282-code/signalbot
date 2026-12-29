import json, os, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

KEY = os.environ["TWELVE_KEY"]
TOPIC = os.environ["NTFY_TOPIC"]
TEST = os.environ.get("TEST") == "true"

def get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read().decode()

def push(title, text):
    req = urllib.request.Request("https://ntfy.sh/" + TOPIC, data=text.encode(),
                                 headers={"Title": title, "Priority": "high"})
    urllib.request.urlopen(req, timeout=30)

def ema(values, alpha):
    out = [values[0]]
    for v in values[1:]:
        out.append(alpha * v + (1 - alpha) * out[-1])
    return out

query = urllib.parse.urlencode({"symbol": "XAU/USD", "interval": "15min",
                                "outputsize": 1000, "timezone": "UTC", "apikey": KEY})
data = json.loads(get("https://api.twelvedata.com/time_series?" + query))
if "values" not in data:
    raise SystemExit("Fehler von Twelve Data: " + str(data.get("message")))

now = datetime.now(timezone.utc)
bars = []
for v in reversed(data["values"]):
    t = datetime.fromisoformat(v["datetime"]).replace(tzinfo=timezone.utc)
    if t + timedelta(minutes=15) <= now:  # nur geschlossene Kerzen
        bars.append((t, float(v["high"]), float(v["low"]), float(v["close"])))

close = [b[3] for b in bars]
fast = ema(close, 2 / 21)
slow = ema(close, 2 / 51)
trend = ema(close, 2 / 201)

up, down, tr = [0.0], [0.0], [bars[0][1] - bars[0][2]]
for i in range(1, len(bars)):
    _, h, l, c = bars[i]
    diff = c - close[i - 1]
    up.append(max(diff, 0))
    down.append(max(-diff, 0))
    tr.append(max(h - l, abs(h - close[i - 1]), abs(l - close[i - 1])))
up, down, atr = ema(up, 1 / 14), ema(down, 1 / 14), ema(tr, 1 / 14)

if TEST:
    push("Signalbot Test", f"Verbindung steht. Gold: {close[-1]:.2f}")

history = get(f"https://ntfy.sh/{TOPIC}/json?poll=1&since=2h")

for i in (len(bars) - 2, len(bars) - 1):
    start = bars[i][0]
    end = start + timedelta(minutes=15)
    local = start.astimezone(ZoneInfo("Europe/Berlin"))
    if now - end > timedelta(minutes=30) or not 9 <= local.hour < 18:
        continue
    rsi = 100 * up[i] / (up[i] + down[i]) if up[i] + down[i] else 50
    c = close[i]
    if fast[i-1] <= slow[i-1] and fast[i] > slow[i] and c > trend[i] and 50 < rsi < 70:
        name, d = "LONG", 1
    elif fast[i-1] >= slow[i-1] and fast[i] < slow[i] and c < trend[i] and 30 < rsi < 50:
        name, d = "SHORT", -1
    else:
        continue
    stamp = local.strftime("%d.%m. %H:%M")
    if "Kerze " + stamp in history:
        continue
    dist = 1.5 * atr[i]
    push("XAUUSD " + name,
         f"Einstieg ca. {c:.2f}\nStop {c - d*dist:.2f}\nZiel {c + d*2*dist:.2f}\nKerze {stamp}")
