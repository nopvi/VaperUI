#!/usr/bin/env python3
"""Rebuild the VaverUI Anime Paper wallpaper, scrim overlays and character sticker.

Requires Pillow, numpy and rsvg-convert. Run from anywhere:
    python3 tools/build_wallpaper.py
Outputs overwrite files in assets/ and assets/art/.
"""
from PIL import Image, ImageDraw, ImageFilter, ImageChops
import numpy as np, base64, io, math, os, random, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEX = ROOT/'assets/textures'
ART = ROOT/'assets/art'
BUILD = ROOT/'tools'/'.build'
BUILD.mkdir(parents=True, exist_ok=True)

# ---------- 1) character sticker: cream outline + shadow ----------
src = Image.open(ART/'anime-girl-cc0.png').convert('RGBA')
bbox = src.getbbox(); src = src.crop(bbox)
alpha = src.split()[3]
# dilate alpha for sticker die-cut outline
dil = alpha.filter(ImageFilter.MaxFilter(25))
dil = dil.filter(ImageFilter.MaxFilter(15))
W, H = src.size
pad = 36
canvas = Image.new('RGBA', (W+pad*2+10, H+pad*2+18), (0,0,0,0))
# shadow silhouette
shadow_alpha = dil.filter(ImageFilter.GaussianBlur(7))
shadow = Image.new('RGBA', shadow_alpha.size, (60,40,32,120))
shadow.putalpha(shadow_alpha.point(lambda a: int(a*0.42)))
canvas.alpha_composite(shadow, (pad+8, pad+12))
outline = Image.new('RGBA', dil.size, (255,250,240,255))
outline.putalpha(dil)
canvas.alpha_composite(outline, (pad, pad))
canvas.alpha_composite(src, (pad, pad))
# warm paper tint on character only
arr = np.asarray(canvas).astype(np.float32)
# no global tint to keep original colours; save
sticker = canvas.resize((504, int(canvas.height*504/canvas.width)), Image.LANCZOS)
sticker.save(ART/'anime-girl-sticker.png')

def data_uri(path):
    p = Path(path)
    mime = 'image/png' if p.suffix.lower()=='.png' else 'image/jpeg'
    return f'data:{mime};base64,' + base64.b64encode(p.read_bytes()).decode()

girl_uri = data_uri(ART/'anime-girl-sticker.png')
paper_uri = data_uri(TEX/'paper-ivory-tile.png')
# dimensions of sticker
sw, sh = sticker.size
gx, gy = 938, 238
# scale to height 790
gh = 790; gw = int(sw*gh/sh); gx = 948

# ---------- 2) wallpaper SVG ----------
random.seed(7)
grid = ''.join(f'<line x1="0" y1="{y}" x2="1920" y2="{y}"/>' for y in range(0,1081,48))
vgrid = ''.join(f'<line x1="{x}" y1="0" x2="{x}" y2="1080"/>' for x in range(0,1921,48))

def sparkle(cx, cy, s, color, rot=0, op=0.9):
    return f'<path d="M0 -1 C0.12 -0.25 0.25 -0.12 1 0 C0.25 0.12 0.12 0.25 0 1 C-0.12 0.25 -0.25 0.12 -1 0 C-0.25 -0.12 -0.12 -0.25 0 -1Z" transform="translate({cx},{cy}) rotate({rot}) scale({s})" fill="{color}" opacity="{op}"/>'

def heart(cx, cy, s, color, rot=0, op=0.9):
    return f'<path d="M0 0.9C-1.1 0.1 -1.4 -0.6 -0.8 -1.05C-0.35 -1.35 0 -1 0 -0.65C0 -1 0.35 -1.35 0.8 -1.05C1.4 -0.6 1.1 0.1 0 0.9Z" transform="translate({cx},{cy}) rotate({rot}) scale({s})" fill="{color}" opacity="{op}"/>'

def flower(cx, cy, s, petal='#f3a9b8', center='#f6c56a', rot=0, op=0.95):
    petals = ''.join(f'<ellipse cx="0" cy="-0.62" rx="0.36" ry="0.52" transform="rotate({a})" fill="{petal}"/>' for a in range(0,360,72))
    return f'<g transform="translate({cx},{cy}) rotate({rot}) scale({s})" opacity="{op}"><g stroke="#b9687a" stroke-width="0.035">{petals}</g><circle r="0.22" fill="{center}" stroke="#b07a3c" stroke-width="0.03"/></g>'

