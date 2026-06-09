"""
╔══════════════════════════════════════════════════════════════╗
║   ORGANIZADOR DE MÍDIA  —  André Luiz  Nº 10439             ║
║   Renomeador  +  Classificador IA  +  Organizar por Data    ║
╚══════════════════════════════════════════════════════════════╝
"""

import os, re, json, time, shutil, base64, threading, io
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
from pathlib import Path

import requests
from PIL import Image
import exifread
import cv2

# ══════════════════════════════════════════════════════════════
#  PALETA
# ══════════════════════════════════════════════════════════════
BG      = "#0f1117"; BG2 = "#181b24"; BG3 = "#1e2230"
CARD    = "#242838"; BORDER = "#2e3347"
ACCENT  = "#4f8ef7"; GREEN  = "#3ecf6e"; RED    = "#f05050"
YELLOW  = "#f5c542"; PURPLE = "#a06ef5"; CYAN   = "#3ecfcf"
ORANGE  = "#f5844a"
TXT     = "#e8eaf0"; TXT2 = "#8890a8"; TXT3 = "#555d78"
FN  = ("Consolas", 10); FNB = ("Consolas", 10, "bold")
FNS = ("Consolas", 9);  FNBIG = ("Consolas", 13, "bold")

# ── Tipos de arquivo ──────────────────────────────────────────
EXT_FOTO  = {".jpg",".jpeg",".png",".webp",".bmp",".tiff",".tif",".heic"}
EXT_VIDEO = {".mp4",".mov",".avi",".mkv",".m4v",".wmv",".3gp",".flv",".ts"}
EXT_DOC   = {".pdf",".doc",".docx",".xls",".xlsx",".txt",".odt",".csv"}

CATEGORIAS = ["Trabalho", "Família", "Paisagens", "Documentos", "Outros"]
COR_CAT = {
    "Trabalho":   YELLOW, "Família":    GREEN,
    "Paisagens":  CYAN,   "Documentos": PURPLE, "Outros": TXT3,
}

LOG_CLASS = os.path.join(os.path.expanduser("~"), "classificador_log.json")
LOG_RENAM = os.path.join(os.path.expanduser("~"), "renomeador_log.json")

# ── Prompts IA ────────────────────────────────────────────────
PROMPT_FOTO = """You are an image classifier. Look at this image carefully and classify it into EXACTLY ONE category.

Categories:
- Trabalho: railway tracks, ballast, railroad equipment, work uniform, industrial machinery, locomotives, construction site, Portex or RUMO company context
- Família: people at home, family gatherings, birthdays, children playing, domestic environment, indoor social events, selfies in personal settings
- Paisagens: nature, beach, mountains, city skyline, travel photos, parks, sky, landscapes without work context
- Documentos: paper documents, printed text, receipts, forms, computer screens showing text/spreadsheets, whiteboards
- Outros: memes, digital art, screenshots of apps, games, unclear or abstract images

Reply with ONLY one word from this list: Trabalho, Família, Paisagens, Documentos, Outros
No explanation. Just the category word."""

PROMPT_VIDEO = """You are a video classifier. This is a frame extracted from a video. Classify the video into EXACTLY ONE category.

Categories:
- Trabalho: railway tracks, ballast, railroad work, work uniform, industrial machinery, locomotives, construction
- Família: people at home, family moments, celebrations, children, domestic scenes, personal recordings
- Paisagens: nature scenes, travel footage, city views, landscapes, outdoor scenery
- Documentos: screen recordings, document scans, text on screen, tutorials showing software
- Outros: gaming footage, digital content, unclear scenes, abstract content

Reply with ONLY one word: Trabalho, Família, Paisagens, Documentos, Outros
No explanation. Just the category word."""


# ══════════════════════════════════════════════════════════════
#  FUNÇÕES COMPARTILHADAS — utilitários
# ══════════════════════════════════════════════════════════════

def fmt_tam(b):
    for u in ["B","KB","MB","GB"]:
        if b < 1024: return f"{b:.0f} {u}"
        b /= 1024
    return f"{b:.1f} TB"

def listar_arquivos_todos(pasta, recursivo=False):
    """Lista fotos, vídeos e docs."""
    ext_todas = EXT_FOTO | EXT_VIDEO | EXT_DOC
    arquivos = []
    try:
        if recursivo:
            for raiz, _, nomes in os.walk(pasta):
                for n in nomes:
                    if Path(n).suffix.lower() in ext_todas:
                        arquivos.append(os.path.join(raiz, n))
        else:
            for n in sorted(os.listdir(pasta)):
                cp = os.path.join(pasta, n)
                if os.path.isfile(cp) and Path(n).suffix.lower() in ext_todas:
                    arquivos.append(cp)
    except Exception:
        pass
    return sorted(arquivos)

def listar_arquivos_renomear(diretorio, extensao=None, recursivo=False):
    """Lista qualquer arquivo para o renomeador."""
    arqs = []
    try:
        if recursivo:
            for raiz, _, nomes in os.walk(diretorio):
                for n in nomes:
                    cp = os.path.join(raiz, n)
                    if extensao and not n.lower().endswith(extensao.lower()): continue
                    arqs.append({"nome": n, "caminho": cp,
                                 "pasta": os.path.relpath(raiz, diretorio),
                                 "tamanho": os.path.getsize(cp)})
        else:
            for n in os.listdir(diretorio):
                cp = os.path.join(diretorio, n)
                if not os.path.isfile(cp): continue
                if extensao and not n.lower().endswith(extensao.lower()): continue
                arqs.append({"nome": n, "caminho": cp, "pasta": ".",
                             "tamanho": os.path.getsize(cp)})
    except Exception:
        pass
    return sorted(arqs, key=lambda a: a["nome"].lower())


# ══════════════════════════════════════════════════════════════
#  FUNÇÕES DO CLASSIFICADOR
# ══════════════════════════════════════════════════════════════

def extrair_data_exif(caminho):
    try:
        with open(caminho, "rb") as f:
            tags = exifread.process_file(f, stop_tag="EXIF DateTimeOriginal", details=False)
        tag = tags.get("EXIF DateTimeOriginal") or tags.get("Image DateTime")
        if tag:
            return datetime.strptime(str(tag), "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    return None

def extrair_data_nome(nome):
    for p in [r"(\d{4})(\d{2})(\d{2})", r"(\d{4})-(\d{2})-(\d{2})", r"(\d{4})_(\d{2})_(\d{2})"]:
        m = re.search(p, nome)
        if m:
            try:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                pass
    return None

def obter_data(caminho):
    nome = os.path.basename(caminho)
    return (extrair_data_exif(caminho)
            or extrair_data_nome(nome)
            or datetime.fromtimestamp(os.path.getmtime(caminho)))

def imagem_para_b64(img_pil, max_px=768):
    img_pil.thumbnail((max_px, max_px), Image.LANCZOS)
    buf = io.BytesIO()
    img_pil.convert("RGB").save(buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def foto_para_b64(caminho, max_px=768):
    try:
        return imagem_para_b64(Image.open(caminho), max_px)
    except Exception:
        return None

def video_frame_para_b64(caminho, max_px=768):
    try:
        cap = cv2.VideoCapture(caminho)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, total // 2)
        ret, frame = cap.read()
        cap.release()
        if not ret: return None
        return imagem_para_b64(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), max_px)
    except Exception:
        return None

def chamar_ia(b64, prompt, url, modelo):
    payload = {
        "model": modelo,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
        ]}],
        "max_tokens": 15, "temperature": 0.05,
    }
    try:
        r = requests.post(f"{url.rstrip('/')}/v1/chat/completions", json=payload, timeout=45)
        r.raise_for_status()
        texto = r.json()["choices"][0]["message"]["content"].strip()
        for cat in CATEGORIAS:
            if cat.lower() in texto.lower():
                return cat
        return "Outros"
    except requests.exceptions.Timeout:
        return "TIMEOUT"
    except Exception:
        return "Outros"

def classificar_arquivo(caminho, url, modelo):
    ext = Path(caminho).suffix.lower()
    if ext in EXT_DOC:   return "Documentos", "doc"
    if ext in EXT_FOTO:
        b64 = foto_para_b64(caminho)
        return (chamar_ia(b64, PROMPT_FOTO, url, modelo) if b64 else "Outros"), "foto"
    if ext in EXT_VIDEO:
        b64 = video_frame_para_b64(caminho)
        return (chamar_ia(b64, PROMPT_VIDEO, url, modelo) if b64 else "Outros"), "video"
    return "Outros", "outro"

def montar_destino_categoria(pasta_destino, tipo, categoria, data, nome):
    """Estrutura: destino/Fotos/Família/2024/2024-03/foto.jpg"""
    ano = data.strftime("%Y"); mes = data.strftime("%Y-%m")
    if tipo == "video":
        return os.path.join(pasta_destino, "Videos", categoria, ano, mes, nome)
    elif tipo == "doc":
        return os.path.join(pasta_destino, "Documentos", ano, mes, nome)
    else:
        return os.path.join(pasta_destino, "Fotos", categoria, ano, mes, nome)

def montar_destino_data(pasta_destino, tipo, data, nome):
    """Estrutura: destino/Fotos/2024/2024-03/foto.jpg  (só por data, sem IA)"""
    ano = data.strftime("%Y"); mes = data.strftime("%Y-%m")
    if tipo == "video":
        return os.path.join(pasta_destino, "Videos", ano, mes, nome)
    elif tipo == "doc":
        return os.path.join(pasta_destino, "Documentos", ano, mes, nome)
    else:
        return os.path.join(pasta_destino, "Fotos", ano, mes, nome)

