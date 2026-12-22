"""Componentes visuais do Jarbas. As cores e dimensões são compartilhadas pelas janelas."""
import ctypes
import tkinter as tk
from tkinter import ttk
import numpy as np
from PIL import Image, ImageDraw, ImageTk, ImageFilter

BG = "#0c1018"
PANEL = "#151c28"
FIELD = "#0e1520"
SOFT = "#222e40"
EDGE = "#293649"
INK = "#f2f6ff"
MUTED = "#a5b4ca"
MINT = "#65e6ca"
VIOLET = "#b4a5ff"
RED = "#ff9ca6"


def font(size=14, bold=False):
    return ("Segoe UI Semibold" if bold else "Segoe UI", -size)


def frame(parent, color=None, **kw):
    return tk.Frame(parent, bg=color or parent["bg"], **kw)


def row(parent, **kw):
    bar = frame(parent)
    bar.pack(fill="x", **kw)
    return bar


def label(parent, text, size=14, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, font=font(size,bold), fg=color, bg=parent["bg"],
                    anchor="w", justify="left", bd=0, **kw)


def card(parent, color=PANEL, pad=18, radius=15):
    outer = frame(parent,color)
    # Pequenos cantos suavizados preservam o redimensionamento nativo do Tk.
    r = radius
    im = Image.new("RGB",(6*r,6*r),parent["bg"])
    ImageDraw.Draw(im).rounded_rectangle((0,0,6*r-1,6*r-1),3*r,color)
    im = im.resize((2*r,2*r),Image.Resampling.LANCZOS)
    for x in (0,1):
        for y in (0,1):
            img = ImageTk.PhotoImage(im.crop((x*r,y*r,(x+1)*r,(y+1)*r)),master=parent)
            corner = tk.Label(outer,image=img,bd=0)
            corner.image = img
            corner.place(relx=x,rely=y,anchor=("s" if y else "n")+("e" if x else "w"))
    outer.body = frame(outer)
    outer.body.pack(fill="both",expand=True,padx=pad,pady=pad)
    return outer


class Button(tk.Canvas):
    def __init__(self,parent,text,command,kind="soft",icon="",height=36,width=None):
        self.caption, self.command, self.icon = text,command,icon
        self.kind = kind
        self.hover = False
        import tkinter.font as tkfont
        width = width or tkfont.Font(root=parent,font=font(13,True)).measure(text)+30+(23 if icon else 0)
        super().__init__(parent,width=width,height=height,bg=parent["bg"],bd=0,
                         highlightthickness=0,takefocus=1,cursor="hand2")
        self.bind("<Configure>",self.paint)
        self.bind("<Enter>",lambda e:self.highlight(True))
        self.bind("<Leave>",lambda e:self.highlight(False))
        self.bind("<FocusIn>",self.paint)
        self.bind("<FocusOut>",self.paint)
        self.bind("<ButtonRelease-1>",lambda e:self.invoke() if 0<=e.x<self.winfo_width() and 0<=e.y<self.winfo_height() else None)
        for key in ("<Return>","<space>"):
            self.bind(key,lambda e:self.invoke())

    def invoke(self):
        return self.command()

    def highlight(self,value):
        self.hover = value
        self.paint()

    def update_style(self,kind=None,text=None,icon=None):
        if kind is not None:
            self.kind = kind
        if text is not None:
            self.caption = text
        if icon is not None:
            self.icon = icon
        self.paint()

    def paint(self,event=None):
        w,h = self.winfo_width(),self.winfo_height()
        if min(w,h)<5:
            return
        base,hover,fg = {
            "main":(MINT,"#94f6df","#0b2724"),
            "soft":(SOFT,"#31415a",INK),
            "flat":(self["bg"],SOFT,MUTED),
            "danger":("#39232f","#583141",RED),
            "on":("#193b3d","#224d4b",MINT),
            "preset":("#353053","#46426a","#dbd2ff")
        }[self.kind]
        self.delete("all")
        image = Image.new("RGB",(w*2,h*2),self["bg"])
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((0,0,w*2-1,h*2-1),17,fill=hover if self.hover else base,
                               outline=MINT if self.focus_get() is self else None,width=3)
        self.background = ImageTk.PhotoImage(image.resize((w,h),Image.Resampling.LANCZOS),master=self)
        self.create_image(0,0,anchor="nw",image=self.background)
        text = self.create_text(w/2,h/2-1,text=self.caption,font=font(13,True),fill=fg)
        if self.icon:
            a,_,b,_ = self.bbox(text)
            self.move(text,11,0)
            self.create_text((w-b+a)/2-5,h/2,text=self.icon,font=("Segoe MDL2 Assets",-15),fill=fg)