def tape(x, y, w, h, rotd, file, op=0.92):
    uri = data_uri(TEX/file)
    return f'<image href="{uri}" x="{x}" y="{y}" width="{w}" height="{h}" opacity="{op}" preserveAspectRatio="none" transform="rotate({rotd} {x+w/2} {y+h/2})"/>'

petals = []
for (cx,cy,s,r,rot) in [(520,470,16,-25,10),(605,760,11,30,-20),(915,280,13,15,25),(1435,560,14,-18,35),(860,120,10,20,0),(760,880,12,-30,15),(500,120,12,25,-15),(1310,130,10,-10,5),(1010,860,10,40,20)]:
    petals.append(flower(cx,cy,s,rot=rot))
# ruled lines inside notebook sheet (local coords)
ruled = ''.join(f'<line x1="28" y1="{y}" x2="540" y2="{y}"/>' for y in range(80, 800, 34))
holes = ''.join(f'<circle cx="34" cy="{y}" r="8" fill="#f2e8d8" stroke="#cdbba3" stroke-width="2"/>' for y in range(70, 800, 110))

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1920" height="1080" viewBox="0 0 1920 1080">
<defs>
  <pattern id="paper" width="512" height="512" patternUnits="userSpaceOnUse"><image href="{paper_uri}" width="512" height="512"/></pattern>
  <pattern id="notebookLines" width="40" height="40" patternUnits="userSpaceOnUse">
    <path d="M0 0H40M0 0V40" stroke="#9db4c8" stroke-width="1" opacity="0.28"/>
  </pattern>
  <filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="14"/></filter>
  <filter id="sheetShadow" x="-10%" y="-10%" width="130%" height="130%"><feDropShadow dx="7" dy="9" stdDeviation="7" flood-color="#4a342a" flood-opacity="0.28"/></filter>
  <linearGradient id="sunwash" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f6c9cb"/><stop offset="1" stop-color="#f5e1bd"/></linearGradient>
