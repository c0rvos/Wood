from PIL import Image,ImageDraw
from pathlib import Path

out=Path("frontend/public")
ink="#392039"
cream="#fff6d9"
peach="#f2b890"
img=Image.new("RGBA",(32,32))
d=ImageDraw.Draw(img)


def rect(x,y,x1,y1,c):
    d.rectangle((x,y,x1,y1),c)


def row(y,x,c):
    d.line((x,y,31-x,y),c)


for start,end,x in [(9,9,12),(10,10,9),(11,11,7),(12,12,6),(13,14,5),(15,17,4),
                    (18,22,3),(23,25,4),(26,26,5),(27,27,7),(28,28,9)]:
    for y in range(start,end+1):
        row(y,x,ink)
        if y!=9 and y!=28:
            row(y,x+1,peach)
            row(y,x+2,cream)
for x in [8,19]:
    rect(x,27,x+4,29,ink)
    rect(x+1,27,x+3,28,peach)
    rect(x+1,26,x+3,27,cream)
row(27,13,peach)
row(26,11,cream)
row(10,12,cream)
row(11,9,cream)
row(12,8,cream)
for x in [10,20]:
    rect(x,17,x+1,20,ink)
rect(14,20,14,20,ink)
rect(17,20,17,20,ink)
rect(15,21,16,21,ink)
for x in [7,21]:
    rect(x,21,x+3,22,"#ff9d91")
    rect(x+1,21,x+1,21,"#ffc4ac")
for x in [2,26]:
    rect(x,21,x+3,24,ink)
    rect(x+1,21,x+2,23,cream)
    rect(x+1,24,x+2,24,peach)
    rect(x+1,25,x+2,25,ink)
rect(15,6,16,9,ink)
rect(16,7,16,9,"#88be48")
for y,x,s in [(1,20,"#####"),(2,18,"##lllg#"),(3,17,"#llgggg#"),
              (4,16,"#lggggd#"),(5,16,"#gggdd#"),(6,15,"#gdd##"),(7,15,"#g##"),
              (3,7,"#####"),(4,6,"#llgg###"),(5,6,"#lgggggg#"),
              (6,7,"#ggggddg#"),(7,8,"##ddddd#"),(8,10,"#####")]:
    for i,c in enumerate(s):
        d.point((x+i,y),{"#":ink,"l":"#e5f994","g":"#a9da53","d":"#569444"}[c])
img.save(out/"wood-sprite.png")