def buttons(parent,*items,height=36,gap=7,**kw):
    line = row(parent,**kw)
    result = []
    for i,args in enumerate(items):
        btn = Button(line,*args,height=height,width=10)
        btn.pack(side="left",expand=True,fill="x",padx=(gap if i else 0,0))
        result.append(btn)
    return result


def style(root):
    root.configure(bg=BG)
    root.option_add("*Font",font())
    root.option_add("*TCombobox*Listbox.background",SOFT)
    root.option_add("*TCombobox*Listbox.foreground",INK)
    root.option_add("*TCombobox*Listbox.selectBackground","#32685e")
    theme = ttk.Style(root)
    theme.theme_use("clam")
    theme.configure(".",font=font(),background=PANEL,foreground=INK,borderwidth=0)
    for item in ("TEntry","TCombobox"):
        theme.configure(item,padding=7,fieldbackground=FIELD,foreground=INK,
                        insertcolor=INK,bordercolor=EDGE,lightcolor=FIELD,darkcolor=FIELD,
                        arrowcolor=MUTED,background=FIELD,selectbackground=SOFT,selectforeground=INK)
        theme.map(item,fieldbackground=[("readonly",FIELD)],foreground=[("readonly",INK)],
                  bordercolor=[("focus",MINT)],background=[("active",SOFT)])
    theme.configure("Horizontal.TProgressbar",background=MINT,troughcolor=EDGE,
                    lightcolor=MINT,darkcolor=MINT,bordercolor=EDGE,thickness=6)
    for axis in ("Vertical","Horizontal"):
        base = axis+".Scrollbar"
        theme.layout(axis+".TScrollbar",[(base+".trough",{"sticky":"nswe","children":[
            (base+".thumb",{"sticky":"nswe","expand":True})]})])
        theme.configure(axis+".TScrollbar",background=EDGE,troughcolor=FIELD,gripcount=0,
                        bordercolor=FIELD,lightcolor=EDGE,darkcolor=EDGE,arrowsize=9)
        theme.map(axis+".TScrollbar",background=[("active",MUTED),("disabled",FIELD)])
    theme.configure("TCheckbutton",font=font(),foreground=INK,indicatorbackground=FIELD)
    def toggle(active):
        im = Image.new("RGB",(90,44),PANEL)
        brush = ImageDraw.Draw(im)
        brush.rounded_rectangle((1,2,75,41),20,fill=MINT if active else "#41506a")
        left = 41 if active else 7
        brush.ellipse((left,8,left+28,36),fill=BG if active else INK)
        return ImageTk.PhotoImage(im.resize((45,22),Image.Resampling.LANCZOS),master=root)
    root.switches = [toggle(False),toggle(True)]
    theme.element_create("Jarbas.switch","image",root.switches[0],("selected",root.switches[1]))
    theme.layout("TCheckbutton",[("Jarbas.switch",{"side":"left"}),
                                 ("Checkbutton.label",{"side":"left","sticky":"w"})])
    theme.map("TCheckbutton",background=[("active",PANEL)],
              indicatorbackground=[("selected",MINT)],indicatorforeground=[("selected",BG)])
    theme.configure("Treeview",fieldbackground=FIELD,background=FIELD,foreground=INK,
                    bordercolor=FIELD,lightcolor=FIELD,darkcolor=FIELD,
                    rowheight=36,font=font(14),borderwidth=0)
    theme.configure("Treeview.Heading",background=SOFT,foreground=MUTED,font=font(13,True),
                    relief="flat",padding=6)
    theme.map("Treeview",background=[("selected","#224745")],foreground=[("selected",MINT)])
    theme.map("Treeview.Heading",background=[("active",EDGE)])
    mark = Image.new("RGBA",(64,64),BG)
    draw = ImageDraw.Draw(mark)
    for i,l in enumerate((12,30,48,23,38,16)):
        draw.rounded_rectangle((7+i*9,32-l/2,12+i*9,32+l/2),3,fill=MINT)
    root.logo = ImageTk.PhotoImage(mark,master=root)
    root.iconphoto(True,root.logo)


