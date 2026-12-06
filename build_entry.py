#!/usr/bin/env python3
"""Build the ni32-r3-c cinematic magazine mosaic (1024x1024 PNG).

Saturday 5 December 2026 in one picture: a big cinematic hero (Kyiv dam
strike), three large cards, five medium cards and six narrow cards in a
mosaic gradient, a solid bright world map with numbered pins, an ALSO TODAY
panel of 28 briefs (each with its own source), an explicit date-check strip
and a UTC timeline spine. 42 distinct dated stories, zero duplicates.

Design differences vs the R2A-fixed front page (the baseline this must
beat): magazine mosaic instead of newspaper grid; Ukraine leads (9/14 fresh
Top LB lead Ukraine, 0/14 lead Gambia); Fujian is OUT of the cards entirely
(fire began Fri 4 Dec 23:50 CST - it lives only in the date-check strip);
Gaza uses the Saturday-wave figure (12 camps, 4,000+ people - the 103,630
tents / 220,000+ is the cumulative three-wave total since 7 Nov, not the
Saturday wave); Tianwen-2 / Machado / Nauru / Errol Musk are promoted to
cards; every brief carries its own source; every card carries a category
kicker; stat strip numbers carry their card numbers as superscripts.

Deterministic: no random, no time, no network. Any text that does not fit
fails the build loudly instead of truncating silently. Scene luminance and
pin-to-anchor distance are guarded (a scene that is too dark or a pin that
drifted too far fails the build).
"""
import glob
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
OUT = os.path.join(HERE, "entry.png")

W = H = 1024

# --- palette: navy/maroon masthead + cream paper + red accent --------------
PAPER = (247, 241, 227)
PAPER_DK = (238, 229, 208)
NAVY = (27, 42, 74)
MAROON = (142, 31, 47)
CRIMSON = (192, 57, 43)
GOLD = (201, 162, 39)
INK = (24, 24, 22)
GREY = (90, 86, 76)
CARD_BG = (255, 253, 246)
CARD_LINE = (205, 192, 160)
OCEAN = (215, 232, 240)
LAND = (240, 223, 174)
LAND_LINE = (190, 168, 120)
WHITE = (255, 255, 255)

F_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
F_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
F_SANSB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# Scene luminance floor: a card scene darker than this fails the build.
# (Riyadh is a night scene; its explosion band must still clear the floor.
# The floor is 70 because the navy sky dominates the mean even with the
# explosion in frame - the visual crop check is the real guard for it.)
MIN_LUMINANCE = 70
WARN_LUMINANCE = 95


def font(path, size):
    return ImageFont.truetype(path, size)


def text_w(draw, s, fnt):
    return draw.textlength(s, font=fnt)