</defs>
<!-- paper base -->
<rect width="1920" height="1080" fill="#f8f1e3"/>
<rect width="1920" height="1080" fill="url(#paper)" opacity="0.92"/>
<!-- faint notebook grid -->
<g stroke="#8fa6bd" stroke-width="1" opacity="0.13">{grid}{vgrid}</g>
<line x1="152" y1="0" x2="152" y2="1080" stroke="#d98390" stroke-width="2" opacity="0.35"/>
<!-- soft collage shapes -->
<circle cx="1175" cy="560" r="435" fill="url(#sunwash)" opacity="0.62"/>
<circle cx="1175" cy="560" r="452" fill="none" stroke="#c97a86" stroke-width="3" stroke-dasharray="4 14" opacity="0.42"/>
<path d="M430 1015 C620 905 800 1030 1010 960 C1230 888 1430 1010 1630 930 L1920 1045 L1920 1080 L0 1080 L0 1040 Z" fill="#d9b48a" opacity="0.42"/>
<path d="M0 0 L470 0 C380 120 200 200 0 260 Z" fill="#f4c7cc" opacity="0.33"/>
<path d="M1920 0 L1500 0 C1620 130 1800 190 1920 230 Z" fill="#c8d9c4" opacity="0.38"/>
<!-- tiny halftone dots pattern block -->
<g fill="#3d5a80" opacity="0.10">
  {''.join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for y in range(60,180,16) for x in range(1500,1860,16) for r in [2.2] if (x//16+y//16)%2==0)}
</g>
<!-- collage note papers behind girl -->
<g transform="rotate(4.5 1210 600)" filter="url(#sheetShadow)">
  <rect x="905" y="175" width="565" height="810" rx="8" fill="#fffdf7" opacity="0.95"/>
  <g stroke="#a8bfd4" stroke-width="1.5" opacity="0.5">{ruled}</g>
  <line x1="74" y1="185" x2="74" y2="970" stroke="#e096a0" stroke-width="2" opacity="0.65"/>
  {holes}
  <rect x="905" y="175" width="565" height="810" rx="8" fill="none" stroke="#2a2320" stroke-width="2.2" opacity="0.22"/>
</g>
<g transform="rotate(-4 748 700)" filter="url(#sheetShadow)">
  <rect x="588" y="512" width="322" height="372" rx="6" fill="#eef4f8" opacity="0.93"/>
  <g stroke="#8fa6bd" stroke-width="1.4" opacity="0.5">{''.join(f'<line x1="610" y1="{y}" x2="890" y2="{y}"/>' for y in range(575,875,38))}</g>
  <line x1="650" y1="512" x2="650" y2="884" stroke="#e096a0" stroke-width="1.8" opacity="0.6"/>
  <rect x="588" y="512" width="322" height="372" rx="6" fill="none" stroke="#2a2320" stroke-width="2" opacity="0.18"/>
</g>
<!-- washi tapes -->
{tape(840, 150, 190, 42, -14, 'washi-sakura.png')}
{tape(1350, 140, 190, 42, 16, 'washi-indigo.png')}
{tape(495, 350, 175, 44, -24, 'washi-matcha.png')}
{tape(520, 925, 200, 42, -8, 'washi-coral.png')}
{tape(860, 955, 175, 40, 6, 'washi-sakura.png')}
{tape(1340, 915, 170, 40, -12, 'washi-coral.png')}
<!-- handwritten study notes (left of girl) -->
<g font-family="Kalam" fill="#2a2320">
  <text x="512" y="318" font-size="46" font-weight="700" fill="#c94f4f" transform="rotate(-4 512 318)">today's plan ♡</text>
  <text x="522" y="372" font-size="30" transform="rotate(-3 522 372)">☐ study a little</text>
  <text x="522" y="412" font-size="30" transform="rotate(-3 522 412)">☐ sketch something</text>
  <text x="522" y="452" font-size="30" transform="rotate(-3 522 452)">☐ tea break</text>
  <path d="M528 470 C600 486 655 474 700 456" stroke="#c94f4f" stroke-width="3" fill="none" stroke-linecap="round"/>
</g>
<!-- handwriting on the blue note paper -->
<g font-family="Kalam" fill="#3d5a80" transform="rotate(-4 748 700)">
  <text x="668" y="592" font-size="36" font-weight="700">memo</text>
  <text x="668" y="650" font-size="25">paper + ink</text>
  <text x="668" y="690" font-size="25">+ a little magic</text>
  <path d="M668 716 q20 -14 44 0 t48 0" stroke="#c94f4f" stroke-width="2.6" fill="none" stroke-linecap="round"/>
  {heart(768, 752, 16, '#e58f9c', rot=10)}
  {heart(800, 738, 10, '#e58f9c', rot=-8)}
</g>
<!-- doodles -->
<g fill="none" stroke="#2a2320" stroke-width="3.2" stroke-linecap="round" opacity="0.82">
  <path d="M850 430 q26 -18 48 2 q22 18 -6 42"/>
  <path d="M886 478 l14 -4 l-6 14"/>
  <path d="M880 790 q30 -24 58 -2"/>
  <path d="M935 768 l6 20 l14 -15"/>
  <path d="M870 640 q-22 30 6 48 q24 14 40 -6"/>
</g>
{sparkle(900, 340, 22, '#f2b84b', rot=12)}
{sparkle(870, 260, 13, '#c94f4f', rot=0)}
{sparkle(1320, 880, 20, '#f2b84b', rot=25)}
{sparkle(1460, 420, 16, '#e58f9c', rot=10)}
{sparkle(700, 860, 18, '#7fa38a', rot=0)}
{heart(890, 560, 20, '#e58f9c', rot=-12)}
{heart(1490, 610, 15, '#c94f4f', rot=14, op=0.75)}
{heart(1380, 955, 18, '#e58f9c', rot=8)}
<!-- speech bubble -->
<g transform="rotate(-5 660 820)">
  <path d="M520 790 h250 a26 26 0 0 1 26 26 v62 a26 26 0 0 1 -26 26 h-164 l-38 36 l8 -36 h-56 a26 26 0 0 1 -26 -26 v-62 a26 26 0 0 1 26 -26 z" fill="#fffaf0" stroke="#2a2320" stroke-width="3"/>
  <text x="650" y="834" font-family="Kalam" font-size="34" font-weight="700" fill="#2a2320" text-anchor="middle" transform="rotate(1 650 834)">ganbatte!</text>
  <text x="650" y="876" font-family="Kalam" font-size="25" fill="#c94f4f" text-anchor="middle" transform="rotate(1 650 876)">you've got this ♡</text>
</g>
<!-- hanko stamp -->
<g transform="rotate(-7 574 950)">
  <rect x="530" y="906" width="90" height="90" rx="12" fill="#c94f4f" opacity="0.92"/>
  <rect x="539" y="915" width="72" height="72" rx="7" fill="none" stroke="#fff6ea" stroke-width="3"/>
  <text x="575" y="970" font-family="Shippori Mincho" font-weight="700" font-size="54" fill="#fff6ea" text-anchor="middle">紙</text>
</g>
<text x="640" y="1008" font-family="Kalam" font-size="28" fill="#6b5a50" transform="rotate(-2 640 1008)">VaverUI · anime paper desktop</text>
<!-- character sticker -->
<image href="{girl_uri}" x="{gx}" y="{gy}" width="{gw}" height="{gh}"/>
<!-- petals & sparkles in front -->
{''.join(petals)}
{sparkle(1010, 300, 17, '#f2b84b', rot=20)}
{sparkle(1435, 700, 14, '#e58f9c', rot=10)}
{heart(960, 760, 15, '#e58f9c', rot=-15)}
<!-- edge washi corners -->
{tape(-40, 962, 260, 46, 18, 'washi-indigo.png')}
{tape(1660, 26, 260, 46, -22, 'washi-coral.png')}
{tape(-50, 40, 240, 44, -20, 'washi-sakura.png')}
{tape(1700, 980, 260, 46, 16, 'washi-matcha.png')}
</svg>'''

(BUILD/'wallpaper.svg').write_text(svg, encoding='utf-8')
subprocess.run(['rsvg-convert', str(BUILD/'wallpaper.svg'), '-w', '1920', '-h', '1080', '-o', str(ROOT/'assets/wallpaper-anime-paper.png')], check=True)
im = Image.open(ROOT/'assets/wallpaper-anime-paper.png').convert('RGB')
print('wallpaper', im.size)
im.resize((960,540)).save(BUILD/'wallpaper-preview.jpg', quality=88)

# ---------- 3) torn paper overlay sheets for HUD (light + dark) ----------
def torn_poly(x0, y0, x1, y1, seed=1, amp=7):
    rnd = random.Random(seed)
    pts = []
    n = 34
    for i in range(n+1):
        t = i/n; xx = x0 + (x1-x0)*t
        pts.append((xx, y0 + rnd.uniform(-amp, amp)))
    for i in range(1, 9):
        t = i/8; yy = y0 + (y1-y0)*t
        pts.append((x1 + rnd.uniform(-amp, amp), yy))
    for i in range(1, n+1):
        t = i/n; xx = x1 - (x1-x0)*t
        pts.append((xx, y1 + rnd.uniform(-amp, amp)))
    for i in range(1, 9):
        t = i/8; yy = y1 - (y1-y0)*t
        pts.append((x0 + rnd.uniform(-amp, amp), yy))
    return pts

def sheet_layer(W, H, box, seed, fill, edge_alpha=70, tex_file='paper-ivory-tile.png', alpha=236, amp=8, rotation=0.0):
    x0,y0,x1,y1 = box
    pts = torn_poly(x0,y0,x1,y1,seed,amp)
    mask = Image.new('L',(W,H),0); d=ImageDraw.Draw(mask); d.polygon(pts, fill=alpha)
    if rotation:
        mask = mask.rotate(rotation, center=((x0+x1)/2,(y0+y1)/2), resample=Image.BICUBIC)
    # shadow
    shadow = Image.new('L',(W,H),0); shadow.paste(mask,(6,9)); shadow = shadow.filter(ImageFilter.GaussianBlur(9))
    layer = Image.new('RGBA',(W,H),(0,0,0,0))
    layer.alpha_composite(Image.merge('RGBA',(Image.new('L',(W,H),40),Image.new('L',(W,H),28),Image.new('L',(W,H),22),shadow.point(lambda a:int(a*0.34)))))
    # textured fill
    if tex_file:
        tile = Image.open(TEX/tex_file).convert('RGB').resize((512,512), Image.LANCZOS)
        # tint tile toward fill colour
        tint = Image.new('RGB',(W,H), fill[:3]); tile_full = Image.new('RGB',(W,H))
        for yy in range(0,H,512):
            for xx in range(0,W,512):
                tile_full.paste(tile,(xx,yy))
        # blend tile with tint: 78% tint, 22% tile luminance
        tarr = np.asarray(tile_full,dtype=np.float32); lum = tarr.mean(axis=2,keepdims=True)
        fill_arr = np.array(fill[:3],dtype=np.float32)
        tex_arr = np.clip(fill_arr[None,None,:] * (0.90 + (lum-128)/255.0*0.18),0,255).astype(np.uint8)
        body = Image.fromarray(tex_arr,'RGB').convert('RGBA'); body.putalpha(mask)
    else:
        body = Image.new('RGBA',(W,H),fill); body.putalpha(mask)
    layer.alpha_composite(body)
    # thin pencil edge outline
    edge = mask.filter(ImageFilter.FIND_EDGES)
    edge_rgb = Image.new('RGBA',(W,H),(95,72,58,0)); edge_rgb.putalpha(edge.point(lambda a: min(90,int(a*0.5))))
    layer.alpha_composite(edge_rgb)
    return layer

def washi_paste(layer, file, cx, cy, w, h, angle, op=235):
    t = Image.open(TEX/file).convert('RGBA').resize((int(w),int(h)), Image.LANCZOS)
    a = t.split()[3].point(lambda v:int(v*op/255)); t.putalpha(a)
    t = t.rotate(angle, expand=True, resample=Image.BICUBIC)
    layer.alpha_composite(t, (int(cx-t.width/2), int(cy-t.height/2)))

def build_overlay(dark=False):
    W,H=1920,1080
    base = Image.new('RGBA',(W,H),(0,0,0,0))
    fill = (31,29,40,255) if dark else (251,245,233,255)
    tex = 'paper-fiber-only'
    # left & right columns + top clock banner, with slight hand-placed rotations
    for box, seed, rot in [((52,26,474,1056), 11, 0.35), ((1480,26,1902,1056), 23, -0.35), ((556,30,1364,246), 31, -0.25)]:
        layer = sheet_layer(W,H,box,seed,fill,tex_file=None,alpha=238,amp=7, rotation=rot)
        if dark:
            # subtle fibre overlay
            fib = Image.open(TEX/'paper-fiber.png').convert('RGBA').resize((512,512))
            tile = Image.new('RGBA',(W,H),(0,0,0,0))
            for yy in range(0,H,512):
                for xx in range(0,W,512): tile.alpha_composite(fib,(xx,yy))
            # mask tile by layer alpha
            m = layer.split()[3]
            ta = ImageChops.multiply(tile.split()[3], m)
            tile.putalpha(ta); layer.alpha_composite(tile)
        base.alpha_composite(layer)
    # translucent tape accents on sheets
    washi_paste(base, 'washi-coral.png', 300, 46, 190, 42, 3, 232)
    washi_paste(base, 'washi-sakura.png', 1650, 44, 190, 42, -4, 232)
    washi_paste(base, 'washi-indigo.png', 1504, 70, 120, 36, 68, 220) if False else None
    washi_paste(base, 'washi-matcha.png', 1250, 40, 170, 38, 2, 230)
    washi_paste(base, 'washi-indigo.png', 760, 252, 170, 38, -1, 230)
    washi_paste(base, 'washi-sakura.png', 250, 1036, 170, 38, -2, 232)
    washi_paste(base, 'washi-coral.png', 1720, 1036, 170, 38, 2, 232)
    return base

light = build_overlay(False); light.save(ROOT/'assets/scrim-overlay.png')
dark = build_overlay(True); dark.save(ROOT/'assets/scrim-overlay-dark.png')
print('overlays written')

# preview of overlay over wallpaper to judge alignment
comp = Image.open(ROOT/'assets/wallpaper-anime-paper.png').convert('RGBA')
comp.alpha_composite(light)
comp.convert('RGB').resize((1280,720)).save(BUILD/'wallpaper-with-sheets-preview.jpg', quality=88)
print('done')
