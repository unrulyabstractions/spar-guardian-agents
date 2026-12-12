# Every pair of text lines on a page whose boxes overlap (pdftotext -bbox-layout). Prints page, both lines.
import re,sys,subprocess,html
x=subprocess.run(["pdftotext","-bbox-layout",sys.argv[1],"-"],capture_output=True,text=True).stdout
n=0
for pi,page in enumerate(re.findall(r"<page.*?</page>",x,flags=re.S),1):
    lines=[]
    for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>',page,flags=re.S):
        x0,y0,x1,y1=map(float,m.groups()[:4]); words=" ".join(html.unescape(w) for w in re.findall(r">([^<]*)</word>",m.group(5)))
        lines.append((x0,y0,x1,y1,words))
    for i in range(len(lines)):
        a=lines[i]
        for b in lines[i+1:]:
            ox=min(a[2],b[2])-max(a[0],b[0]); oy=min(a[3],b[3])-max(a[1],b[1])
            ha=a[3]-a[1]; hb=b[3]-b[1]
            if ox>2 and oy>0.35*min(ha,hb):
                n+=1; print(f"p{pi}: [{a[4][:60]}] x [{b[4][:60]}]")
print("overlaps:",n)
