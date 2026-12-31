# Home-screen icons in your club colours:  python tools/make_icons.py static "#111111" "#C8102E"
# (background colour, ball colour). Needs: pip install cairocffi
import cairocffi as cairo, math, sys
import sys
def _rgb(h): h=h.lstrip("#"); return tuple(int(h[i:i+2],16)/255 for i in (0,2,4))
NAVY=_rgb(sys.argv[2] if len(sys.argv)>2 else "#111111"); GOLD=_rgb(sys.argv[3] if len(sys.argv)>3 else "#C8102E")
def draw(size, path, scale=1.0):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size); c = cairo.Context(s)
    c.set_source_rgb(*NAVY); c.paint()
    r = size*0.36*scale; cx = cy = size/2
    c.set_source_rgb(*GOLD); c.arc(cx, cy, r, 0, 2*math.pi); c.fill()
    c.save(); c.arc(cx, cy, r, 0, 2*math.pi); c.clip()
    c.set_source_rgb(*NAVY); c.set_line_width(size*0.028*scale)
    for k in range(3):
        a = k*2*math.pi/3 + math.pi/6
        ox, oy = cx + math.cos(a)*r*1.25, cy + math.sin(a)*r*1.25
        for rr in (r*1.05, r*0.72):
            c.new_sub_path(); c.arc(ox, oy, rr, 0, 2*math.pi); c.stroke()
    c.restore()
    c.set_source_rgb(*NAVY); c.set_line_width(size*0.02*scale); c.arc(cx, cy, r, 0, 2*math.pi); c.stroke()
    s.write_to_png(path)
out=sys.argv[1]
draw(192,f"{out}/icon-192.png"); draw(512,f"{out}/icon-512.png"); draw(512,f"{out}/icon-maskable-512.png",scale=0.8)
draw(180,f"{out}/apple-touch-icon.png"); draw(32,f"{out}/favicon-32.png")
