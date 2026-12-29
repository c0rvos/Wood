"""Dress the original WOOD sprite for the desktop and Android code labs."""
from pathlib import Path
from PIL import Image, ImageDraw

assets=Path(__file__).resolve().parents[1]/"frontend/public"
sprite=Image.new("RGBA",(44,41))
sprite.alpha_composite(Image.open(assets/"wood-sprite.png").convert("RGBA"),(6,0))
draw=ImageDraw.Draw(sprite)
ink="#2c2540"
teal="#328589"
light="#84ffe0"
white="#fffcef"
blue="#c0dfed"

def box(x,y,w,h,color):
    draw.rectangle((x,y,x+w-1,y+h-1),color)

# Goggles
for x in (12,23):
    box(x,15,9,7,ink)
    box(x+1,16,7,5,"#adeddc")
    box(x+3,17,2,4,ink)
    box(x+1,16,2,1,white)
    box(x+5,20,2,1,white)
box(21,17,2,2,ink)
box(10,16,2,2,ink)
box(32,16,2,2,ink)
# Coat, lapels and stethoscope
box(11,25,22,12,ink)
box(9,27,26,8,ink)
box(10,28,24,6,blue)
box(12,26,20,10,white)
for x in (13,25):
    box(x,37,6,2,ink)
    box(x,36,6,1,teal)
for i in range(6):
    box(16+i,25+i,12-2*i,1,teal)
    box(15+i,26+i,2,1,blue)
    box(27-i,26+i,2,1,blue)
for y in (32,34):
    box(21,y,1,1,ink)
draw.line([(14,25),(14,30),(15,31),(17,31),(18,30),(18,27)],ink)
box(15,30,2,2,teal)
box(26,29,4,5,blue)
box(27,30,2,2,teal)
box(26,33,4,1,teal)
# Glass flask
box(33,22,5,2,ink)
box(34,24,3,4,ink)
box(35,23,1,6,blue)
for i in range(4):
    box(33-i,27+i,5+2*i,1,ink)
    box(34-i,27+i,3+2*i,1,blue if i<2 else light)
box(30,31,11,3,ink)
box(31,31,9,2,teal)
box(32,30,2,2,white)
for x,y in ((34,19),(38,15),(35,10),(5,24)):
    box(x,y,2,2,light)
sprite.save(assets/"doctor.png")