def detectar_tipo(caminho):
    ext = Path(caminho).suffix.lower()
    if ext in EXT_VIDEO: return "video"
    if ext in EXT_DOC:   return "doc"
    return "foto"


# ══════════════════════════════════════════════════════════════
#  FUNÇÕES DO RENOMEADOR
# ══════════════════════════════════════════════════════════════

def executar_renomear(diretorio, pares):
    ok = err = 0; log = []
    for antes, depois in pares:
        ca = os.path.join(diretorio, antes)
        cd = os.path.join(diretorio, depois)
        if os.path.exists(cd) and ca != cd:
            base, ext = os.path.splitext(cd)
            i = 1
            while os.path.exists(f"{base}_C{i}{ext}"): i += 1
            cd = f"{base}_C{i}{ext}"; depois = os.path.basename(cd)
        try:
            os.rename(ca, cd); ok += 1; log.append(("ok", antes, depois))
        except Exception as e:
            err += 1; log.append(("err", antes, str(e)))
    return ok, err, log

def salvar_log_renomear(pares, diretorio):
    dados = []
    if os.path.exists(LOG_RENAM):
        try:
            with open(LOG_RENAM, "r", encoding="utf-8") as f: dados = json.load(f)
        except: dados = []
    dados.append({"data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                  "op": "rename", "dir": diretorio,
                  "arqs": [{"a": a, "d": d} for a, d in pares]})
    with open(LOG_RENAM, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)

# ── Geradores de pares de renomeação ─────────────────────────

def g_prefixo(arqs, pre, suf):
    res = []
    for a in arqs:
        stem, ext = Path(a["nome"]).stem, Path(a["nome"]).suffix
        novo = f"{pre}{stem}{suf}{ext}"
        if novo != a["nome"]: res.append((a["nome"], novo))
    return res

def g_seq(arqs, base, ini, zeros):
    return [(a["nome"], f"{base}_{str(ini+i).zfill(zeros) if zeros else str(ini+i)}{Path(a['nome']).suffix}")
            for i, a in enumerate(arqs)]

def g_subst(arqs, busca, troca):
    return [(a["nome"], a["nome"].replace(busca, troca))
            for a in arqs if busca in a["nome"]]

def g_caixa(arqs, modo):
    res = []
    for a in arqs:
        n, e = Path(a["nome"]).stem, Path(a["nome"]).suffix
        if modo == "lower":   novo = n.lower() + e.lower()
        elif modo == "upper": novo = n.upper() + e
        elif modo == "title": novo = n.replace("_"," ").replace("-"," ").title().replace(" ","_") + e
        else:
            palavras = re.split(r"[_\-\s]+", n)
            novo = palavras[0].lower() + "".join(p.capitalize() for p in palavras[1:]) + e
        if novo != a["nome"]: res.append((a["nome"], novo))
    return res

def g_espacos(arqs, modo):
    sub = {"under":"_","hifen":"-","rem":""}[modo]
    return [(a["nome"], a["nome"].replace(" ", sub)) for a in arqs if " " in a["nome"]]

def g_ext(arqs, de, para):
    de  = de  if de.startswith(".")  else "."+de
    para= para if para.startswith(".") else "."+para
    return [(a["nome"], Path(a["nome"]).stem + para)
            for a in arqs if a["nome"].lower().endswith(de.lower())]

def g_data_nome(arqs, modo, pos):
    res = []
    for a in arqs:
        if modo == "hoje":   ds = datetime.now().strftime("%Y%m%d")
        elif modo == "mod":  ds = datetime.fromtimestamp(os.path.getmtime(a["caminho"])).strftime("%Y%m%d")
        else:                ds = datetime.fromtimestamp(os.path.getmtime(a["caminho"])).strftime("%Y-%m")
        n, e = Path(a["nome"]).stem, Path(a["nome"]).suffix
        novo = f"{ds}_{n}{e}" if pos == "ini" else f"{n}_{ds}{e}"
        res.append((a["nome"], novo))
    return res

def g_remover(arqs, modo, val="", qtd=0):
    res = []
    for a in arqs:
        n, e = Path(a["nome"]).stem, Path(a["nome"]).suffix
        if modo == "chars":  n = "".join(c for c in n if c not in val)
        elif modo == "esp":  n = re.sub(r"[^a-zA-Z0-9_\-]","",n)
        elif modo == "nums": n = re.sub(r"[0-9]","",n)
        elif modo == "ini":  n = n[qtd:]
        elif modo == "fim":  n = n[:-qtd] if qtd > 0 else n
        if not n.strip(): n = "arquivo"
        if (n+e) != a["nome"]: res.append((a["nome"], n+e))
    return res

def g_inserir(arqs, txt, pos, n=0):
    res = []
    for a in arqs:
        stem, ext = Path(a["nome"]).stem, Path(a["nome"]).suffix
        if pos == "ini":   novo = txt + stem + ext
        elif pos == "fim": novo = stem + txt + ext
        else:              novo = stem[:n] + txt + stem[n:] + ext
        res.append((a["nome"], novo))
    return res

def g_regex(arqs, pad, sub):
    try: rx = re.compile(pad)
    except: return None
    return [(a["nome"], rx.sub(sub, a["nome"]))
            for a in arqs if rx.sub(sub, a["nome"]) != a["nome"] and rx.sub(sub, a["nome"])]


# ══════════════════════════════════════════════════════════════
#  WIDGETS REUTILIZÁVEIS
# ══════════════════════════════════════════════════════════════

class FlatEntry(tk.Entry):
    def __init__(self, master, **kw):
        kw.setdefault("bg", CARD); kw.setdefault("fg", TXT)
        kw.setdefault("insertbackground", ACCENT); kw.setdefault("relief", "flat")
        kw.setdefault("font", FN); kw.setdefault("bd", 0)
        super().__init__(master, **kw)

def flat_btn(parent, texto, comando, cor, font=None, w=None, pady=5, padx=10):
    kw = dict(text=texto, font=font or FNS, bg=cor, fg="#fff", relief="flat",
              cursor="hand2", padx=padx, pady=pady,
              activebackground=cor, activeforeground="#fff", command=comando)
    if w: kw["width"] = w
    return tk.Button(parent, **kw)

def lbl(master, txt, cor=TXT2, font=FNS, **kw):
    bg = kw.pop("bg", None)
    try: bg = bg or master.cget("bg")
    except: bg = bg or BG2
    return tk.Label(master, text=txt, fg=cor, bg=bg, font=font, **kw)

def sep(master):
    tk.Frame(master, bg=BORDER, height=1).pack(fill="x", pady=6, padx=4)

def secao_titulo(master, titulo, cor=ACCENT):
    f = tk.Frame(master, bg=master.cget("bg"))
    f.pack(fill="x", pady=(10,3), padx=4)
    tk.Frame(f, bg=cor, width=4).pack(side="left", fill="y", padx=(0,7))
    lbl(f, titulo, cor=cor, font=FNB, bg=master.cget("bg")).pack(side="left")

def dica(master, texto):
    lbl(master, f"  💡 {texto}", cor=TXT3, font=("Consolas",8), bg=master.cget("bg")).pack(anchor="w", padx=8, pady=1)

def radio(master, texto, var, val, cor=TXT2):
    tk.Radiobutton(master, text=texto, variable=var, value=val,
                   font=FNS, fg=cor, bg=master.cget("bg"),
                   selectcolor=CARD, activebackground=master.cget("bg"),
                   cursor="hand2").pack(anchor="w", padx=14, pady=1)


# ══════════════════════════════════════════════════════════════
#  APLICATIVO PRINCIPAL
# ══════════════════════════════════════════════════════════════

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Organizador de Mídia  —  André Luiz  Nº 10439")
        self.geometry("1280x800")
        self.minsize(1000, 640)
        self.configure(bg=BG)
        self._build()

    def _build(self):
        # ── Cabeçalho global ──────────────────────────────────
        hdr = tk.Frame(self, bg=BG2)
        hdr.pack(fill="x")
        tk.Frame(hdr, bg=ACCENT, height=3).pack(fill="x")
        inner = tk.Frame(hdr, bg=BG2, pady=10, padx=16)
        inner.pack(fill="x")
        lbl(inner, "🗂", cor=ACCENT, font=("Consolas",22), bg=BG2).pack(side="left", padx=(0,8))
        lbl(inner, "ORGANIZADOR DE MÍDIA", cor=TXT,  font=("Consolas",16,"bold"), bg=BG2).pack(side="left")
        lbl(inner, "  v1.0", cor=ACCENT, font=("Consolas",14), bg=BG2).pack(side="left")
        lbl(inner, "André Luiz  Nº 10439", cor=TXT3, font=("Consolas",8), bg=BG2).pack(side="right")

        # ── Notebook principal (abas) ─────────────────────────
        style = ttk.Style()
        style.theme_use("default")
        style.configure("Main.TNotebook",        background=BG,   borderwidth=0)
        style.configure("Main.TNotebook.Tab",    background=BG3,  foreground=TXT3,
                         font=("Consolas",10,"bold"), padding=[18,8], borderwidth=0)
        style.map("Main.TNotebook.Tab",
                  background=[("selected", BG2)],
                  foreground=[("selected", ACCENT)])

        nb = ttk.Notebook(self, style="Main.TNotebook")
        nb.pack(fill="both", expand=True, padx=0, pady=0)

        # ── Aba 1: Renomeador ─────────────────────────────────
        aba_renam = tk.Frame(nb, bg=BG)
        nb.add(aba_renam, text="  ✏️  Renomear Arquivos  ")
        RenomeadorTab(aba_renam)

        # ── Aba 2: Organizar por Data ─────────────────────────
        aba_data = tk.Frame(nb, bg=BG)
        nb.add(aba_data, text="  📅  Organizar por Data  ")
        OrganizarDataTab(aba_data)

        # ── Aba 3: Classificador IA ───────────────────────────
        aba_class = tk.Frame(nb, bg=BG)
        nb.add(aba_class, text="  🤖  Classificador com IA  ")
        ClassificadorTab(aba_class)

        # ── Rodapé global ─────────────────────────────────────
        rod = tk.Frame(self, bg=BG2, pady=4)
        rod.pack(fill="x")
        tk.Frame(rod, bg=BORDER, height=1).pack(fill="x")
        lbl(rod, "Criado e desenvolvido por André Luiz — Nº 10439",
            cor=TXT3, font=("Consolas",8), bg=BG2).pack(side="right", padx=14, pady=4)