def wrap(draw, s, fnt, max_w):
    """Greedy word wrap; returns list of lines. Raises if a word is too wide."""
    words = s.split()
    lines, cur = [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if text_w(draw, trial, fnt) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            if text_w(draw, wd, fnt) > max_w:
                raise SystemExit("WORD TOO WIDE: %r (font %s)" % (wd, fnt.size))
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def fit_lines(draw, s, fnt, max_w, max_lines, what):
    """Wrap text; fail loudly if it needs more than max_lines lines."""
    lines = wrap(draw, s, fnt, max_w)
    if len(lines) > max_lines:
        raise SystemExit("TRUNCATED %s: %d lines > %d: %r" % (what, len(lines), max_lines, s))
    return lines


def draw_lines(draw, lines, x, y, fnt, fill, lh, align="left", box_w=None):
    for ln in lines:
        if align == "center":
            draw.text((x + (box_w - text_w(draw, ln, fnt)) / 2, y), ln, font=fnt, fill=fill)
        else:
            draw.text((x, y), ln, font=fnt, fill=fill)
        y += lh
    return y


def check_margin(x0, y0, x1, y1, what, lo=2):
    """Every text box must keep >=lo px from the page edge."""
    if x0 < lo or y0 < lo or x1 > W - lo or y1 > H - lo:
        raise SystemExit("EDGE VIOLATION %s: (%.1f,%.1f)-(%.1f,%.1f)" % (what, x0, y0, x1, y1))


def load_scene(name, target_w, target_h, focus_y=0.5, brighten=1.0):
    """Center-crop an AI-drawn scene to the art slot, quantize to a flat
    palette so the final PNG stays small, and return it at slot size.
    Sorted glob + fail on ambiguity: the file picked must be deterministic."""
    paths = sorted(glob.glob(os.path.join(ASSETS, "media-generation-scene-%s-*.webp" % name)))
    if not paths:
        raise SystemExit("MISSING SCENE: %s" % name)
    if len(paths) > 1:
        raise SystemExit("AMBIGUOUS SCENE %s: %d files" % (name, len(paths)))
    im = Image.open(paths[0]).convert("RGB")
    sw, sh = im.size
    want = target_w / target_h
    have = sw / sh
    if have > want:  # too wide: crop sides
        nw = int(sh * want)
        x0 = (sw - nw) // 2
        im = im.crop((x0, 0, x0 + nw, sh))
    else:  # too tall: crop a horizontal band around focus_y
        nh = int(sw / want)
        cy = int(sh * focus_y)
        y0 = min(max(cy - nh // 2, 0), sh - nh)
        im = im.crop((0, y0, sw, y0 + nh))
    im = im.resize((target_w, target_h), Image.LANCZOS)
    if brighten != 1.0:
        from PIL import ImageEnhance
        im = ImageEnhance.Brightness(im).enhance(brighten)
    im = im.quantize(colors=96, method=Image.Quantize.MEDIANCUT).convert("RGB")
    return im


def mean_luminance(im):
    g = im.convert("L")
    px = list(g.getdata())
    return sum(px) / len(px)


# --- data: 14 cards, 28 briefs = 42 distinct dated stories -----------------
# Card fields: n, scene, focus_y, kicker, headline, body, badge, tag, source,
# why (only hero + large cards). focus_y picks the horizontal band of the
# 3:2 scene that lands in the slot; every value below was chosen after
# looking at the source scene.
CARDS = [
    dict(n=1, scene="kyiv", fy=0.5, kicker="UKRAINE · WAR",
         headline="Russia hits Kyiv and a Dnipro dam",
         body=("Overnight strikes kill 12 across Ukraine; 25 cruise missiles "
               "and 123 drones launched, Kaniv dam shut."),
         badge="12 KILLED", tag="CONFIRMED", source="Reuters",
         why="The dam strike turns a nightly barrage into an infrastructure war."),
    dict(n=2, scene="forthood", fy=0.5, kicker="US · JUSTICE",
         headline="Firing squad executes Fort Hood gunman",
         body=("Nidal Hasan is executed at 13:17 CT by a 14-soldier squad - "
               "the first US military execution since 1961."),
         badge="FIRST SINCE 1961", tag="OFFICIAL", source="US Army",
         why="65 years after the last military execution, the Army carries out its sentence."),
    dict(n=3, scene="gambia", fy=0.55, kicker="GAMBIA · ELECTION",
         headline="Gambia votes with marbles",
         body=("1,146,474 voters cast marbles into drums at 1,773 stations; "
               "polls 08:00-17:00 GMT; no result yet."),
         badge="1.15M VOTERS", tag="CONFIRMED", source="Reuters / IEC",
         why="Marbles, not paper - Gambia's ballot will decide a third term for Barrow."),
    dict(n=4, scene="rekodiq", fy=0.5, kicker="PAKISTAN · ATTACK",
         headline="Siege ends at Reko Diq copper mine",
         body=("Gunmen seize ~30 workers; 8 executed (1 Australian, 2 South "
               "African, 5 Pakistani); 7 killed, 1,251 evacuated."),
         badge="8 EXECUTED", tag="CONFIRMED", source="CNN / AP"),
    dict(n=5, scene="riyadh", fy=0.30, brighten=1.45, kicker="SAUDI ARABIA · WAR",
         headline="Houthi missile at Riyadh shot down",
         body=("Coalition intercepts a missile over Riyadh and a drone in the "
               "south; a Farasan pier was hit, no casualties."),
         badge="3RD NIGHT", tag="OFFICIAL", source="Saudi coalition"),
    dict(n=6, scene="tanker", fy=0.5, kicker="GULF · SHIPPING",
         headline="Tanker struck off Fujairah; 33 crew safe",
         body=("MT Desh Viraat is hit at anchor off Fujairah, 04:56 UTC; fire "
               "out, all 33 Indian crew safe."),
         badge="33 SAFE", tag="REPORTED", source="UKMTO"),
    dict(n=7, scene="tianwen2", fy=0.60, kicker="CHINA · SPACE",
         headline="Tianwen-2 grabs first asteroid samples",
         body=("Tianwen-2 touches asteroid Kamo'oalewa at 03:59 UTC, grabs its "
               "first samples and lifts off; Earth return late 2027."),
         badge="03:59 UTC", tag="CONFIRMED", source="CNSA"),
    dict(n=8, scene="machado", fy=0.55, kicker="VENEZUELA · POLITICS",
         headline="Stones thrown at Machado convoy",
         body=("Stones pelt Machado's convoy leaving Lara for a Guanare "
               "pilgrimage; no injuries; first threat since October."),
         badge="NO INJURIES", tag="CONFIRMED", source="Reuters"),
    dict(n=9, scene="gaza", fy=0.5, kicker="GAZA · STORM",
         headline="Storm floods 12 Gaza camps",
         body=("A new storm swamps 12 camps, hitting 4,000+ people; WHO counts "
               "570 meningitis cases."),
         badge="12 CAMPS", tag="REPORTED", source="Al Jazeera / WHO"),
    dict(n=10, scene="btc", fy=0.5, kicker="MARKETS · CRYPTO",
         headline="Bitcoin crashes to $40,833",
         body=("Bitcoin hits $40,833 at 13:09 UTC, lowest since Jan 2024; "
               "recovers to ~$43,300 by 21:08 UTC."),
         badge="$40,833 LOW", tag="CONFIRMED", source="Reuters / TradingView"),
    dict(n=11, scene="doha", fy=0.5, kicker="QATAR · DIPLOMACY",
         headline="Doha Forum opens amid Gulf tensions",
         body=("24th Doha Forum opens: 6,750 delegates from 126 countries; "
               "Guterres and Lavrov attend."),
         badge="6,750 DELEGATES", tag="OFFICIAL", source="QNA"),
    dict(n=12, scene="hadjar", fy=0.5, kicker="ABU DHABI · F1",
         headline="Hadjar takes maiden F1 pole",
         body=("Hadjar takes his first pole in 1:23.956, ahead of Antonelli by "
               "0.117s; Russell third."),
         badge="1:23.956", tag="OFFICIAL", source="FIA"),
    dict(n=13, scene="errolmusk", fy=0.72, kicker="ROME · HEALTH",
         headline="Musk's father in ICU in Rome",
         body=("Errol Musk, 80, in ICU in Rome after a suspected mini-stroke; "
               "hospital says he is out of danger."),
         badge="ICU IN ROME", tag="CONFIRMED", source="Reuters"),
    dict(n=14, scene="nauru", fy=0.5, kicker="NAURU · HEALTH",
         headline="Nauru orders HIV tests for Fiji arrivals",
         body=("Fiji arrivals must show an HIV test or be screened within 48 "
               "hours; WHO objects."),
         badge="WHO OBJECTS", tag="CONFIRMED", source="AFP"),
]

# Brief fields: n, place, text, source. All dated Saturday 5 Dec 2026 (UTC).
# Every brief carries its own source tag (14/14 Top LB do; R2A did not).
BRIEFS = [
    (15, "MAN UTD", "Bus blocked 3h; Cunha 8', 10' seal 3-1 win.", "Reuters"),
    (16, "CHELSEA", "3-0 Liverpool: Caicedo 17', Emegha 82', Estevao 87'", "Reuters"),
    (17, "BARCELONA", "4-1 Celta: Raphinha brace, 100th Barca goal.", "Reuters"),
    (18, "BRENTFORD", "1-1 Man City: Thiago 88' cancels Haaland pen.", "Reuters"),
    (19, "HULL", "2-0 Bournemouth; ends hosts' 12-game unbeaten run.", "Reuters"),
    (20, "LEEDS", "2-1 Ipswich; Calvert-Lewin 4', 90+ seals it.", "Reuters"),
    (21, "SPICEJET", "Flights halted 5-10 Dec; schedule cut 66 to 20 a day.", "DGCA"),
    (22, "LONDON", "MI6: 1.6m Russian casualties, 600k+ dead [CLAIM]", "GOV.UK"),
    (23, "ATHENS", "Tax portal myAADE offline ~3 hours after cyberattack.", "BBC"),
    (24, "HORMUZ", "F-16 probe: Iran retracts claim; US eyes friendly fire.", "Reuters"),
    (25, "VANDENBERG", "Falcon 9 launches NROL-132, 21:00 UTC.", "SpaceX"),
    (26, "S. CHINA SEA", "China fires water cannon at Philippine ship.", "Reuters"),
    (27, "DR CONGO", "Ebola deaths reach 6,209 (WHO, data to 2 Dec).", "WHO"),
    (28, "BANGLADESH", "KNF video shows 3 hostages, sets terms.", "TBS News"),
    (29, "MIYAZAKI", "Bird flu in Kyushu; ~53,000 chickens culled.", "Xinhua"),
    (30, "WAIRARAPA", "Recount confirms Labour win; margin 81 to 71.", "Reuters"),
    (31, "BRASILIA", "Bolsonaro leaves hospital; under house arrest.", "Reuters"),
    (32, "LONDON", "England reach Women's WC; Iceland first-timers.", "Reuters"),
    (33, "VILLA", "Fight back from 3-0 down to draw 3-3 with Palace.", "Reuters"),
    (34, "SAN ANTONIO", "ICE victim named: Jose Marcos Izaguirre, 48.", "AP"),
    (35, "CALIFORNIA", "Trump renames forest after John Wayne.", "White House"),
    (36, "PLATEAU", "Toll 62, youth group says; 1,000+ houses burnt.", "Reuters"),
    (37, "BEIRUT", "Hezbollah 'defend existence' campaign, day 5.", "Reuters"),
    (38, "GAZA", "150,000 aid tents held outside Gaza awaiting clearance.", "UN"),
    (39, "KYIV", "Rolling power cuts across Ukraine from Sunday.", "Reuters"),
    (40, "OIL", "Brent $91.63 a barrel, down from $102+.", "Reuters"),
    (41, "DOHA", "Lavrov speaks hours after MI6 chief's warning.", "Reuters"),
    (42, "GAZA", "Ceasefire 'barely holding'; 1,500+ killed since.", "Board of Peace"),
]

# Stat strip: (number, label, card number) in card order.
STATS = [
    ("12", "KILLED IN UKRAINE STRIKES", 1),
    ("1961", "LAST US MILITARY EXECUTION", 2),
    ("1,146,474", "GAMBIA REGISTERED VOTERS", 3),
    ("1,251", "EVACUATED, REKO DIQ", 4),
    ("03:59", "TIANWEN-2 SAMPLES ASTEROID", 7),
    ("$40,833", "BTC SAT LOW, 13:09 UTC", 10),
    ("6,750", "DELEGATES, DOHA FORUM", 11),
]

TIMELINE = [
    ("01:45", "Kyiv strikes begin"),
    ("03:59", "Tianwen-2 samples"),
    ("04:56", "Tanker hit off Fujairah"),
    ("08:00", "Gambia polls open"),
    ("10:45", "Greece portal offline"),
    ("13:09", "BTC $40,833 low"),
    ("19:17", "Fort Hood execution"),
    ("21:00", "SpaceX NROL-132 launch"),
]

DATECHECK = [
    ("Fujian tunnel fire", "4 Dec"), ("World Cup draw", "5 Dec 2025"),
    ("Israel-Syria strikes", "4 Dec"), ("Senkaku incident", "4 Dec"),
    ("Myanmar strikes", "28 Nov"), ("F-16 crash", "4 Dec"),
    ("Sarov blast", "3 Dec"), ("Putin-Modi deals", "4 Dec"),
    ("Papua unrest", "4 Dec"), ("Bolton sentenced", "4 Dec"),
    ("Yoon sentence cut", "4 Dec"), ("Breuer–Poland missiles", "4 Dec"),
]

FOOTER = ("Sources: Reuters - AP - CNN - US Army - FIA - QNA - GOV.UK - WHO - UKMTO - DGCA - "
          "TradingView - BBC - White House - CNSA - AFP. All stories dated Sat 5 Dec 2026 (UTC) "
          "unless noted.")

# --- world map: solid bright continents (lon/lat polygons, equirectangular) --
MAP_X, MAP_Y, MAP_W, MAP_H = 16, 690, 372, 226
PIN_R = 5.5
MIN_PIN_DIST = 11.0
MAX_PIN_DRIFT = 10.0

CONTINENTS = [
    # North America
    [(-168, 66), (-150, 70), (-135, 69), (-125, 71), (-115, 73), (-100, 73), (-90, 74),
     (-82, 73), (-76, 68), (-70, 62), (-65, 60), (-58, 55), (-55, 52), (-60, 47),
     (-65, 44), (-70, 42), (-74, 39), (-76, 35), (-80, 32), (-81, 26), (-84, 30),
     (-89, 29), (-91, 19), (-95, 17), (-100, 16), (-105, 20), (-110, 23), (-114, 28),
     (-120, 34), (-124, 40), (-124, 48), (-130, 55), (-140, 60), (-150, 61),
     (-158, 58), (-165, 60)],
    # Greenland
    [(-58, 64), (-52, 60), (-44, 60), (-40, 64), (-32, 68), (-25, 70), (-30, 74),
     (-40, 76), (-52, 76), (-58, 72)],
    # South America
    [(-79, 9), (-77, 8), (-75, 11), (-72, 12), (-64, 11), (-60, 8), (-54, 6),
     (-51, 4), (-50, 0), (-48, -4), (-41, -8), (-37, -11), (-39, -17), (-41, -23),
     (-48, -27), (-53, -33), (-58, -38), (-62, -41), (-66, -45), (-68, -50),
     (-70, -54), (-73, -50), (-73, -44), (-73, -37), (-72, -30), (-71, -22),
     (-75, -15), (-78, -10), (-81, -6), (-81, -1), (-80, 4)],
    # Africa
    [(-17, 15), (-16, 21), (-15, 27), (-10, 31), (-6, 34), (-2, 35), (3, 37),
     (10, 37), (15, 35), (20, 32), (25, 32), (30, 31), (34, 28), (37, 22),
     (39, 18), (43, 12), (48, 11), (51, 11), (48, 5), (44, 0), (41, -4),
     (40, -10), (38, -16), (35, -22), (33, -27), (29, -32), (25, -34), (20, -35),
     (17, -32), (15, -27), (13, -22), (12, -17), (13, -12), (12, -6), (9, 0),
     (8, 4), (4, 6), (-3, 5), (-8, 5), (-13, 8), (-17, 12)],
    # Europe
    [(-10, 36), (-9, 38), (-9, 43), (-4, 44), (-2, 44), (-2, 47), (-5, 48),
     (-2, 50), (0, 51), (2, 53), (5, 53), (7, 55), (8, 57), (10, 59), (7, 60),
     (5, 60), (6, 62), (11, 64), (14, 66), (18, 69), (22, 70), (27, 71),
     (31, 70), (35, 69), (40, 68), (44, 67), (48, 65), (50, 62), (48, 58),
     (45, 55), (42, 52), (40, 48), (38, 46), (33, 45), (30, 46), (28, 44),
     (26, 42), (23, 40), (22, 38), (20, 40), (18, 42), (15, 44), (12, 44),
     (8, 44), (5, 43), (3, 43), (0, 40), (-2, 37), (-5, 36), (-9, 37)],
    # Asia
    [(28, 36), (30, 38), (33, 40), (36, 42), (40, 43), (44, 44), (48, 46),
     (52, 48), (55, 51), (58, 54), (60, 57), (63, 60), (66, 63), (68, 66),
     (70, 69), (73, 72), (76, 73), (80, 73), (85, 74), (90, 75), (95, 76),
     (100, 76), (105, 75), (110, 74), (115, 73), (120, 73), (125, 72),
     (130, 71), (135, 71), (140, 72), (145, 72), (150, 70), (155, 69),
     (160, 69), (165, 68), (170, 67), (175, 66), (178, 65), (178, 62),
     (172, 62), (168, 60), (162, 60), (158, 56), (155, 59), (150, 59),
     (145, 55), (142, 52), (140, 48), (138, 45), (135, 43), (132, 42),
     (129, 40), (127, 39), (124, 38), (122, 38), (120, 34), (118, 30),
     (115, 27), (112, 23), (110, 20), (108, 17), (106, 12), (104, 9),
     (102, 8), (100, 10), (98, 12), (96, 15), (94, 18), (92, 21), (90, 22),
     (88, 22), (86, 20), (84, 19), (82, 17), (80, 14), (80, 9), (77, 8),
     (75, 11), (73, 16), (71, 20), (69, 22), (67, 24), (65, 25), (62, 25),
     (59, 26), (57, 27), (54, 28), (51, 29), (49, 30), (46, 30), (44, 31),
     (41, 32), (38, 34), (36, 36), (33, 36)],
    # Indonesia / New Guinea (schematic)
    [(95, 5), (98, 3), (100, 0), (103, -2), (106, -4), (110, -6), (114, -8),
     (118, -9), (122, -9), (126, -8), (130, -6), (132, -4), (134, -3), (136, -2),
     (138, -4), (140, -6), (141, -8), (138, -8), (134, -7), (130, -8),
     (126, -9), (122, -10), (118, -10), (114, -9), (110, -7), (106, -5),
     (102, -3), (98, 0), (95, 3)],
    # Japan
    [(130, 31), (132, 33), (134, 34), (136, 35), (138, 36), (140, 38), (141, 40),
     (142, 42), (143, 44), (144, 44), (142, 45), (140, 43), (139, 40), (137, 37),
     (135, 35), (133, 34), (131, 32)],
    # Britain
    [(-5, 50), (-4, 52), (-3, 54), (-5, 56), (-4, 58), (-2, 58), (-1, 56),
     (0, 54), (1, 52), (0, 50), (-2, 50), (-4, 50)],
    # Australia
    [(113, -22), (114, -26), (115, -32), (116, -35), (120, -34), (124, -33),
     (129, -32), (132, -32), (135, -35), (138, -35), (140, -38), (144, -38),
     (147, -39), (150, -37), (152, -34), (153, -30), (153, -26), (151, -23),
     (149, -20), (146, -19), (143, -15), (142, -11), (141, -13), (138, -15),
     (136, -12), (134, -12), (132, -12), (130, -13), (128, -14), (126, -14),
     (124, -16), (122, -17), (120, -19), (117, -20), (114, -21)],
    # New Zealand
    [(167, -45), (170, -42), (172, -41), (174, -39), (176, -38), (178, -37),
     (176, -40), (174, -42), (172, -44), (170, -46)],
]

# Pin anchors: card number -> (lon, lat). 7 = Beijing (Tianwen-2 / CNSA),
# 8 = Guanare, Venezuela (Machado convoy), 10 = New York (markets).
PIN_LONLAT = {
    1: (30.5, 50.5), 2: (-97.8, 31.1), 3: (-16.6, 13.5), 4: (62.3, 28.9),
    5: (46.7, 24.6), 6: (56.3, 25.1), 7: (116.4, 39.9), 8: (-69.7, 9.0),
    9: (34.5, 31.5), 10: (-74.0, 40.7), 11: (51.5, 25.3), 12: (54.4, 24.5),
    13: (12.5, 41.9), 14: (167.0, -0.5),
}

# The six Gulf / near-Gulf anchors sit inside a ~30x12px box on this map,
# so plain repulsion would shove some pins 17px+ off their anchors (the R2A
# audit's M3). They are placed on a fixed 4x2 grid around their centroid
# instead, by brute-force assignment that minimises the worst drift.
CLUSTER = (4, 5, 6, 9, 11, 12)

# Label offsets (dx, dy) from the final pin centre, in map-local px.
# Gulf pins are named in the legend line instead (their labels would collide).
PIN_LABELS = {
    1: ("KYIV", 10, -3), 2: ("TEXAS", 10, -3), 3: ("BANJUL", 10, -3),
    4: ("REKO DIQ", 10, -3), 7: ("BEIJING", 10, -3), 8: ("VENEZUELA", 10, -3),
    9: ("GAZA", -34, -3), 10: ("NEW YORK", 10, -18),
    13: ("ROME", -38, -3), 14: ("NAURU", -40, -3),
}
GULF_LEGEND = "GULF: 5 RIYADH - 6 FUJAIRAH - 11 DOHA - 12 ABU DHABI"


def project(lon, lat):
    x = (lon + 180.0) / 360.0 * MAP_W
    y = (78.0 - lat) / 136.0 * MAP_H
    return x, y


def _best_grid_assignment(anchors, points):
    """Brute-force injective assignment of anchors to grid points minimising
    the worst pin-to-anchor distance. Deterministic (ties: first found)."""
    import itertools
    best, best_max = None, None
    for perm in itertools.permutations(range(len(points)), len(anchors)):
        worst = 0.0
        for ai, p in enumerate(perm):
            d = math.hypot(anchors[ai][0] - points[p][0], anchors[ai][1] - points[p][1])
            if d > worst:
                worst = d
        if best_max is None or worst < best_max - 1e-9:
            best, best_max = perm, worst
    return best, best_max


def resolve_pins():
    """Returns {n: (pin_x, pin_y, anchor_x, anchor_y)} in map-local coords.
    Cluster pins go on a fixed grid (brute-force assignment); the rest are
    repelled apart only if they overlap, then clamped inside the map."""
    anchors = {n: project(*PIN_LONLAT[n]) for n in PIN_LONLAT}
    pos = {n: list(v) for n, v in anchors.items()}
    # --- cluster grid -------------------------------------------------------
    # Grid step 11.5 x 11, centre offset (+1, +2) from the centroid: an
    # offline search over (step, offset) found this minimises the worst
    # pin-to-anchor drift (7.5px) while keeping every pair >= 11px apart.
    cx = sum(anchors[n][0] for n in CLUSTER) / len(CLUSTER) + 1
    cy = sum(anchors[n][1] for n in CLUSTER) / len(CLUSTER) + 2
    grid = [(cx + dx, cy + dy) for dx in (-17.25, -5.75, 5.75, 17.25)
            for dy in (-5.5, 5.5)]
    keys = sorted(CLUSTER)
    anch = [anchors[n] for n in keys]
    perm, worst = _best_grid_assignment(anch, grid)
    print("  cluster grid: worst pin->anchor %.1f px" % worst)
    if worst > MAX_PIN_DRIFT:
        raise SystemExit("CLUSTER DRIFT %.1f px > %.1f" % (worst, MAX_PIN_DRIFT))
    for n, p in zip(keys, perm):
        pos[n] = list(grid[p])
    # --- repulsion for the rest ---------------------------------------------
    for _ in range(200):
        moved = False
        ks = sorted(pos)
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                a, b = ks[i], ks[j]
                dx = pos[b][0] - pos[a][0]
                dy = pos[b][1] - pos[a][1]
                d = math.hypot(dx, dy)
                if d < MIN_PIN_DIST and d > 0.001:
                    push = (MIN_PIN_DIST - d) / 2.0 + 0.25
                    ux, uy = dx / d, dy / d
                    pos[a][0] -= ux * push
                    pos[a][1] -= uy * push
                    pos[b][0] += ux * push
                    pos[b][1] += uy * push
                    moved = True
        for n in pos:
            pos[n][0] = min(max(pos[n][0], 12), MAP_W - 12)
            pos[n][1] = min(max(pos[n][1], 12), MAP_H - 12)
        if not moved:
            break
    out = {}
    for n in pos:
        ax, ay = anchors[n]
        out[n] = (pos[n][0], pos[n][1], ax, ay)
    return out


def pin_distances(pins):
    ds = []
    keys = sorted(pins)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = keys[i], keys[j]
            ds.append((math.hypot(pins[a][0] - pins[b][0], pins[a][1] - pins[b][1]), a, b))
    return sorted(ds)


def pin_drifts(pins):
    ds = []
    for n in sorted(pins):
        px, py, ax, ay = pins[n]
        ds.append((math.hypot(px - ax, py - ay), n))
    return sorted(ds, reverse=True)


# --- drawing -----------------------------------------------------------------
def draw_badge(d, x, y, text, fnt):
    w = int(text_w(d, text, fnt)) + 12
    d.rounded_rectangle([x, y, x + w, y + 16], radius=3, fill=CRIMSON)
    d.text((x + 6, y + 3), text, font=fnt, fill=WHITE)
    return w


def draw_num_chip(d, cx, cy, n, r=11):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=CRIMSON, outline=WHITE, width=2)
    fnt = font(F_SANSB, 11)
    s = str(n)
    d.text((cx - text_w(d, s, fnt) / 2, cy - 8), s, font=fnt, fill=WHITE)


def draw_kicker(d, x, y, text):
    """Category kicker in small red caps above a headline."""
    fnt = font(F_SANSB, 7.5)
    d.text((x, y), text, font=fnt, fill=CRIMSON)
    return 10  # height consumed


def draw_why_box(d, x, y, w, text, max_lines=2):
    fnt = font(F_SANS, 8.5)
    lines = fit_lines(d, "WHY IT MATTERS: " + text, fnt, w - 12, max_lines, "why")
    box_h = len(lines) * 11 + 6
    d.rectangle([x, y, x + w, y + box_h], fill=(255, 248, 220), outline=GOLD, width=1)
    draw_lines(d, lines, x + 6, y + 4, fnt, (90, 60, 10), 11)
    return box_h


def draw_card(img, d, card, x, y, w, h, hero=False, large=False):
    d.rectangle([x, y, x + w, y + h], fill=CARD_BG, outline=CARD_LINE, width=1)
    if hero:
        art_w, art_h = 230, h - 2
        art_x, art_y = x + 1, y + 1
    else:
        art_h = 80 if large else 52
        art_w, art_x, art_y = w - 2, x + 1, y + 1
    art = load_scene(card["scene"], art_w, art_h, card["fy"],
                     card.get("brighten", 1.0))
    img.paste(art, (art_x, art_y))
    lum = mean_luminance(art)
    px = list(art.getdata())
    orange = sum(1 for r, g, b in px if r > 150 and 60 < g < 180 and b < 90) / len(px)
    print("  art #%d %-10s luminance %.0f  orange %.1f%%"
          % (card["n"], card["scene"], lum, 100 * orange))
    if lum < MIN_LUMINANCE:
        raise SystemExit("SCENE TOO DARK #%d %s: %.0f < %d"
                         % (card["n"], card["scene"], lum, MIN_LUMINANCE))
    if lum < WARN_LUMINANCE:
        print("  WARNING: art #%d luminance %.0f < %d" % (card["n"], lum, WARN_LUMINANCE))
    draw_num_chip(d, art_x + 14, art_y + 14, card["n"])
    bf = font(F_SANSB, 8)
    bw = int(text_w(d, card["badge"], bf)) + 12
    draw_badge(d, art_x + art_w - bw - 5, art_y + art_h - 21, card["badge"], bf)
    if hero:
        tx, tw = x + 238, w - 246
        ty = y + 8
        ty += draw_kicker(d, tx, ty, card["kicker"])
        hl = fit_lines(d, card["headline"], font(F_SANSB, 16), tw, 2,
                       "headline #%d" % card["n"])
        ty = draw_lines(d, hl, tx, ty + 2, font(F_SANSB, 16), INK, 19)
        body = fit_lines(d, card["body"], font(F_SANS, 9), tw, 3,
                         "body #%d" % card["n"])
        ty = draw_lines(d, body, tx, ty + 4, font(F_SANS, 9), INK, 12)
        if card.get("why"):
            draw_why_box(d, tx, ty + 6, tw, card["why"])
    else:
        tx, tw = x + 8, w - 16
        ty = y + art_h + 6
        ty += draw_kicker(d, tx, ty, card["kicker"])
        hl_size = 12 if large else 11
        hl = fit_lines(d, card["headline"], font(F_SANSB, hl_size), tw, 2,
                       "headline #%d" % card["n"])
        ty = draw_lines(d, hl, tx, ty + 2, font(F_SANSB, hl_size), INK, hl_size + 3)
        body_size = 8.5 if large else 8
        body_lines = 2 if large else 3
        body = fit_lines(d, card["body"], font(F_SANS, body_size), tw, body_lines,
                         "body #%d" % card["n"])
        ty = draw_lines(d, body, tx, ty + 2, font(F_SANS, body_size), INK, body_size + 3)
        if card.get("why"):
            end = draw_why_box(d, tx, ty + 4, tw, card["why"])
            if y + h - 13 < ty + 4 + end:
                raise SystemExit("WHY BOX OVERFLOWS #%d" % card["n"])
        elif ty - 3 > y + h - 13:
            raise SystemExit("BODY OVERFLOWS #%d" % card["n"])
    tag = "%s - %s" % (card["tag"], card["source"])
    tf = font(F_SANS, 7)
    if text_w(d, tag, tf) > tw:
        raise SystemExit("TAG TOO WIDE #%d: %r" % (card["n"], tag))
    d.text((tx, y + h - 13), tag, font=tf, fill=GREY)
    check_margin(tx, y, x + w - 8, y + h - 2, "card #%d" % card["n"])


def draw_masthead(d):
    d.rectangle([10, 8, 1014, 88], fill=NAVY)
    brand = "THE SATURDAY MOSAIC"
    fb = font(F_SANSB, 11)
    d.text(((1024 - text_w(d, brand, fb)) / 2, 13), brand, font=fb, fill=GOLD)
    date = "SATURDAY 5 DECEMBER 2026"
    f1 = font(F_SERIF, 30)
    d.text(((1024 - text_w(d, date, f1)) / 2, 30), date, font=f1, fill=WHITE)
    sub = "42 DATED STORIES  -  14 DRAWN SCENES  -  WORLD MAP  -  DATE CHECK"
    f2 = font(F_SANSB, 10.5)
    d.text(((1024 - text_w(d, sub, f2)) / 2, 66), sub, font=f2, fill=GOLD)
    d.rectangle([10, 90, 1014, 93], fill=GOLD)


def draw_stats(d):
    y0, y1 = 98, 136
    bw, gap = 140, 2
    for i, (num, label, card_no) in enumerate(STATS):
        x0 = 16 + i * (bw + gap)
        d.rectangle([x0, y0, x0 + bw, y1], fill=CARD_BG, outline=CARD_LINE, width=1)
        nf = font(F_SANSB, 16)
        col = CRIMSON if num.startswith("$") else NAVY
        nw = text_w(d, num, nf)
        nx = x0 + (bw - nw) / 2
        d.text((nx, y0 + 5), num, font=nf, fill=col)
        sf = font(F_SANSB, 8)
        d.text((nx + nw + 1, y0 + 4), str(card_no), font=sf, fill=CRIMSON)
        lf = font(F_SANSB, 7.5)
        lines = fit_lines(d, label, lf, bw - 8, 2, "stat %r" % label)
        draw_lines(d, lines, x0, y0 + 25, lf, GREY, 10, align="center", box_w=bw)


def draw_timeline(d):
    y0 = 142
    d.text((16, y0 + 2), "SATURDAY IN UTC", font=font(F_SANSB, 8), fill=NAVY)
    x0, x1 = 130, 1008
    mid = 158
    d.line([(x0, mid), (x1, mid)], fill=CARD_LINE, width=2)
    step = (x1 - x0) / len(TIMELINE)
    for i, (t, label) in enumerate(TIMELINE):
        cx = x0 + step * (i + 0.5)
        tf = font(F_SANSB, 9.5)
        d.text((cx - text_w(d, t, tf) / 2, y0 + 1), t, font=tf, fill=CRIMSON)
        d.ellipse([cx - 4, mid - 4, cx + 4, mid + 4], fill=CRIMSON, outline=WHITE, width=1)
        lf = font(F_SANS, 7.5)
        lines = fit_lines(d, label, lf, step - 8, 1, "timeline %r" % label)
        draw_lines(d, lines, cx - (step - 8) / 2, mid + 7, lf, INK, 9.5,
                   align="center", box_w=step - 8)


def draw_map(d):
    d.rectangle([MAP_X, MAP_Y, MAP_X + MAP_W, MAP_Y + MAP_H], fill=OCEAN,
                outline=CARD_LINE, width=1)
    for poly in CONTINENTS:
        pts = [(MAP_X + project(lon, lat)[0], MAP_Y + project(lon, lat)[1])
               for lon, lat in poly]
        d.polygon(pts, fill=LAND, outline=LAND_LINE)
    d.text((MAP_X + 8, MAP_Y + 5), "WHERE IT HAPPENED",
           font=font(F_SANSB, 8), fill=NAVY)
    legend = GULF_LEGEND + "  |  Pins 1-14 = cards"
    lf2 = font(F_SANSB, 7)
    if text_w(d, legend, lf2) > MAP_W - 16:
        raise SystemExit("MAP LEGEND TOO WIDE: %.1fpx" % text_w(d, legend, lf2))
    d.text((MAP_X + 8, MAP_Y + MAP_H - 14), legend, font=lf2, fill=NAVY)
    pins = resolve_pins()
    ds = pin_distances(pins)
    print("  min pin distance: %.1f px (pins %d-%d)" % (ds[0][0], ds[0][1], ds[0][2]))
    if ds[0][0] < MIN_PIN_DIST - 0.5:
        raise SystemExit("PIN OVERLAP: %.1f px between %d and %d" % ds[0])
    drifts = pin_drifts(pins)
    print("  max pin drift: %.1f px (pin %d)" % (drifts[0][0], drifts[0][1]))
    if drifts[0][0] > MAX_PIN_DRIFT:
        raise SystemExit("PIN DRIFT %.1f px (pin %d) > %.1f"
                         % (drifts[0][0], drifts[0][1], MAX_PIN_DRIFT))
    lf = font(F_SANSB, 7.5)
    label_boxes = []
    for n in sorted(pins):
        px, py, ax, ay = pins[n]
        gx, gy = int(round(MAP_X + px)), int(round(MAP_Y + py))
        gax, gay = int(round(MAP_X + ax)), int(round(MAP_Y + ay))
        if math.hypot(gx - gax, gy - gay) > 2:
            d.line([(gx, gy), (gax, gay)], fill=GREY, width=2)
            d.ellipse([gax - 3, gay - 3, gax + 3, gay + 3], fill=CRIMSON)
        r = int(PIN_R)
        d.ellipse([gx - r, gy - r, gx + r, gy + r],
                  fill=CRIMSON, outline=WHITE, width=2)
        s = str(n)
        nf = font(F_SANSB, 7.5)
        d.text((gx - text_w(d, s, nf) / 2, gy - 5.5), s, font=nf, fill=WHITE)
        if n not in PIN_LABELS:  # Gulf pins: named in the legend line
            continue
        text, dx, dy = PIN_LABELS[n]
        lx, ly = gx + dx, gy + dy
        tw = text_w(d, text, lf)
        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            d.text((lx + ox, ly + oy), text, font=lf, fill=WHITE)
        d.text((lx, ly), text, font=lf, fill=NAVY)
        label_boxes.append((n, lx, ly, lx + tw, ly + 10))
    for n, x0, y0, x1, y1 in label_boxes:
        for m in pins:
            if m == n:
                continue
            px, py, _, _ = pins[m]
            gx, gy = MAP_X + px, MAP_Y + py
            if x0 - 2 < gx < x1 + 2 and y0 - 2 < gy < y1 + 2:
                raise SystemExit("LABEL %d covers pin %d" % (n, m))
    for i in range(len(label_boxes)):
        for j in range(i + 1, len(label_boxes)):
            n1, a0, b0, a1, b1 = label_boxes[i]
            n2, c0, d0, c1, d1 = label_boxes[j]
            if a0 < c1 and c0 < a1 and b0 < d1 and d0 < b1:
                raise SystemExit("LABELS OVERLAP: %d and %d" % (n1, n2))
    print("  pin labels: %d placed, none covers another pin or label"
          % len(label_boxes))
    return pins


def draw_also(d):
    x0, y0, w, h = 396, 692, 612, 226
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=CARD_BG, outline=CARD_LINE, width=1)
    d.text((x0 + 8, y0 + 5), "ALSO TODAY - 28 BRIEFS",
           font=font(F_SANSB, 9), fill=NAVY)
    cols = [(x0 + 8, BRIEFS[:14]), (x0 + 308, BRIEFS[14:])]
    col_w = 296
    nf = font(F_SANSB, 7.5)
    pf = font(F_SANSB, 7.5)
    tf = font(F_SANS, 7.5)
    sf = font(F_SANS, 7.5)
    worst = 0.0
    for cx, items in cols:
        for i, (n, place, text, src) in enumerate(items):
            y = y0 + 22 + i * 14.5
            num_s = "%d " % n
            pl_s = "%s - " % place
            src_s = " (%s)" % src
            d.text((cx, y), num_s, font=nf, fill=CRIMSON)
            px = cx + text_w(d, num_s, nf)
            d.text((px, y), pl_s, font=pf, fill=NAVY)
            px += text_w(d, pl_s, pf)
            d.text((px, y), text, font=tf, fill=INK)
            px += text_w(d, text, tf)
            d.text((px, y), src_s, font=sf, fill=GREY)
            tot = (text_w(d, num_s, nf) + text_w(d, pl_s, pf)
                   + text_w(d, text, tf) + text_w(d, src_s, sf))
            worst = max(worst, tot)
            if tot > col_w - 2:
                raise SystemExit("BRIEF OVERFLOW #%d: %.1fpx > %d: %r"
                                 % (n, tot, col_w - 2, text))
    print("  widest brief line: %.1f px (limit %d)" % (worst, col_w - 2))


def draw_datecheck(d):
    y0, y1 = 924, 970
    d.rectangle([16, y0, 1008, y1], fill=PAPER_DK, outline=CARD_LINE, width=1)
    d.text((24, y0 + 4), "LEFT OUT ON PURPOSE - DATE CHECK",
           font=font(F_SANSB, 8.5), fill=MAROON)
    rows = [DATECHECK[:6], DATECHECK[6:]]
    nf = font(F_SANS, 8)
    df = font(F_SANSB, 8)
    for r, items in enumerate(rows):
        y = y0 + 20 + r * 13
        widths = []
        for name, date in items:
            widths.append(text_w(d, name + "  ", nf) + text_w(d, date, df))
        total = sum(widths)
        gap = (992 - 16 - total) / (len(items) - 1)
        if gap < 8:
            raise SystemExit("DATE-CHECK ROW %d too wide: gap %.1f" % (r, gap))
        x = 24
        for (name, date), wd in zip(items, widths):
            d.text((x, y), name + "  ", font=nf, fill=INK)
            d.text((x + text_w(d, name + "  ", nf), y), date, font=df, fill=CRIMSON)
            x += wd + gap


def draw_footer(d):
    ff = font(F_SANS, 8)
    lines = fit_lines(d, FOOTER, ff, 992, 1, "footer")
    draw_lines(d, lines, 16, 978, ff, GREY, 11, align="center", box_w=992)


def build():
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    draw_masthead(d)
    draw_stats(d)
    draw_timeline(d)
    # row 1: hero + 2 large
    draw_card(img, d, CARDS[0], 16, 186, 470, 200, hero=True)
    draw_card(img, d, CARDS[1], 494, 186, 253, 200, large=True)
    draw_card(img, d, CARDS[2], 755, 186, 253, 200, large=True)
    # row 2: cards 4-8, medium
    for i, card in enumerate(CARDS[3:8]):
        draw_card(img, d, card, 16 + i * 200, 392, 192, 144)
    # row 3: cards 9-14, narrow
    for i, card in enumerate(CARDS[8:14]):
        draw_card(img, d, card, 18 + i * 166, 542, 158, 144)
    draw_map(d)
    draw_also(d)
    draw_datecheck(d)
    draw_footer(d)
    img.save(OUT, optimize=True)
    size = os.path.getsize(OUT)
    print("saved %s  %d bytes" % (OUT, size))
    if size > 1048576:
        raise SystemExit("FILE TOO BIG: %d bytes > 1 MiB" % size)
    return OUT


if __name__ == "__main__":
    build()