def window(win,title,width,height,minw,minh):
    win.title(title)
    win.configure(bg=BG)
    maxh = win.winfo_screenheight()-80
    win.geometry(f"{min(width,win.winfo_screenwidth()-36)}x{min(height,maxh)}")
    win.minsize(minw,min(minh,maxh))
    def dark():
        if win.winfo_exists():
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd,20,ctypes.byref(ctypes.c_int(1)),4)
    win.after_idle(dark)


def editor(parent,height=4,readonly=False):
    holder = frame(parent,FIELD)
    holder.pack(fill="both",expand=True)
    text = tk.Text(holder,height=height,width=2,wrap="word",bg=FIELD,fg=INK,
                   font=font(15),selectbackground="#315a61",insertbackground=MINT,
                   highlightthickness=0,bd=0,padx=14,pady=11,spacing2=3)
    scroll = ttk.Scrollbar(holder,command=text.yview)
    scroll.pack(side="right",fill="y")
    def scroll_position(first,last):
        scroll.set(first,last)
        if float(first)<=0 and float(last)>=1:
            scroll.pack_forget()
        elif not scroll.winfo_manager():
            scroll.pack(side="right",fill="y",before=text)
    text.configure(yscrollcommand=scroll_position)
    text.pack(fill="both",expand=True)
    if readonly:
        text.configure(state="disabled")
    return text


_angle = np.linspace(0,2*np.pi,181)
_layers = np.linspace(0,1,37)[:,None]
_rays = np.stack((np.cos(_angle),np.sin(_angle)),axis=-1)
_rest = .53 + .34*_layers


class WaveMotion:
    """Suaviza a saída de áudio pelo tempo decorrido entre quadros."""
    def __init__(self):
        self.last = None
        self.level = self.phase = 0.
        self.bands = np.zeros(11)

    def advance(self, playback, now):
        dt = .016 if self.last is None else min(.06, max(0., now-self.last))
        self.last = now
        volume, bands = playback.spectrum(now) if playback else (0., 0.)
        target = min(1., volume**.68)
        self.level += (target-self.level) * (1-np.exp(-dt/(.055 if target > self.level else .135)))
        self.bands += (bands-self.bands) * (1-np.exp(-dt/.075))
        if self.level < .009 and not volume:
            self.level = self.phase = 0.
            self.bands.fill(0)
        else:
            self.phase += dt*(2.4 + self.level*4 + self.bands[5]*2)


def orb_image(size, level=0., bands=None, phase=0.):
    """Trama compacta em repouso. A voz abre e desloca as curvas."""
    n = size*2
    c = n/2
    a,t = _angle,_layers
    bass,mid,high = (0.,0.,0.) if bands is None else (
        np.mean(bands[:4]), np.mean(bands[4:8]), np.mean(bands[8:]))
    wave = (.38+.39*t
            + .115*np.sin(3*a+4*t+phase)
            + .058*np.cos(5*a-3*t-.7*phase)
            + .095*bass*np.sin(2*a+6*t+.45*phase)
            + .075*mid*np.sin(7*a+5*t-1.3*phase)
            + .065*high*np.cos(11*a-5*t+1.6*phase))
    mix = 1-(1-level)**3
    radius = (1-mix)*_rest + mix*wave
    radius *= (.46+.54*level**.65)/max(.94,radius.max()+.025)
    curves = c + c*radius[:,:,None]*_rays
    lines = Image.new("RGBA",(n,n))
    draw = ImageDraw.Draw(lines)
    # Pinte os anéis principais por último para não apagá-los na transição.
    for j in sorted(range(len(curves)),key=lambda i:i%4==0):
        curve = curves[j]
        color = tuple(min(255,int(x+(y-x)*j/(len(curves)-1)+level*30))
                      for x,y in zip((150,133,255),(55,240,199)))
        # As linhas intermediárias aparecem conforme o círculo se abre.
        if j%4:
            if not mix:
                continue
            color += (int(255*mix),)
        elif mix<1:
            draw.line(curve.ravel().tolist(),color+(int(255*(1-mix)),),width=2)
        draw.line(curve.ravel().tolist(),color,width=1)
    out = Image.new("RGB",(size,size),BG)
    lines = lines.resize((size,size), Image.Resampling.BILINEAR)
    glow = lines.resize((size//2,size//2),Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(size*.018))
    for layer in (glow.resize((size,size),Image.Resampling.BILINEAR),lines):
        out.paste(layer,(0,0),layer)
    return out