# ══════════════════════════════════════════════════════════════
#  ABA 1 — RENOMEADOR
# ══════════════════════════════════════════════════════════════

class RenomeadorTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.pack(fill="both", expand=True)
        self._arqs  = []
        self._pares = []
        self._dir   = tk.StringVar()
        self._ext   = tk.StringVar()
        self._rec   = tk.BooleanVar(value=False)
        self._build()

    def _build(self):
        # Barra de pasta no topo
        barra = tk.Frame(self, bg=BG3, pady=8, padx=12)
        barra.pack(fill="x")

        lbl(barra, "📁 Pasta:", bg=BG3).pack(side="left")
        FlatEntry(barra, textvariable=self._dir, width=45, bg=CARD).pack(side="left", padx=6, ipady=4)
        flat_btn(barra, "Abrir pasta", self._abrir_dir, ACCENT, padx=10, pady=3).pack(side="left", padx=2)

        lbl(barra, "   Filtrar extensão:", bg=BG3).pack(side="left", padx=(14,2))
        FlatEntry(barra, textvariable=self._ext, width=8, bg=CARD).pack(side="left", ipady=4)
        lbl(barra, " ex: .jpg", cor=TXT3, font=("Consolas",8), bg=BG3).pack(side="left")

        tk.Checkbutton(barra, text=" Incluir subpastas", variable=self._rec,
                       font=FNS, fg=TXT2, bg=BG3, selectcolor=CARD,
                       activebackground=BG3).pack(side="left", padx=12)

        flat_btn(barra, "🔍  Carregar arquivos", self._carregar, GREEN,
                 font=FNB, padx=12, pady=3).pack(side="left", padx=4)

        # Layout: esquerda = operações | direita = listas
        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True, padx=6, pady=6)
        main.columnconfigure(0, weight=0, minsize=360)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        self._painel_ops(main)
        self._painel_listas(main)

    # ── Painel esquerdo: operações ────────────────────────────

    def _painel_ops(self, parent):
        outer = tk.Frame(parent, bg=BG2)
        outer.grid(row=0, column=0, sticky="nsew", padx=(0,6))

        canvas = tk.Canvas(outer, bg=BG2, bd=0, highlightthickness=0)
        sb = tk.Scrollbar(outer, orient="vertical", command=canvas.yview,
                          bg=BG2, troughcolor=BG3, width=6)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        f = tk.Frame(canvas, bg=BG2)
        canvas.create_window((0,0), window=f, anchor="nw")
        f.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-1*(e.delta//120), "units"))

        style = ttk.Style()
        style.configure("Op.TNotebook",     background=BG2, borderwidth=0)
        style.configure("Op.TNotebook.Tab", background=CARD, foreground=TXT3,
                         font=FNS, padding=[12,5], borderwidth=0)
        style.map("Op.TNotebook.Tab",
                  background=[("selected", ACCENT)],
                  foreground=[("selected", "#fff")])

        nb = ttk.Notebook(f, style="Op.TNotebook")
        nb.pack(fill="both", expand=True, padx=6, pady=4)

        self._aba_basico(nb)
        self._aba_texto(nb)
        self._aba_formato(nb)
        self._aba_avancado(nb)

    def _frame_aba(self, nb, titulo):
        f = tk.Frame(nb, bg=BG3, padx=10, pady=8)
        nb.add(f, text=f" {titulo} ")
        return f

    def _aba_basico(self, nb):
        f = self._frame_aba(nb, "Básico")

        # ─ Prefixo e Sufixo ─
        secao_titulo(f, "Prefixo / Sufixo", ACCENT)
        dica(f, "Adiciona texto antes e/ou depois do nome")
        for label, attr in [("Prefixo:", "_e_pre"), ("Sufixo:", "_e_suf")]:
            r = tk.Frame(f, bg=BG3); r.pack(fill="x", pady=2, padx=4)
            lbl(r, label, bg=BG3, width=9, anchor="w").pack(side="left")
            e = FlatEntry(r, bg=CARD)
            e.pack(side="left", fill="x", expand=True, ipady=3)
            setattr(self, attr, e)
        flat_btn(f, "▶  Adicionar Prefixo / Sufixo", self._op_pre, ACCENT).pack(fill="x", pady=6, padx=4)

        sep(f)

        # ─ Numeração Sequencial ─
        secao_titulo(f, "Numeração Sequencial", CYAN)
        dica(f, "Ex: foto_001.jpg, foto_002.jpg ...")
        r1 = tk.Frame(f, bg=BG3); r1.pack(fill="x", pady=2, padx=4)
        lbl(r1, "Nome base:", bg=BG3, width=11, anchor="w").pack(side="left")
        self._e_seq_base = FlatEntry(r1, bg=CARD)
        self._e_seq_base.insert(0, "foto")
        self._e_seq_base.pack(side="left", fill="x", expand=True, ipady=3)
        r2 = tk.Frame(f, bg=BG3); r2.pack(fill="x", pady=2, padx=4)
        lbl(r2, "Número inicial:", bg=BG3, width=15, anchor="w").pack(side="left")
        self._e_seq_ini = FlatEntry(r2, bg=CARD, width=6)
        self._e_seq_ini.insert(0, "1")
        self._e_seq_ini.pack(side="left", ipady=3, padx=(0,10))
        lbl(r2, "Zeros (0=sem):", bg=BG3, width=14, anchor="w").pack(side="left")
        self._e_seq_zer = FlatEntry(r2, bg=CARD, width=4)
        self._e_seq_zer.insert(0, "3")
        self._e_seq_zer.pack(side="left", ipady=3)
        flat_btn(f, "▶  Numerar arquivos", self._op_seq, CYAN).pack(fill="x", pady=6, padx=4)

        sep(f)

        # ─ Substituir texto ─
        secao_titulo(f, "Substituir Texto", GREEN)
        dica(f, "Troca um trecho do nome por outro")
        for label, attr in [("Buscar:", "_e_bus"), ("Trocar por:", "_e_tro")]:
            r = tk.Frame(f, bg=BG3); r.pack(fill="x", pady=2, padx=4)
            lbl(r, label, bg=BG3, width=11, anchor="w").pack(side="left")
            e = FlatEntry(r, bg=CARD)
            e.pack(side="left", fill="x", expand=True, ipady=3)
            setattr(self, attr, e)
        flat_btn(f, "▶  Substituir", self._op_sub, GREEN).pack(fill="x", pady=6, padx=4)

    def _aba_texto(self, nb):
        f = self._frame_aba(nb, "Texto")

        secao_titulo(f, "Alterar Maiúsculas / Minúsculas", YELLOW)
        self._v_caixa = tk.StringVar(value="lower")
        opcoes = [
            ("tudo minúsculo  →  foto_ferias.jpg", "lower"),
            ("TUDO MAIÚSCULO  →  FOTO_FERIAS.JPG", "upper"),
            ("Primeira Letra  →  Foto_Ferias.jpg", "title"),
            ("camelCase       →  fotoFerias.jpg",  "camel"),
        ]
        for txt, val in opcoes:
            tk.Radiobutton(f, text=txt, variable=self._v_caixa, value=val,
                           font=FNS, fg=TXT2, bg=BG3,
                           selectcolor=CARD, activebackground=BG3,
                           cursor="hand2").pack(anchor="w", padx=10, pady=1)
        flat_btn(f, "▶  Mudar Caixa", self._op_caixa, YELLOW).pack(fill="x", pady=6, padx=4)

        sep(f)

        secao_titulo(f, "Espaços no Nome", ORANGE)
        dica(f, "Substitui ou remove os espaços")
        self._v_esp = tk.StringVar(value="under")
        for txt, val in [("Espaço  →  underline  ( _ )", "under"),
                          ("Espaço  →  hífen       ( - )", "hifen"),
                          ("Remover todos os espaços",     "rem")]:
            tk.Radiobutton(f, text=txt, variable=self._v_esp, value=val,
                           font=FNS, fg=TXT2, bg=BG3,
                           selectcolor=CARD, activebackground=BG3,
                           cursor="hand2").pack(anchor="w", padx=10, pady=1)
        flat_btn(f, "▶  Tratar Espaços", self._op_esp, ORANGE).pack(fill="x", pady=6, padx=4)

        sep(f)

        secao_titulo(f, "Inserir Texto", PURPLE)
        r = tk.Frame(f, bg=BG3); r.pack(fill="x", pady=2, padx=4)
        lbl(r, "Texto:", bg=BG3, width=8, anchor="w").pack(side="left")
        self._e_ins = FlatEntry(r, bg=CARD)
        self._e_ins.pack(side="left", fill="x", expand=True, ipady=3)
        self._v_ins = tk.StringVar(value="ini")
        r2 = tk.Frame(f, bg=BG3); r2.pack(fill="x", pady=4, padx=4)
        for txt, val in [("No início", "ini"), ("No final", "fim"), ("Na posição N", "pos")]:
            tk.Radiobutton(r2, text=txt, variable=self._v_ins, value=val,
                           font=FNS, fg=TXT2, bg=BG3,
                           selectcolor=CARD, activebackground=BG3,
                           cursor="hand2").pack(side="left", padx=6)
        r3 = tk.Frame(f, bg=BG3); r3.pack(fill="x", pady=2, padx=4)
        lbl(r3, "Posição N:", bg=BG3, width=10, anchor="w").pack(side="left")
        self._e_ins_n = FlatEntry(r3, bg=CARD, width=6)
        self._e_ins_n.insert(0, "0")
        self._e_ins_n.pack(side="left", ipady=3)
        flat_btn(f, "▶  Inserir Texto", self._op_ins, PURPLE).pack(fill="x", pady=6, padx=4)

    def _aba_formato(self, nb):
        f = self._frame_aba(nb, "Formato")

        secao_titulo(f, "Alterar Extensão", CYAN)
        dica(f, "Ex: renomear .jpeg para .jpg")
        r = tk.Frame(f, bg=BG3); r.pack(fill="x", pady=4, padx=4)
        lbl(r, "De:", bg=BG3, width=5, anchor="w").pack(side="left")
        self._e_ext_de = FlatEntry(r, bg=CARD, width=10)
        self._e_ext_de.insert(0, ".jpeg")
        self._e_ext_de.pack(side="left", ipady=3, padx=(0,10))
        lbl(r, "Para:", bg=BG3, width=6, anchor="w").pack(side="left")
        self._e_ext_pa = FlatEntry(r, bg=CARD, width=10)
        self._e_ext_pa.insert(0, ".jpg")
        self._e_ext_pa.pack(side="left", ipady=3)
        flat_btn(f, "▶  Alterar Extensão", self._op_ext, CYAN).pack(fill="x", pady=6, padx=4)

        sep(f)

        secao_titulo(f, "Adicionar Data ao Nome", GREEN)
        self._v_data = tk.StringVar(value="hoje")
        for txt, val in [("Data de hoje       →  20250618_nome.jpg", "hoje"),
                          ("Data de modificação →  20240315_nome.jpg", "mod"),
                          ("Ano-Mês            →  2024-03_nome.jpg",   "anomes")]:
            tk.Radiobutton(f, text=txt, variable=self._v_data, value=val,
                           font=FNS, fg=TXT2, bg=BG3,
                           selectcolor=CARD, activebackground=BG3,
                           cursor="hand2").pack(anchor="w", padx=10, pady=1)
        self._v_dpos = tk.StringVar(value="ini")
        r2 = tk.Frame(f, bg=BG3); r2.pack(fill="x", pady=6, padx=4)
        lbl(r2, "Posição:", bg=BG3, width=9, anchor="w").pack(side="left")
        for txt, val in [("No início", "ini"), ("No final", "fim")]:
            tk.Radiobutton(r2, text=txt, variable=self._v_dpos, value=val,
                           font=FNS, fg=TXT2, bg=BG3,
                           selectcolor=CARD, activebackground=BG3,
                           cursor="hand2").pack(side="left", padx=8)
        flat_btn(f, "▶  Adicionar Data", self._op_data, GREEN).pack(fill="x", pady=6, padx=4)

        sep(f)

        secao_titulo(f, "Remover Caracteres", RED)
        self._v_rem = tk.StringVar(value="esp")
        for txt, val in [
            ("Caracteres especiais  (mantém letras, números, _ -)", "esp"),
            ("Todos os números",                                      "nums"),
            ("Caracteres específicos:",                               "chars"),
            ("N caracteres do início",                                "ini"),
            ("N caracteres do final",                                 "fim"),
        ]:
            tk.Radiobutton(f, text=txt, variable=self._v_rem, value=val,
                           font=FNS, fg=TXT2, bg=BG3,
                           selectcolor=CARD, activebackground=BG3,
                           cursor="hand2").pack(anchor="w", padx=10, pady=1)
        r3 = tk.Frame(f, bg=BG3); r3.pack(fill="x", pady=4, padx=4)
        lbl(r3, "Chars / N:", bg=BG3, width=10, anchor="w").pack(side="left")
        self._e_rem = FlatEntry(r3, bg=CARD, width=14)
        self._e_rem.pack(side="left", ipady=3)
        flat_btn(f, "▶  Remover", self._op_rem, RED).pack(fill="x", pady=6, padx=4)

    def _aba_avancado(self, nb):
        f = self._frame_aba(nb, "Avançado")

        secao_titulo(f, "Expressão Regular (Regex)", PURPLE)
        dica(f, "Padrão de busca avançado — para usuários experientes")
        lbl(f, "Padrão de busca:", bg=BG3).pack(anchor="w", pady=(4,0), padx=4)
        self._e_rx_p = FlatEntry(f, bg=CARD)
        self._e_rx_p.insert(0, r"(\d+)_foto")
        self._e_rx_p.pack(fill="x", ipady=4, pady=2, padx=4)
        lbl(f, "Substituir por  (\\1 = grupo capturado):", bg=BG3).pack(anchor="w", pady=(4,0), padx=4)
        self._e_rx_s = FlatEntry(f, bg=CARD)
        self._e_rx_s.insert(0, r"foto_\1")
        self._e_rx_s.pack(fill="x", ipady=4, pady=2, padx=4)
        flat_btn(f, "▶  Aplicar Regex", self._op_rx, PURPLE).pack(fill="x", pady=6, padx=4)

        sep(f)

        secao_titulo(f, "Renomear por Lista (.txt)", CYAN)
        dica(f, "Arquivo com 1 nome por linha, na mesma ordem da lista")
        r = tk.Frame(f, bg=BG3); r.pack(fill="x", pady=4, padx=4)
        self._e_txt = FlatEntry(r, bg=CARD)
        self._e_txt.pack(side="left", fill="x", expand=True, ipady=3)
        flat_btn(r, "…", self._pick_txt, ACCENT, padx=8, pady=3).pack(side="left", padx=2)
        flat_btn(f, "▶  Aplicar lista .txt", self._op_txt, CYAN).pack(fill="x", pady=6, padx=4)

        sep(f)

        secao_titulo(f, "Desfazer Última Renomeação", YELLOW)
        dica(f, "Reverte a última operação registrada no log")
        flat_btn(f, "↩  Desfazer", self._desfazer, YELLOW).pack(fill="x", pady=6, padx=4)

    # ── Painel direito: lista de arquivos + prévia ────────────

    def _painel_listas(self, parent):
        f = tk.Frame(parent, bg=BG2)
        f.grid(row=0, column=1, sticky="nsew")
        f.rowconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        f.columnconfigure(0, weight=1)

        style = ttk.Style()
        style.configure("Rv.Treeview", background=CARD, foreground=TXT,
                         fieldbackground=CARD, rowheight=22, font=FNS, borderwidth=0)
        style.configure("Rv.Treeview.Heading", background=BG3, foreground=TXT2, font=FNB)
        style.map("Rv.Treeview",
                  background=[("selected", BORDER)],
                  foreground=[("selected", TXT)])

        # ─ Lista de arquivos ─
        top = tk.Frame(f, bg=BG2)
        top.grid(row=0, column=0, sticky="nsew", pady=(0,4))
        top.rowconfigure(1, weight=1); top.columnconfigure(0, weight=1)

        hf = tk.Frame(top, bg=BG3, pady=6, padx=10)
        hf.grid(row=0, column=0, sticky="ew")
        tk.Frame(hf, bg=ACCENT, width=3).pack(side="left", fill="y", padx=(0,6))
        self._lbl_qtd = lbl(hf, "ARQUIVOS  ( 0 )", cor=TXT2, font=FNB, bg=BG3)
        self._lbl_qtd.pack(side="left")
        flat_btn(hf, "↺ Recarregar", self._carregar, CARD, padx=8, pady=2).pack(side="right")

        tf = tk.Frame(top, bg=BG2)
        tf.grid(row=1, column=0, sticky="nsew", padx=2)
        tf.rowconfigure(0, weight=1); tf.columnconfigure(0, weight=1)

        self._tree = ttk.Treeview(tf, style="Rv.Treeview",
                                   columns=("nome","ext","tam","pasta"),
                                   show="headings", selectmode="extended")
        for col, txt, w in [("nome","Nome",260),("ext","Extensão",70),
                              ("tam","Tamanho",85),("pasta","Subpasta",150)]:
            self._tree.heading(col, text=txt)
            self._tree.column(col, width=w)
        self._tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self._tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._tree.configure(yscrollcommand=sb.set)

        # ─ Prévia ─
        bot = tk.Frame(f, bg=BG2)
        bot.grid(row=1, column=0, sticky="nsew")
        bot.rowconfigure(1, weight=1); bot.columnconfigure(0, weight=1)

        hf2 = tk.Frame(bot, bg=BG3, pady=6, padx=10)
        hf2.grid(row=0, column=0, sticky="ew")
        tk.Frame(hf2, bg=GREEN, width=3).pack(side="left", fill="y", padx=(0,6))
        lbl(hf2, "PRÉVIA  —  como ficará após renomear", cor=TXT2, font=FNB, bg=BG3).pack(side="left")

        flat_btn(hf2, "✖ Limpar", self._limpar_prev, CARD, padx=8, pady=2).pack(side="right", padx=4)
        self._btn_conf = flat_btn(hf2, "✔  CONFIRMAR E RENOMEAR",
                                  self._confirmar, GREEN, font=FNB, padx=12, pady=4)
        self._btn_conf.pack(side="right", padx=4)

        pf = tk.Frame(bot, bg=BG2)
        pf.grid(row=1, column=0, sticky="nsew", padx=2, pady=2)
        pf.rowconfigure(0, weight=1); pf.columnconfigure(0, weight=1)

        self._prev = ttk.Treeview(pf, style="Rv.Treeview",
                                   columns=("antes","depois"), show="headings")
        self._prev.heading("antes",  text="ANTES  (nome atual)")
        self._prev.heading("depois", text="DEPOIS  (como ficará)")
        self._prev.column("antes",  width=310)
        self._prev.column("depois", width=310)
        self._prev.grid(row=0, column=0, sticky="nsew")
        sb2 = ttk.Scrollbar(pf, orient="vertical", command=self._prev.yview)
        sb2.grid(row=0, column=1, sticky="ns")
        self._prev.configure(yscrollcommand=sb2.set)
        self._prev.tag_configure("ok",  foreground=GREEN)
        self._prev.tag_configure("err", foreground=RED)

        # Status bar
        self._lbl_st = lbl(f, "Abra uma pasta e clique em 'Carregar arquivos'.",
                           cor=TXT2, font=FNS, bg=BG2)
        self._lbl_st.grid(row=2, column=0, sticky="w", padx=10, pady=4)

    # ── Operações ─────────────────────────────────────────────

    def _op_pre(self):
        self._preview(g_prefixo(self._arqs, self._e_pre.get(), self._e_suf.get()), "Prefixo/Sufixo")

    def _op_seq(self):
        try:
            ini = int(self._e_seq_ini.get()); zer = int(self._e_seq_zer.get())
        except ValueError:
            return self._err("'Número inicial' e 'Zeros' devem ser números.")
        self._preview(g_seq(self._arqs, self._e_seq_base.get(), ini, zer), "Numeração")

    def _op_sub(self):
        b = self._e_bus.get()
        if not b: return self._err("Preencha o campo 'Buscar'.")
        self._preview(g_subst(self._arqs, b, self._e_tro.get()), f"Substituir '{b}'")

    def _op_caixa(self):
        self._preview(g_caixa(self._arqs, self._v_caixa.get()), "Alterar caixa")

    def _op_esp(self):
        self._preview(g_espacos(self._arqs, self._v_esp.get()), "Tratar espaços")

    def _op_ins(self):
        txt = self._e_ins.get()
        if not txt: return self._err("Preencha o texto a inserir.")
        pos = self._v_ins.get(); n = 0
        if pos == "pos":
            try: n = int(self._e_ins_n.get())
            except: return self._err("Posição N deve ser um número.")
        self._preview(g_inserir(self._arqs, txt, pos, n), "Inserir texto")

    def _op_ext(self):
        de = self._e_ext_de.get().strip(); pa = self._e_ext_pa.get().strip()
        if not de or not pa: return self._err("Preencha os dois campos de extensão.")
        self._preview(g_ext(self._arqs, de, pa), f"Extensão {de}→{pa}")

    def _op_data(self):
        self._preview(g_data_nome(self._arqs, self._v_data.get(), self._v_dpos.get()), "Adicionar data")

    def _op_rem(self):
        modo = self._v_rem.get(); val = self._e_rem.get(); qtd = 0
        if modo in ("ini","fim"):
            try: qtd = int(val)
            except: return self._err("Digite um número em 'Chars / N'.")
        self._preview(g_remover(self._arqs, modo, val, qtd), "Remover chars")

    def _op_rx(self):
        pad = self._e_rx_p.get().strip()
        if not pad: return self._err("Preencha o padrão regex.")
        pares = g_regex(self._arqs, pad, self._e_rx_s.get())
        if pares is None: return self._err("Regex inválida! Verifique o padrão.")
        self._preview(pares, "Regex")

    def _op_txt(self):
        p = self._e_txt.get().strip()
        if not os.path.exists(p): return self._err("Arquivo .txt não encontrado.")
        with open(p,"r",encoding="utf-8") as f:
            novos = [l.strip() for l in f if l.strip()]
        if len(novos) != len(self._arqs):
            return self._err(f"Incompatível: {len(self._arqs)} arquivos, {len(novos)} nomes no .txt")
        pares = []
        for a, novo in zip(self._arqs, novos):
            ext = Path(a["nome"]).suffix
            if not Path(novo).suffix: novo += ext
            pares.append((a["nome"], novo))
        self._preview(pares, "Por .txt")

    def _confirmar(self):
        if not self._pares:
            return messagebox.showwarning("Atenção", "Nenhuma prévia. Escolha uma operação e clique em ▶.")
        n = len(self._pares)
        if not messagebox.askyesno("Confirmar", f"Renomear {n} arquivo(s)?\n\nVocê poderá desfazer depois."):
            return
        ok, err, log = executar_renomear(self._dir.get(), self._pares)
        salvar_log_renomear(self._pares, self._dir.get())
        for i in self._prev.get_children(): self._prev.delete(i)
        for st, a, d in log:
            icone = "✅" if st=="ok" else "❌"
            self._prev.insert("","end", values=(a, f"{icone} {d}"), tags=("ok" if st=="ok" else "err",))
        self._st(f"✅ Concluído!  {ok} renomeados  |  {err} erro(s).", GREEN)
        self._pares = []
        self._carregar()

    def _desfazer(self):
        if not os.path.exists(LOG_RENAM):
            return messagebox.showinfo("Desfazer", "Nenhum log encontrado.")
        try:
            with open(LOG_RENAM,"r",encoding="utf-8") as f: log = json.load(f)
        except:
            return messagebox.showerror("Erro","Log corrompido.")
        if not log: return messagebox.showinfo("Desfazer","Log vazio.")
        ultima = log[-1]
        if not messagebox.askyesno("Desfazer",
                f"Desfazer renomeação de {len(ultima['arqs'])} arquivo(s)?\n({ultima['data']})"): return
        d = ultima.get("dir",""); rev = 0
        for item in reversed(ultima["arqs"]):
            cb = os.path.join(d, item["d"]); ca = os.path.join(d, item["a"])
            try:
                if os.path.exists(cb) and not os.path.exists(ca):
                    os.rename(cb, ca); rev += 1
            except: pass
        log.pop()
        with open(LOG_RENAM,"w",encoding="utf-8") as f:
            json.dump(log, f, indent=2, ensure_ascii=False)
        self._st(f"↩  {rev} arquivo(s) revertido(s).", YELLOW)
        self._carregar()

    # ── Helpers ───────────────────────────────────────────────

    def _abrir_dir(self):
        d = filedialog.askdirectory()
        if d: self._dir.set(d); self._carregar()

    def _pick_txt(self):
        p = filedialog.askopenfilename(filetypes=[("Text","*.txt")])
        if p: self._e_txt.delete(0,"end"); self._e_txt.insert(0,p)

    def _carregar(self):
        d = self._dir.get().strip()
        if not d or not os.path.isdir(d): return self._err("Pasta inválida.")
        ext = self._ext.get().strip() or None
        self._arqs = listar_arquivos_renomear(d, ext, self._rec.get())
        for i in self._tree.get_children(): self._tree.delete(i)
        for a in self._arqs:
            self._tree.insert("","end", values=(a["nome"], Path(a["nome"]).suffix,
                                                fmt_tam(a["tamanho"]), a["pasta"]))
        self._lbl_qtd.config(text=f"ARQUIVOS  ( {len(self._arqs)} )")
        self._limpar_prev()
        self._st(f"✅  {len(self._arqs)} arquivo(s) carregado(s)  —  {d}", GREEN)

    def _preview(self, pares, op):
        if not self._arqs: return self._err("Carregue os arquivos primeiro.")
        if not pares: return self._err(f"Operação '{op}': nenhum arquivo será afetado com esses parâmetros.")
        self._pares = pares
        for i in self._prev.get_children(): self._prev.delete(i)
        for a, d in pares:
            self._prev.insert("","end", values=(a, d), tags=("ok",))
        self._st(f"Prévia: '{op}'  —  {len(pares)} arquivo(s) serão renomeados. Clique em CONFIRMAR.", YELLOW)

    def _limpar_prev(self):
        for i in self._prev.get_children(): self._prev.delete(i)
        self._pares = []

    def _st(self, msg, cor=TXT2):
        self._lbl_st.config(text=msg, fg=cor)

    def _err(self, msg):
        self._st(f"⚠  {msg}", RED)
        messagebox.showwarning("Atenção", msg)


# ══════════════════════════════════════════════════════════════
#  ABA 2 — ORGANIZAR POR DATA  (sem IA)
# ══════════════════════════════════════════════════════════════

class OrganizarDataTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.pack(fill="both", expand=True)
        self._origem  = tk.StringVar()
        self._destino = tk.StringVar()
        self._recurs  = tk.BooleanVar(value=False)
        self._modo    = tk.StringVar(value="copiar")
        self._parar   = False
        self._result  = []
        self._total   = tk.IntVar(value=0)
        self._feitos  = tk.IntVar(value=0)
        self._build()

    def _build(self):
        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True, padx=10, pady=8)
        main.columnconfigure(0, weight=0, minsize=380)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        # ─ Painel esquerdo ─
        esq = tk.Frame(main, bg=BG2)
        esq.grid(row=0, column=0, sticky="nsew", padx=(0,8))

        lbl(esq, "📅  ORGANIZAR POR DATA", cor=ACCENT, font=FNBIG, bg=BG2).pack(anchor="w", padx=12, pady=(12,4))
        lbl(esq, "  Organiza fotos e vídeos em pastas por Ano e Mês\n"
                  "  usando a data EXIF da foto ou data do arquivo.\n"
                  "  Não precisa de IA — funciona offline!",
            cor=TXT2, font=FNS, bg=BG2, justify="left").pack(anchor="w", padx=12, pady=(0,8))

        tk.Frame(esq, bg=BORDER, height=1).pack(fill="x", padx=8, pady=4)

        # Pastas
        secao_titulo(esq, "📁 Pastas", ACCENT)
        for label, var in [("Origem:", self._origem), ("Destino:", self._destino)]:
            r = tk.Frame(esq, bg=BG2); r.pack(fill="x", pady=3, padx=10)
            lbl(r, label, bg=BG2, width=9, anchor="w").pack(side="left")
            FlatEntry(r, textvariable=var).pack(side="left", fill="x", expand=True, ipady=4)
            v = var
            flat_btn(r, "…", lambda vv=v: self._pick(vv), ACCENT, padx=6, pady=3).pack(side="left", padx=2)

        tk.Checkbutton(esq, text=" Incluir subpastas", variable=self._recurs,
                       font=FNS, fg=TXT2, bg=BG2, selectcolor=CARD,
                       activebackground=BG2).pack(anchor="w", padx=14, pady=4)

        tk.Frame(esq, bg=BORDER, height=1).pack(fill="x", padx=8, pady=4)

        # Estrutura de pasta gerada
        secao_titulo(esq, "🗂 Estrutura criada", CYAN)
        lbl(esq, "  Destino/\n"
                  "    Fotos/\n"
                  "      2024/\n"
                  "        2024-03/   ← Ano-Mês\n"
                  "          foto.jpg\n"
                  "    Videos/\n"
                  "      2024/\n"
                  "        2024-03/\n"
                  "          video.mp4\n"
                  "    Documentos/\n"
                  "      2024/2024-03/doc.pdf",
            cor=TXT3, font=("Consolas",8), bg=BG2, justify="left").pack(anchor="w", padx=14, pady=4)

        tk.Frame(esq, bg=BORDER, height=1).pack(fill="x", padx=8, pady=4)

        # Modo
        secao_titulo(esq, "⚙ Modo", GREEN)
        for txt, val, cor in [
            ("📋  Preview — só visualiza, não move nada", "preview", TXT2),
            ("📄  Copiar — original intacto  ← RECOMENDADO", "copiar",  GREEN),
            ("✂️   Mover  — move os arquivos",              "mover",   YELLOW),
        ]:
            tk.Radiobutton(esq, text=txt, variable=self._modo, value=val,
                           font=FNS, fg=cor, bg=BG2, selectcolor=CARD,
                           activebackground=BG2, cursor="hand2").pack(anchor="w", padx=14, pady=1)

        tk.Frame(esq, bg=BORDER, height=1).pack(fill="x", padx=8, pady=8)

        self._btn_ini = flat_btn(esq, "▶  ORGANIZAR POR DATA", self._iniciar,
                                  GREEN, font=FNB, padx=12, pady=8)
        self._btn_ini.pack(fill="x", padx=10, pady=4)
        self._btn_par = flat_btn(esq, "⏹  PARAR", self._parar_proc, RED)
        self._btn_par.pack(fill="x", padx=10, pady=2)
        self._btn_par.config(state="disabled")

        # Contadores
        tk.Frame(esq, bg=BORDER, height=1).pack(fill="x", padx=8, pady=6)
        secao_titulo(esq, "📊 Progresso", ACCENT)
        r = tk.Frame(esq, bg=BG2); r.pack(fill="x", padx=12)
        lbl(r, "Processados:", bg=BG2, width=13, anchor="w").pack(side="left")
        lbl(r, "", bg=BG2, font=FNB).pack(side="left")
        tk.Label(r, textvariable=self._feitos, font=FNB, fg=ACCENT, bg=BG2).pack(side="left")
        tk.Label(r, text=" / ", font=FNS, fg=TXT3, bg=BG2).pack(side="left")
        tk.Label(r, textvariable=self._total,  font=FNS, fg=TXT3,  bg=BG2).pack(side="left")

        # ─ Painel direito ─
        dir_f = tk.Frame(main, bg=BG2)
        dir_f.grid(row=0, column=1, sticky="nsew")
        dir_f.rowconfigure(1, weight=1)
        dir_f.rowconfigure(3, weight=0)
        dir_f.columnconfigure(0, weight=1)

        # Progresso
        hdr = tk.Frame(dir_f, bg=BG3, pady=6)
        hdr.grid(row=0, column=0, sticky="ew")
        lbl(hdr, "RESULTADO", cor=TXT2, font=FNB, bg=BG3).pack(side="left", padx=8)
        self._lbl_pct = lbl(hdr, "0%", cor=GREEN, font=FNB, bg=BG3)
        self._lbl_pct.pack(side="right", padx=12)
        self._lbl_atual = lbl(hdr, "", cor=TXT3, font=FNS, bg=BG3)
        self._lbl_atual.pack(side="left", padx=6)

        style = ttk.Style()
        style.configure("Dt.Horizontal.TProgressbar",
                         background=GREEN, troughcolor=CARD, borderwidth=0, thickness=10)
        self._prog = ttk.Progressbar(dir_f, style="Dt.Horizontal.TProgressbar",
                                     orient="horizontal", mode="determinate")
        self._prog.grid(row=0, column=0, sticky="sew", padx=8, pady=(0,2))

        # Treeview resultado
        style.configure("Dt.Treeview", background=CARD, foreground=TXT,
                         fieldbackground=CARD, rowheight=22, font=FNS, borderwidth=0)
        style.configure("Dt.Treeview.Heading", background=BG3, foreground=TXT2, font=FNB)
        style.map("Dt.Treeview", background=[("selected",BORDER)], foreground=[("selected",TXT)])

        tf = tk.Frame(dir_f, bg=BG2)
        tf.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        tf.rowconfigure(0, weight=1); tf.columnconfigure(0, weight=1)

        self._tree = ttk.Treeview(tf, style="Dt.Treeview",
                                   columns=("arquivo","tipo","data","destino"),
                                   show="headings", selectmode="browse")
        for col, txt, w in [("arquivo","Arquivo",200),("tipo","Tipo",60),
                              ("data","Data",90),("destino","Destino",400)]:
            self._tree.heading(col, text=txt)
            self._tree.column(col, width=w)
        self._tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self._tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.tag_configure("ok",  foreground=GREEN)
        self._tree.tag_configure("err", foreground=RED)

        # Log
        lf = tk.Frame(dir_f, bg=BG3, pady=4)
        lf.grid(row=2, column=0, sticky="ew")
        lbl(lf, "LOG", cor=TXT2, font=FNB, bg=BG3).pack(side="left", padx=8)

        ltf = tk.Frame(dir_f, bg=BG2)
        ltf.grid(row=3, column=0, sticky="ew", padx=4, pady=(0,4))
        ltf.columnconfigure(0, weight=1)
        self._log = tk.Text(ltf, height=6, font=FNS, bg=CARD, fg=TXT2,
                            insertbackground=TXT, relief="flat", state="disabled", wrap="word")
        self._log.pack(side="left", fill="x", expand=True)
        sbl = ttk.Scrollbar(ltf, orient="vertical", command=self._log.yview)
        sbl.pack(side="right", fill="y")
        self._log.configure(yscrollcommand=sbl.set)

    def _iniciar(self):
        origem  = self._origem.get().strip()
        destino = self._destino.get().strip()
        if not origem or not os.path.isdir(origem):
            return messagebox.showwarning("Atenção","Selecione uma pasta de ORIGEM válida.")
        if not destino:
            return messagebox.showwarning("Atenção","Selecione uma pasta de DESTINO.")
        arquivos = listar_arquivos_todos(origem, self._recurs.get())
        if not arquivos:
            return messagebox.showinfo("Info","Nenhum arquivo de mídia encontrado.")
        modo = self._modo.get()
        aviso = "\n⚠ Os arquivos serão MOVIDOS!" if modo == "mover" else ""
        if not messagebox.askyesno("Confirmar",
                f"{len(arquivos)} arquivo(s) encontrado(s).\nModo: {modo.upper()}{aviso}\n\nIniciar?"):
            return
        for i in self._tree.get_children(): self._tree.delete(i)
        self._feitos.set(0); self._total.set(len(arquivos))
        self._result = []; self._parar = False
        self._prog["maximum"] = len(arquivos); self._prog["value"] = 0
        self._btn_ini.config(state="disabled"); self._btn_par.config(state="normal")
        threading.Thread(target=self._processar, args=(arquivos, origem, destino), daemon=True).start()

    def _processar(self, arquivos, origem, destino):
        modo = self._modo.get(); total = len(arquivos)
        for i, cp in enumerate(arquivos):
            if self._parar: self._log_add("⏹ Parado pelo usuário."); break
            nome = os.path.basename(cp)
            self.after(0, lambda n=nome: self._lbl_atual.config(text=n[:55]))
            tipo = detectar_tipo(cp)
            data = obter_data(cp)
            dest = montar_destino_data(destino, tipo, data, nome)
            status = "ok"
            if modo != "preview":
                try:
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    if modo == "copiar": shutil.copy2(cp, dest)
                    else: shutil.move(cp, dest)
                except Exception as e:
                    status = f"erro: {e}"; self._log_add(f"  ❌ {e}")
            else:
                self._log_add(f"  Preview: {nome}  →  {dest}")

            res = {"arquivo": nome, "tipo": tipo, "data": data.strftime("%Y-%m-%d"), "destino": dest}
            self._result.append(res)

            def atualizar(r=res, idx=i, st=status):
                icone = {"foto":"📷","video":"🎬","doc":"📄"}.get(r["tipo"],"📁")
                tag = "ok" if st == "ok" else "err"
                self._tree.insert("","end",
                    values=(r["arquivo"], icone+" "+r["tipo"].upper(), r["data"], r["destino"]),
                    tags=(tag,))
                self._tree.yview_moveto(1.0)
                self._feitos.set(idx+1); self._prog["value"] = idx+1
                pct = int((idx+1)/self._total.get()*100)
                self._lbl_pct.config(text=f"{pct}%")
            self.after(0, atualizar)

        def finalizar():
            self._btn_ini.config(state="normal"); self._btn_par.config(state="disabled")
            n = self._feitos.get()
            self._log_add(f"✅ Finalizado! {n} arquivo(s) processado(s).")
            self._lbl_atual.config(text="")
        self.after(0, finalizar)

    def _parar_proc(self):
        self._parar = True; self._log_add("⏹ Interrompendo...")

    def _pick(self, var):
        d = filedialog.askdirectory()
        if d: var.set(d)

    def _log_add(self, msg):
        def _do():
            self._log.config(state="normal")
            self._log.insert("end", msg+"\n")
            self._log.see("end")
            self._log.config(state="disabled")
        self.after(0, _do)


