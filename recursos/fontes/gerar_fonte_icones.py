"""Gera 'AutoTEC Icons' (TTF): subconjunto das fontes Material Icons (Apache 2.0).
Ícones *_ROUNDED do Flet usam o estilo Round; os demais, o estilo preenchido."""
import sys
from fontTools.ttLib import TTFont
from fontTools import subset
from fontTools.merge import Merger
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

FILLED = "shield build_circle verified_user system_update_alt memory storage disc_full description window article check_circle rocket_launch delete_outline check check_box check_box_outline_blank arrow_drop_down expand_more info warning error cancel schedule timer close done_all".split()
ROUND = "dashboard terminal apps speed play_arrow bolt download download_for_offline miscellaneous_services palette autorenew skip_next stop open_in_full close_fullscreen eco balance local_fire_department auto_mode tune".split()

def cps(path):
    d = {}
    for line in open(path):
        n, c = line.split()
        d.setdefault(n, int(c, 16))
    return d

cf = cps("MaterialIcons-Regular.codepoints")
cr = cps("MaterialIconsRound-Regular.codepoints")

def do_subset(src, unicodes, out):
    f = TTFont(src)
    opts = subset.Options()
    opts.layout_features = []
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    opts.glyph_names = True
    s = subset.Subsetter(opts)
    s.populate(unicodes=unicodes)
    s.subset(f)
    f.save(out)

do_subset("MaterialIcons-Regular.ttf", [cf[n] for n in FILLED], "/tmp/f_filled.ttf")
do_subset("MaterialIconsRound-Regular.otf", [cr[n] for n in ROUND], "/tmp/f_round.otf")

# OTF (CFF) -> TTF (glyf) para poder juntar as duas
from fontTools.ttLib import newTable
def otf_to_ttf(src, dst):
    f = TTFont(src)
    gs = f.getGlyphSet()
    glyf = newTable("glyf"); glyf.glyphOrder = f.getGlyphOrder(); glyf.glyphs = {}
    for name in f.getGlyphOrder():
        pen = TTGlyphPen(gs)
        gs[name].draw(Cu2QuPen(pen, 1.0, reverse_direction=True))
        glyf[name] = pen.glyph()
    f["glyf"] = glyf
    f["loca"] = newTable("loca")
    del f["CFF "]
    if "VORG" in f: del f["VORG"]
    f["maxp"] = newTable("maxp"); f["maxp"].tableVersion = 0x00010000
    for attr in ("maxZones","maxTwilightPoints","maxStorage","maxFunctionDefs","maxInstructionDefs","maxStackElements","maxSizeOfInstructions","maxComponentElements","maxPoints","maxContours","maxCompositePoints","maxCompositeContours","maxComponentDepth"):
        setattr(f["maxp"], attr, 0)
    f["maxp"].maxZones = 1
    f["head"].glyphDataFormat = 0
    f["post"].formatType = 2.0
    f["post"].extraNames = []; f["post"].mapping = {}
    f.sfntVersion = "\x00\x01\x00\x00"
    f.save(dst)
otf_to_ttf("/tmp/f_round.otf", "/tmp/f_round.ttf")

m = Merger()
font = m.merge(["/tmp/f_filled.ttf", "/tmp/f_round.ttf"])
name = font["name"]
for rec in name.names:
    if rec.nameID in (1, 4, 16):
        rec.string = "AutoTEC Icons"
    elif rec.nameID == 6:
        rec.string = "AutoTECIcons-Regular"
    elif rec.nameID == 2:
        rec.string = "Regular"
font.save(sys.argv[1])
f = TTFont(sys.argv[1])
cmap = f.getBestCmap()
print("glyphs:", len(f.getGlyphOrder()), "cmap:", len(cmap))
missing = [n for n in FILLED + ROUND if (cf.get(n) or cr.get(n)) not in cmap]
print("missing:", missing)
