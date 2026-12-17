"""Message every buyer who bought a SIGN, once: thank them, show them 5 similar
signs we already have listed, and hand them a private coupon.

WHAT CHANGED 2026-12-17 (Ray's direction)
    The old note asked buyers to reply with what they hunt for. Ray wants the
    McDonald's move instead: show them what is already on the shelf, because
    they probably never saw it, and give them a reason to buy now.

WHY 5 PICKS
    eBay lets a member message carry at most 5 attached photos, so 5 is the
    most we can show with a picture each. It also fits well inside the
    2,000-character message limit with a link per sign, and a short list
    converts better than a long one - a buyer picks from 5, but skims past 15.

HOW PICKS ARE CHOSEN
    Repeat buyers cluster by SUBJECT, not brand (one bought 6 pin-ups across
    5 brands; one bought 3 ballplayers on 3 teams). So a pick scores first on
    sharing the order's theme, then on shared distinctive words in the title
    (MARILYN, SMOKEY, TEXACO, YOSEMITE...). Never the sign they just bought,
    never an identical-title duplicate of it, never an auction, and at most 2
    colour variants of the same design so the list is not 5 copies of one sign.

THE OFFER
    DYNAMITEVIP: private coupon (not shown on listings), $10 off an order of
    $125+, one use per buyer, runs to Dec 31 2027. Plus the bundle discount
    that already runs store-wide (10% off 2 signs, 15% off 3).

SIGNS ONLY / NEVER TWICE / STAYS ON EBAY
    Unchanged: buyers of game lots are skipped, thanked.json stops duplicate
    messages (30-day cooldown per buyer), and the copy only ever links to
    ebay.com - no website, email or phone number.

Run with no args for a dry run (prints exactly what would be sent).
Run with --apply to actually send.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time

import ebay_client as _c


class _Ebay:
    """Adapter onto the repo's ebay_client, which is the same Trading API
    wrapper with a different name and no timeout argument (it retries with
    backoff instead)."""
    xe = staticmethod(_c.xe)
    specifics_xml = staticmethod(_c.specifics_xml)

    @staticmethod
    def trading(name, inner, timeout=None):
        return _c.call(name, inner)


ebay = _Ebay()

STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thanked.json")
LOOKBACK_DAYS = 7          # orders newer than this are considered.
                           # thanked.json is what prevents duplicates, not
                           # this window.
BUYER_COOLDOWN_DAYS = 30
STORE = "dynamitedealshop"
COUPON_CODE = "DYNAMITEVIP"
COUPON_LINE = (f"Your thank-you coupon: enter code {COUPON_CODE} at checkout for "
               "$10 off your next sign. Good for one use through Dec 31, 2027.")
BUNDLE_LINE = ("Grabbing more than one? The bundle discount comes off on its own "
               "at checkout - 10% off 2 signs, 15% off 3.")
PICKS = 5                  # eBay caps a member message at 5 photos
MAX_PER_DESIGN = 2         # colour variants of one design allowed in a list
BODY_LIMIT = 2000

SIGN_CATEGORIES = {
    "35684",    # Gas & Oil > Merch & Memorabilia > Signs
    "10806",    # Signs > Original > 1930-69
    "10805",    # Signs > Reproduction
    "10809",    # Soda > Orange Crush
    "35698",    # Signs (other)
    "50130",    # Signs
    "259104",
    "183454",
}
SIGN_WORDS = re.compile(r"\b(sign|porcelain|pump plate|plate)\b", re.I)
NOT_SIGN = re.compile(r"\b(ps[1-5]|playstation|nintendo|xbox|wii|game lot|comic|"
                      r"trading card|pokemon card)\b", re.I)

# Most specific first: "TEXACO MARINE MOTOR OIL POPEYE" is a Popeye sign to a
# collector, not a marine sign, so CARTOON has to be tested before MARINE.
# Third field: the store-search keywords behind the "see them all" link
# (eBay reads "(a,b)" as a OR b).
THEMES = [
    ("pin-up and cheesecake signs",
     r"pin.?up|marilyn|monroe|playboy|bettie|betty page|burlesque|cheesecake",
     "(marilyn,pinup,pin up)"),
    ("cartoon character signs",
     r"mickey(?!\s+mantle)|minnie|disney|popeye|donald duck|betty boop|koko|snoopy|gumby|"
     r"felix|olive oyl|clown|peanuts|charlie brown|batman",
     ""),
    ("racing and NASCAR signs",
     r"nascar|stock car|speedway|daytona|talladega|darlington|racing|grand national",
     "(nascar,racing,speedway)"),
    ("national park and outdoors signs",
     r"national park|state park|provincial park|forest service|park service|"
     r"ranger|yellowstone|yosemite|glacier national|grand canyon|wildlife|"
     r"fish.{0,3}wildlife|smokey|bigfoot|pacific crest|joshua tree|redwood",
     "(smokey,park,bigfoot)"),   # before sports: Smokey "CUBS" are bears
    ("vintage baseball and sports signs",
     r"baseball|ballpark|yankees\b|dodger|red ?sox|redlegs|\breds\b|cardinals|"
     r"braves|\bcubs\b|tigers|pirates|phillies|orioles|\bmets\b|\bgiants\b|"
     r"indians|senators|athletics|white sox|brewers|negro league|"
     r"mantle|maris|ted williams|jackie robinson|babe ruth|dimaggio|musial|gehrig|"
     r"hall of fame|world series|cooperstown|quaker bread|"
     r"football|\bnfl\b|\bmlb\b|\bnba\b|basketball|hockey|\bnhl\b",
     "(baseball,yankees,sox,dodgers,football)"),
    ("motorcycle and biker signs",
     r"harley|davidson|motorcycle|biker|david mann|easyrider|indian motocycle|"
     r"indian motorcycle|knucklehead|panhead",
     "(biker,david mann,motorcycle)"),
    ("hunting and fishing signs",
     r"hunt|fishing|winchester|remington|\bduck\b|bait|tackle|sportsman|"
     r"shotgun|outdoorsman|trout|angler|colt|ruger|marlin|firearms|revolver",
     "(hunting,fishing,winchester,colt,ruger,marlin)"),
    ("aviation signs",
     r"aviation|aircraft|airplane|flying tiger|p-?40|pilot|airway|aero|airline",
     "(aviation,aircraft,airline)"),
    ("marine and boating signs",
     r"marine|outboard|nautical|\byacht\b|boating|mail port|ship.?s wheel",
     "(marine,outboard,boat)"),
    ("soda and beverage signs",
     r"orange crush|coca.?cola|\bcoke\b|pepsi|\bsoda\b|root beer|7.?up|"
     r"dr pepper|nehi|moxie",
     "(coca cola,pepsi,soda)"),
    ("farm and tractor signs",
     r"john deere|farmall|tractor|allis.?chalmers|international harvester|"
     r"massey|agricultur|farmers",
     "(tractor,farm,john deere)"),
    ("knife and blade advertising signs",
     r"case xx|\bknives\b|\bknife\b|cutlery|\bblade\b",
     "(knife,knives,case xx)"),
    ("vintage gas and oil signs",
     r"texaco|sinclair|mobil|shell|gulf|esso|standard oil|sunoco|conoco|phillips|"
     r"gasoline|motor oil|pump plate|filling station|service station|petroleum|"
     r"\bgas\b|\boil\b",
     "(texaco,gasoline,motor oil,pump plate)"),
]
THEMES = [(label, re.compile(rx, re.I), kw) for label, rx, kw in THEMES]
GENERIC = "12-inch porcelain signs"

STOP = set("""VINTAGE PORCELAIN SIGN SIGNS ENAMEL METAL MAN CAVE GARAGE DECOR WALL
THE AND OF A AN FOR WITH IN ON TO AT BY 12 8 12" 8" INCH STATION GAS OIL PUMP PLATE
ADVERTISING AD OLD ANTIQUE RARE ORIGINAL LOT SHOP STORE DEALER SERVICE""".split())
COLOURS = set("""RED BLUE GREEN YELLOW ORANGE PINK PURPLE BLACK WHITE BROWN NAVY
TANGERINE CHARCOAL GRAY GREY TEAL GOLD SILVER CREAM IVORY MAROON TAN AQUA LIME""".split())


def theme_for(title):
    for label, rx, _ in THEMES:
        if rx.search(title):
            return label
    return GENERIC


def theme_kw(theme):
    for label, _, kw in THEMES:
        if label == theme:
            return kw
    return ""


def words(title):
    w = re.findall(r"[A-Z0-9][A-Z0-9'&-]*", title.upper())
    return {x.strip("'") for x in w
            if x not in STOP and x not in COLOURS and not re.fullmatch(r"(18|19|20)\d\d", x)
            and len(x) > 1}


def same_design(a, b):
    """Two titles are the same design (colour variants, re-titled restocks)
    when most of their distinctive words overlap."""
    wa, wb = words(a), words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.5


# ---------------------------------------------------------------- inventory

def active_signs():
    """Every live fixed-price sign: id, title, price, photo."""
    out, page = [], 1
    while True:
        ack, res, _ = ebay.trading(
            "GetMyeBaySelling",
            "<ActiveList><Include>true</Include><Pagination><EntriesPerPage>200"
            f"</EntriesPerPage><PageNumber>{page}</PageNumber></Pagination></ActiveList>"
            "<DetailLevel>ReturnAll</DetailLevel>", timeout=150)
        if ack not in ("Success", "Warning"):
            print(f"GetMyeBaySelling {ack}", flush=True)
            break
        block = re.search(r"<ActiveList>(.*)</ActiveList>", res, re.S)
        block = block.group(1) if block else ""
        for it in re.findall(r"<Item>(.*?)</Item>", block, re.S):
            g = lambda t: (lambda m: html.unescape(m.group(1)) if m else "")(
                re.search(rf"<{t}[^>]*>(.*?)</{t}>", it, re.S))
            if g("ListingType") == "Chinese":
                continue
            title = g("Title")
            if not SIGN_WORDS.search(title) or NOT_SIGN.search(title):
                continue
            pic = g("GalleryURL")
            pic = re.sub(r"s-l\d+\.", "s-l500.", pic) if pic else ""
            try:
                price = float(g("CurrentPrice") or 0)
            except ValueError:
                price = 0.0
            out.append({"id": g("ItemID"), "title": re.sub(r"\s+", " ", title).strip(),
                        "price": price, "pic": pic})
        tot = int((re.search(r"<TotalNumberOfPages>(\d+)", block) or ["", "1"])[1])
        if page >= tot:
            break
        page += 1
    return out


def picks_for(bought, inventory, n=PICKS):
    """bought: [(item_id, title)] from the order."""
    bought_ids = {i for i, _ in bought}
    bought_titles = {re.sub(r"\s+", " ", t).strip().upper() for _, t in bought}
    theme = theme_for(" ".join(t for _, t in bought))
    want = set().union(*(words(t) for _, t in bought)) if bought else set()
    scored = []
    for it in inventory:
        if it["id"] in bought_ids or it["title"].upper() in bought_titles:
            continue
        s = 10 if (theme != GENERIC and theme_for(it["title"]) == theme) else 0
        s += 3 * len(want & words(it["title"]))
        if s == 0:
            continue
        scored.append((s, int(it["id"]), it))   # newer listing wins a tie
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    out = []
    for _, _, it in scored:
        if sum(same_design(it["title"], p["title"]) for p in out) >= MAX_PER_DESIGN:
            continue
        out.append(it)
        if len(out) == n:
            break
    if len(out) < n:
        # Thin theme (one knife sign in the store): top up with the newest
        # listings so the buyer still sees a full row of fresh stock.
        have = {p["id"] for p in out}
        for it in sorted(inventory, key=lambda x: int(x["id"]), reverse=True):
            if len(out) == n:
                break
            if it["id"] in have or it["id"] in bought_ids or it["title"].upper() in bought_titles:
                continue
            if sum(same_design(it["title"], p["title"]) for p in out) >= MAX_PER_DESIGN:
                continue
            out.append(it); have.add(it["id"])
    return theme, out


# ---------------------------------------------------------------- message

def short_title(title, n=64):
    t = re.sub(r"\s+", " ", title).strip()
    return t if len(t) <= n else t[:n - 3].rstrip() + "..."


def body_for(title, theme, picks):
    kw = theme_kw(theme)
    see_all = (f"https://www.ebay.com/sch/i.html?_ssn={STORE}&_nkw={kw.replace(' ', '+')}"
               if kw else f"https://www.ebay.com/str/{STORE}")
    lines = [
        f"Thank you for your order! Your {short_title(title)} ships within one "
        "business day.",
        "",
    ]
    if picks:
        lines += [f"Since you picked that one, here are {len(picks)} more from our "
                  "shelves you may not have spotted (photos attached, same order):", ""]
        for n, p in enumerate(picks, 1):
            price = f" - ${p['price']:.2f}" if p["price"] else ""
            lines += [f"{n}. {short_title(p['title'], 70)}{price}",
                      f"https://www.ebay.com/itm/{p['id']}", ""]
    lines += [COUPON_LINE, "", BUNDLE_LINE, "",
              f"See all of our {theme if theme != GENERIC else 'signs'}:", see_all, "",
              "Thanks again,", "Dynamite Deal Shop"]
    text = "\n".join(lines)
    if len(text) > BODY_LIMIT and len(picks) > 1:
        return body_for(title, theme, picks[:-1])
    return text


# ---------------------------------------------------------------- orders

def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"orders": [], "buyers": {}}


def save_state(s):
    json.dump(s, open(STATE, "w"), indent=1)


def recent_orders(days):
    end = dt.datetime.utcnow()
    start = end - dt.timedelta(days=days)
    out, page = [], 1
    while True:
        xml = (f"<CreateTimeFrom>{start:%Y-%m-%dT%H:%M:%S}.000Z</CreateTimeFrom>"
               f"<CreateTimeTo>{end:%Y-%m-%dT%H:%M:%S}.000Z</CreateTimeTo>"
               "<OrderStatus>All</OrderStatus><DetailLevel>ReturnAll</DetailLevel>"
               f"<Pagination><EntriesPerPage>100</EntriesPerPage>"
               f"<PageNumber>{page}</PageNumber></Pagination>")
        ack, res, _ = ebay.trading("GetOrders", xml, timeout=150)
        if ack not in ("Success", "Warning"):
            print(f"GetOrders {ack}", flush=True)
            break
        for o in re.findall(r"<Order>(.*?)</Order>", res, re.S):
            g = lambda t, d="": (lambda m: html.unescape(m.group(1)) if m else d)(
                re.search(rf"<{t}[^>]*>(.*?)</{t}>", o, re.S))
            if g("OrderStatus") in ("Cancelled", "Inactive"):
                continue
            items = [(html.unescape(i), html.unescape(t)) for i, t in
                     re.findall(r"<ItemID>(.*?)</ItemID>.*?<Title>(.*?)</Title>", o, re.S)]
            out.append({"order": g("OrderID"), "buyer": g("BuyerUserID"),
                        "created": g("CreatedTime"), "items": items})
        tot = int((re.search(r"<TotalNumberOfPages>(\d+)", res) or ["", "1"])[1])
        if page >= tot:
            break
        page += 1
    return out


_CAT = {}


def is_sign(item_id, title):
    """Both the category AND the title have to look like a sign."""
    if not SIGN_WORDS.search(title):
        return False
    if item_id not in _CAT:
        ack, xml, _ = ebay.trading(
            "GetItem", f"<ItemID>{item_id}</ItemID><DetailLevel>ReturnAll</DetailLevel>",
            timeout=90)
        m = re.search(r"<PrimaryCategory><CategoryID>(\d+)", xml)
        _CAT[item_id] = m.group(1) if m else None
    return _CAT[item_id] in SIGN_CATEGORIES


def send(item_id, buyer, text, picks):
    media = "".join(
        f"<MessageMedia><MediaURL>{ebay.xe(p['pic'])}</MediaURL>"
        f"<MediaName>{n}</MediaName></MessageMedia>"
        for n, p in enumerate(picks[:PICKS], 1) if p.get("pic"))
    def _go(with_media):
        return ebay.trading(
            "AddMemberMessageAAQToPartner",
            f"<ItemID>{item_id}</ItemID><MemberMessage>"
            "<Subject>Thank you for your order - a few more for you</Subject>"
            f"<Body>{ebay.xe(text)}</Body>"
            "<QuestionType>General</QuestionType>"
            f"<RecipientID>{ebay.xe(buyer)}</RecipientID>"
            "<EmailCopyToSender>false</EmailCopyToSender>"
            f"{media if with_media else ''}</MemberMessage>", timeout=90)
    ack, res, errs = _go(bool(media))
    if media and any(e[0] == "Error" for e in errs):
        # Photos are a bonus; the links carry the message. Never lose the
        # whole note because eBay refused an attachment.
        print(f"    photos refused ({errs[0][1]}: {errs[0][2][:70]}) - sending text only",
              flush=True)
        ack, res, errs = _go(False)
    return ack, res, errs


def run(apply=False):
    st = load_state()
    seen = set(st["orders"])
    now = dt.datetime.utcnow()
    orders = recent_orders(LOOKBACK_DAYS)
    print(f"orders in the last {LOOKBACK_DAYS} days: {len(orders)}", flush=True)
    inventory = None
    sent = skipped = 0
    for o in sorted(orders, key=lambda x: x["created"]):
        if o["order"] in seen:
            continue
        last = st["buyers"].get(o["buyer"])
        if last:
            age = (now - dt.datetime.strptime(last, "%Y-%m-%dT%H:%M:%S")).days
            if age < BUYER_COOLDOWN_DAYS:
                print(f"  skip {o['buyer'][:4]}*** - messaged {age}d ago", flush=True)
                st["orders"].append(o["order"]); skipped += 1
                continue
        signs = [(i, t) for i, t in o["items"] if is_sign(i, t)]
        if not signs:
            print(f"  skip {o['order']} - no signs in this order "
                  f"({o['items'][0][1][:40] if o['items'] else 'empty'})", flush=True)
            st["orders"].append(o["order"]); skipped += 1
            continue
        if inventory is None:
            inventory = active_signs()
            print(f"live signs to recommend from: {len(inventory)}", flush=True)
        item_id, title = signs[0]
        theme, picks = picks_for(signs, inventory)
        text = body_for(title, theme, picks)
        picks = picks[:text.count("https://www.ebay.com/itm/")]
        if not apply:
            print(f"\n  WOULD SEND to {o['buyer'][:4]}***  order {o['order']}")
            print(f"  theme: {theme}  ({len(signs)} sign(s) in order, "
                  f"{len(picks)} picks, {len(text)} chars)")
            for p in picks:
                print(f"    photo: {p['pic']}")
            print("  " + text.replace("\n", "\n  "), flush=True)
            st["buyers"][o["buyer"]] = now.strftime("%Y-%m-%dT%H:%M:%S")
            sent += 1
            continue
        ack, res, errs = send(item_id, o["buyer"], text, picks)
        hard = [e for e in errs if e[0] == "Error"]
        if hard:
            print(f"  FAIL {o['order']} {hard[0][1]}: {hard[0][2][:90]}", flush=True)
            continue
        sent += 1
        st["orders"].append(o["order"])
        st["buyers"][o["buyer"]] = now.strftime("%Y-%m-%dT%H:%M:%S")
        print(f"  SENT to {o['buyer'][:4]}***  [{theme}]  {len(picks)} picks  "
              f"order {o['order']}", flush=True)
        time.sleep(0.6)
    if apply:
        save_state(st)
    print(f"\nsent {sent} | skipped {skipped}")


if __name__ == "__main__":
    run("--apply" in sys.argv)