# ══════════════════════════════════════════════════════════════
#  ABA 3 — CLASSIFICADOR COM IA
# ══════════════════════════════════════════════════════════════

class ClassificadorTab(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.pack(fill="both", expand=True)
        self._origem  = tk.StringVar()
        self._destino = tk.StringVar()
        self._url     = tk.StringVar(value="http://127.0.0.1:1234")
        self._modelo  = tk.StringVar(value="google/gemma-4-e4b")
        self._modo    = tk.StringVar(value="copiar")
        self._recurs  = tk.BooleanVar(value=False)
        self._parar   = False
        self._result  = []
        self._cnt     = {c: tk.IntVar(value=0) for c in CATEGORIAS}
        self._cnt_foto  = tk.IntVar(value=0)
        self._cnt_video = tk.IntVar(value=0)
        self._cnt_doc   = tk.IntVar(value=0)
        self._total     = tk.IntVar(value=0)
        self._feitos    = tk.IntVar(value=0)
        self._timeouts  = tk.IntVar(value=0)
        self._build()

    def _build(self):
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=8, pady=6)
        body.columnconfigure(0, weight=0, minsize=300)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        self._painel_esq(body)
        self._painel_dir(body)

    def _painel_esq(self, parent):
        f = tk.Frame(parent, bg=BG2)
        f.grid(row=0, column=0, sticky="nsew", padx=(0,6))

        lbl(f, "🤖  CLASSIFICADOR COM IA", cor=ACCENT, font=FNBIG, bg=BG2).pack(anchor="w", padx=12, pady=(12,2))
        lbl(f, "  Usa LM Studio (local) para classificar\n"
                "  cada foto/vídeo em categorias.", cor=TXT2, font=FNS, bg=BG2).pack(anchor="w", padx=12, pady=(0,8))

        tk.Frame(f, bg=BORDER, height=1).pack(fill="x", padx=8, pady=4)

        # Pastas
        secao_titulo(f, "📁 Pastas", ACCENT)
        for label, var in [("Origem:", self._origem), ("Destino:", self._destino)]:
            r = tk.Frame(f, bg=BG2); r.pack(fill="x", pady=3, padx=10)
            lbl(r, label, bg=BG2, width=9, anchor="w").pack(side="left")
            FlatEntry(r, textvariable=var).pack(side="left", fill="x", expand=True, ipady=4)
            v = var
            flat_btn(r, "…", lambda vv=v: self._pick(vv), ACCENT, padx=6, pady=3).pack(side="left", padx=2)
        tk.Checkbutton(f, text=" Incluir subpastas", variable=self._recurs,
                       font=FNS, fg=TXT2, bg=BG2, selectcolor=CARD,
                       activebackground=BG2).pack(anchor="w", padx=14, pady=4)

        tk.Frame(f, bg=BORDER, height=1).pack(fill="x", padx=8, pady=4)

        # LM Studio
        secao_titulo(f, "🤖 LM Studio", PURPLE)
        for label, var in [("URL:", self._url), ("Modelo:", self._modelo)]:
            r = tk.Frame(f, bg=BG2); r.pack(fill="x", pady=2, padx=10)
            lbl(r, label, bg=BG2, width=8, anchor="w").pack(side="left")
            FlatEntry(r, textvariable=var).pack(side="left", fill="x", expand=True, ipady=4)
        lbl(f, "  💡 Certifique que o servidor está RUNNING\n"
                "     e um modelo visual está carregado.",
            cor=TXT3, font=("Consolas",8), bg=BG2, justify="left").pack(anchor="w", padx=12, pady=2)
        r_test = tk.Frame(f, bg=BG2); r_test.pack(fill="x", padx=10, pady=4)
        flat_btn(r_test, "🔌 Testar Conexão", self._testar, ACCENT, padx=8, pady=3).pack(side="left")
        flat_btn(r_test, "🔬 Testar 5 fotos",  self._testar_amostra, PURPLE, padx=8, pady=3).pack(side="left", padx=6)

        tk.Frame(f, bg=BORDER, height=1).pack(fill="x", padx=8, pady=4)

        # Modo
        secao_titulo(f, "⚙ Modo", GREEN)
        for txt, val, cor in [
            ("📋  Preview — só visualiza", "preview", TXT2),
            ("📄  Copiar — original intacto ← RECOMENDADO", "copiar",  GREEN),
            ("✂️   Mover — move os arquivos",                "mover",   YELLOW),
        ]:
            tk.Radiobutton(f, text=txt, variable=self._modo, value=val,
                           font=FNS, fg=cor, bg=BG2, selectcolor=CARD,
                           activebackground=BG2, cursor="hand2").pack(anchor="w", padx=14, pady=1)

        tk.Frame(f, bg=BORDER, height=1).pack(fill="x", padx=8, pady=6)

        self._btn_ini = flat_btn(f, "▶  INICIAR CLASSIFICAÇÃO", self._iniciar, GREEN, font=FNB, padx=10, pady=8)
        self._btn_ini.pack(fill="x", padx=10, pady=4)
        self._btn_par = flat_btn(f, "⏹  PARAR", self._parar_proc, RED)
        self._btn_par.pack(fill="x", padx=10, pady=2)
        self._btn_par.config(state="disabled")

        # Estatísticas
        tk.Frame(f, bg=BORDER, height=1).pack(fill="x", padx=8, pady=6)
        secao_titulo(f, "📊 Estatísticas", ACCENT)
        for label, var, cor in [("📷 Fotos:", self._cnt_foto, ACCENT),
                                  ("🎬 Vídeos:", self._cnt_video, ORANGE),
                                  ("📄 Docs:", self._cnt_doc, PURPLE)]:
            r = tk.Frame(f, bg=BG2); r.pack(fill="x", padx=12, pady=1)
            lbl(r, label, bg=BG2, width=12, anchor="w").pack(side="left")
            tk.Label(r, textvariable=var, font=FNB, fg=cor, bg=BG2).pack(side="left")
        tk.Frame(f, bg=BORDER, height=1).pack(fill="x", padx=12, pady=3)
        for cat in CATEGORIAS:
            r = tk.Frame(f, bg=BG2); r.pack(fill="x", padx=12, pady=1)
            cor = COR_CAT[cat]
            lbl(r, f"● {cat}", bg=BG2, cor=cor, width=12, anchor="w").pack(side="left")
            tk.Label(r, textvariable=self._cnt[cat], font=FNB, fg=cor, bg=BG2).pack(side="left")
        tk.Frame(f, bg=BORDER, height=1).pack(fill="x", padx=12, pady=3)
        r_tot = tk.Frame(f, bg=BG2); r_tot.pack(fill="x", padx=12)
        lbl(r_tot, "Processados:", bg=BG2, width=13, anchor="w").pack(side="left")
        tk.Label(r_tot, textvariable=self._feitos, font=FNB, fg=ACCENT, bg=BG2).pack(side="left")
        tk.Label(r_tot, text=" / ", font=FNS, fg=TXT3, bg=BG2).pack(side="left")
        tk.Label(r_tot, textvariable=self._total,  font=FNS, fg=TXT3,  bg=BG2).pack(side="left")
        r_to = tk.Frame(f, bg=BG2); r_to.pack(fill="x", padx=12, pady=2)
        lbl(r_to, "Timeouts:", bg=BG2, width=13, anchor="w").pack(side="left")
        tk.Label(r_to, textvariable=self._timeouts, font=FNB, fg=RED, bg=BG2).pack(side="left")

    def _painel_dir(self, parent):
        f = tk.Frame(parent, bg=BG2)
        f.grid(row=0, column=1, sticky="nsew")
        f.rowconfigure(1, weight=1)
        f.rowconfigure(3, weight=0)
        f.columnconfigure(0, weight=1)

        hdr = tk.Frame(f, bg=BG3, pady=6)
        hdr.grid(row=0, column=0, sticky="ew")
        lbl(hdr, "PROGRESSO", cor=TXT2, font=FNB, bg=BG3).pack(side="left", padx=8)
        self._lbl_atual = lbl(hdr, "", cor=TXT3, font=FNS, bg=BG3)
        self._lbl_atual.pack(side="left", padx=6)
        self._lbl_pct = lbl(hdr, "0%", cor=GREEN, font=FNB, bg=BG3)
        self._lbl_pct.pack(side="right", padx=12)

        style = ttk.Style()
        style.configure("Cl.Horizontal.TProgressbar",
                         background=GREEN, troughcolor=CARD, borderwidth=0, thickness=10)
        self._prog = ttk.Progressbar(f, style="Cl.Horizontal.TProgressbar",
                                     orient="horizontal", mode="determinate")
        self._prog.grid(row=0, column=0, sticky="sew", padx=8, pady=(0,2))

        style.configure("Cl.Treeview", background=CARD, foreground=TXT,
                         fieldbackground=CARD, rowheight=22, font=FNS, borderwidth=0)
        style.configure("Cl.Treeview.Heading", background=BG3, foreground=TXT2, font=FNB)
        style.map("Cl.Treeview", background=[("selected",BORDER)], foreground=[("selected",TXT)])

        tf = tk.Frame(f, bg=BG2)
        tf.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        tf.rowconfigure(0, weight=1); tf.columnconfigure(0, weight=1)

        cols = ("arquivo","tipo","categoria","data","destino")
        self._tree = ttk.Treeview(tf, style="Cl.Treeview", columns=cols,
                                   show="headings", selectmode="browse")
        for col, txt, w in [("arquivo","Arquivo",180),("tipo","Tipo",55),
                              ("categoria","Categoria",100),("data","Data",88),("destino","Destino",350)]:
            self._tree.heading(col, text=txt)
            self._tree.column(col, width=w)
        self._tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self._tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self._tree.configure(yscrollcommand=sb.set)
        for cat, cor in COR_CAT.items():
            self._tree.tag_configure(cat, foreground=cor)
        self._tree.tag_configure("video",   foreground=ORANGE)
        self._tree.tag_configure("erro",    foreground=RED)
        self._tree.tag_configure("timeout", foreground=RED)

        lf = tk.Frame(f, bg=BG3, pady=4)
        lf.grid(row=2, column=0, sticky="ew")
        lbl(lf, "LOG", cor=TXT2, font=FNB, bg=BG3).pack(side="left", padx=8)
        flat_btn(lf, "💾 Exportar JSON", self._exportar, ACCENT, padx=8, pady=2).pack(side="right", padx=8)
        flat_btn(lf, "🗑 Limpar",         self._limpar_log, CARD,  padx=8, pady=2).pack(side="right", padx=4)

        ltf = tk.Frame(f, bg=BG2)
        ltf.grid(row=3, column=0, sticky="ew", padx=4, pady=(0,4))
        ltf.columnconfigure(0, weight=1)
        self._log = tk.Text(ltf, height=6, font=FNS, bg=CARD, fg=TXT2,
                            insertbackground=TXT, relief="flat", state="disabled", wrap="word")
        self._log.pack(side="left", fill="x", expand=True)
        sbl = ttk.Scrollbar(ltf, orient="vertical", command=self._log.yview)
        sbl.pack(side="right", fill="y")
        self._log.configure(yscrollcommand=sbl.set)

    def _testar(self):
        url = self._url.get().rstrip("/")
        try:
            r = requests.get(f"{url}/v1/models", timeout=5)
            modelos = [m["id"] for m in r.json().get("data", [])]
            self._log_add(f"✅ Conectado! Modelos disponíveis: {', '.join(modelos) or 'nenhum'}")
            if modelos and not self._modelo.get(): self._modelo.set(modelos[0])
        except Exception as e:
            self._log_add(f"❌ Erro de conexão: {e}")

    def _testar_amostra(self):
        origem = self._origem.get().strip()
        if not origem or not os.path.isdir(origem):
            return messagebox.showwarning("Atenção","Selecione a pasta de origem primeiro.")
        arquivos = listar_arquivos_todos(origem, self._recurs.get())[:5]
        if not arquivos: return messagebox.showinfo("Info","Nenhum arquivo encontrado.")
        self._log_add(f"🔬 Testando {len(arquivos)} arquivo(s)...")
        def _run():
            for cp in arquivos:
                cat, tipo = classificar_arquivo(cp, self._url.get(), self._modelo.get())
                self._log_add(f"  {os.path.basename(cp)}  →  [{tipo.upper()}] {cat}")
            self._log_add("✅ Teste concluído!")
        threading.Thread(target=_run, daemon=True).start()

    def _iniciar(self):
        origem  = self._origem.get().strip()
        destino = self._destino.get().strip()
        if not origem or not os.path.isdir(origem):
            return messagebox.showwarning("Atenção","Selecione uma pasta de ORIGEM válida.")
        if not destino:
            return messagebox.showwarning("Atenção","Selecione uma pasta de DESTINO.")
        arquivos = listar_arquivos_todos(origem, self._recurs.get())
        if not arquivos: return messagebox.showinfo("Info","Nenhum arquivo encontrado.")
        modo = self._modo.get()
        aviso = "\n⚠ Os arquivos serão MOVIDOS!" if modo == "mover" else ""
        if not messagebox.askyesno("Confirmar",
                f"{len(arquivos)} arquivo(s) encontrado(s).\nModo: {modo.upper()}{aviso}\n\nIniciar?"):
            return
        for i in self._tree.get_children(): self._tree.delete(i)
        for c in CATEGORIAS: self._cnt[c].set(0)
        self._cnt_foto.set(0); self._cnt_video.set(0); self._cnt_doc.set(0)
        self._feitos.set(0); self._total.set(len(arquivos)); self._timeouts.set(0)
        self._result = []; self._parar = False
        self._prog["maximum"] = len(arquivos); self._prog["value"] = 0
        self._btn_ini.config(state="disabled"); self._btn_par.config(state="normal")
        threading.Thread(target=self._processar,
                         args=(arquivos, origem, destino), daemon=True).start()

    def _processar(self, arquivos, origem, destino):
        modo = self._modo.get(); url = self._url.get(); mdl = self._modelo.get()
        total = len(arquivos)
        for i, cp in enumerate(arquivos):
            if self._parar: self._log_add("⏹ Parado pelo usuário."); break
            nome = os.path.basename(cp)
            self.after(0, lambda n=nome: self._lbl_atual.config(text=n[:55]))
            self._log_add(f"[{i+1}/{total}] {nome}")
            cat, tipo = classificar_arquivo(cp, url, mdl)
            timeout = cat == "TIMEOUT"
            if timeout:
                cat = "Outros"; self._log_add("  ⏱ Timeout — marcado como Outros")
                self.after(0, lambda: self._timeouts.set(self._timeouts.get()+1))
            else:
                self._log_add(f"  → {tipo.upper()} | {cat}")
            data = obter_data(cp)
            dest = montar_destino_categoria(destino, tipo, cat, data, nome)
            status = "ok"
            if modo != "preview":
                try:
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    if modo == "copiar": shutil.copy2(cp, dest)
                    else: shutil.move(cp, dest)
                except Exception as e:
                    status = f"erro: {e}"; self._log_add(f"  ❌ {e}")
            res = {"arquivo": nome, "tipo": tipo, "categoria": cat,
                   "data": data.strftime("%Y-%m-%d"), "destino": dest, "status": status}
            self._result.append(res)

            def atualizar(r=res, idx=i, tp=tipo, tmo=timeout):
                icone = "✅" if r["status"] == "ok" else "❌"
                icone_t = {"video":"🎬","doc":"📄"}.get(tp,"📷")
                tag = "timeout" if tmo else (r["categoria"] if r["status"]=="ok" else "erro")
                self._tree.insert("","end", values=(
                    r["arquivo"], icone_t+" "+r["tipo"].upper(),
                    f"{icone} {r['categoria']}", r["data"], r["destino"]
                ), tags=(tag,))
                self._tree.yview_moveto(1.0)
                self._cnt[r["categoria"]].set(self._cnt[r["categoria"]].get()+1)
                if tp=="foto":  self._cnt_foto.set(self._cnt_foto.get()+1)
                elif tp=="video": self._cnt_video.set(self._cnt_video.get()+1)
                elif tp=="doc":   self._cnt_doc.set(self._cnt_doc.get()+1)
                self._feitos.set(idx+1); self._prog["value"] = idx+1
                pct = int((idx+1)/self._total.get()*100)
                self._lbl_pct.config(text=f"{pct}%")
            self.after(0, atualizar)

        def finalizar():
            self._btn_ini.config(state="normal"); self._btn_par.config(state="disabled")
            n = self._feitos.get()
            self._log_add(f"\n✅ Finalizado! {n} arquivo(s) processado(s).")
            self._lbl_atual.config(text="")
            if self._result:
                log = []
                if os.path.exists(LOG_CLASS):
                    try:
                        with open(LOG_CLASS,"r",encoding="utf-8") as f: log = json.load(f)
                    except: log = []
                log.append({"data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                             "origem": origem, "destino": destino, "modo": self._modo.get(),
                             "total": len(self._result), "arquivos": self._result})
                with open(LOG_CLASS,"w",encoding="utf-8") as f:
                    json.dump(log, f, indent=2, ensure_ascii=False)
        self.after(0, finalizar)

    def _parar_proc(self):
        self._parar = True; self._log_add("⏹ Interrompendo...")

    def _exportar(self):
        if not self._result: return messagebox.showinfo("Info","Nada para exportar.")
        p = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON","*.json")],
            initialfile=f"classificacao_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        if p:
            with open(p,"w",encoding="utf-8") as f:
                json.dump(self._result, f, indent=2, ensure_ascii=False)
            self._log_add(f"✅ Exportado: {p}")

    def _limpar_log(self):
        self._log.config(state="normal"); self._log.delete("1.0","end")
        self._log.config(state="disabled")

    def _pick(self, var):
        d = filedialog.askdirectory()
        if d: var.set(d)

    def _log_add(self, msg):
        def _do():
            self._log.config(state="normal")
            self._log.insert("end", msg+"\n")
            self._log.see("end")
            self._log.config(state="disabled")
        self.after(0, _do)


# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    try:
        App().mainloop()
    except KeyboardInterrupt:
        pass
