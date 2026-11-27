"""
Vendora AI - in-browser CV preview (Python standard library only).

docx_to_html(data) renders a Word document as self-contained HTML that keeps the look of the original:
fonts, sizes, colours, bold/italic/underline, alignment, spacing, indentation, bullet and numbered lists,
tables (with merged cells and shading), text boxes and embedded images (as data: URIs).
All document text is HTML-escaped and no scripts or external resources are produced.
"""
import base64
import html
import io
import re
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
V = "{urn:schemas-microsoft-com:vml}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"

MAX_IMAGE_BYTES = 3 * 1024 * 1024
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".bmp": "image/bmp", ".svg": "image/svg+xml", ".webp": "image/webp"}
HIGHLIGHT = {"yellow": "#ffff00", "green": "#00ff00", "cyan": "#00ffff", "magenta": "#ff00ff", "blue": "#0000ff",
             "red": "#ff0000", "darkBlue": "#000080", "darkCyan": "#008080", "darkGreen": "#008000",
             "darkMagenta": "#800080", "darkRed": "#800000", "darkYellow": "#808000", "darkGray": "#808080",
             "lightGray": "#c0c0c0", "black": "#000000"}


def _v(el, tag, attr="val"):
    if el is None:
        return None
    x = el.find(W + tag)
    return x.get(W + attr) if x is not None else None


def _hex(val):
    if val and re.fullmatch(r"[0-9A-Fa-f]{6}", val):
        return "#" + val.lower()
    return None


def _font_css(name):
    if not name:
        return None
    safe = re.sub(r"[^A-Za-z0-9 \-]", "", name)[:60]
    return f"'{safe}', Arial, Helvetica, sans-serif" if safe else None


class DocxRenderer:
    def __init__(self, data):
        try:
            self.z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueError("The Word file could not be opened.")
        self.names = set(self.z.namelist())
        if "word/document.xml" not in self.names:
            raise ValueError("This file is not a valid Word document.")
        self.styles = {}
        self.default_rpr = {}
        self.default_ppr = {}
        self.num_map = {}       # numId -> abstractNumId
        self.abstract = {}      # abstractNumId -> {ilvl: (numFmt, lvlText, indent_pt)}
        self.counters = {}
        self.image_budget = 12 * 1024 * 1024
        self._load_styles()
        self._load_numbering()

    # ── styles ──
    def _xml(self, name):
        if name not in self.names:
            return None
        try:
            return ET.fromstring(self.z.read(name))
        except ET.ParseError:
            return None

    def _rpr_dict(self, rpr):
        d = {}
        if rpr is None:
            return d
        for tag, key in (("b", "bold"), ("i", "italic"), ("caps", "caps"), ("strike", "strike")):
            el = rpr.find(W + tag)
            if el is not None:
                d[key] = el.get(W + "val") not in ("0", "false", "none")
        u = rpr.find(W + "u")
        if u is not None:
            d["underline"] = u.get(W + "val") not in (None, "none", "0")
        c = _hex(_v(rpr, "color"))
        if c:
            d["color"] = c
        sz = _v(rpr, "sz")
        if sz and sz.isdigit():
            d["size"] = int(sz) / 2
        fonts = rpr.find(W + "rFonts")
        if fonts is not None:
            f = fonts.get(W + "ascii") or fonts.get(W + "hAnsi")
            if f:
                d["font"] = f
        hl = _v(rpr, "highlight")
        if hl in HIGHLIGHT:
            d["highlight"] = HIGHLIGHT[hl]
        shd = rpr.find(W + "shd")
        if shd is not None and _hex(shd.get(W + "fill")):
            d["highlight"] = _hex(shd.get(W + "fill"))
        va = _v(rpr, "vertAlign")
        if va in ("superscript", "subscript"):
            d["valign"] = va
        vanish = rpr.find(W + "vanish")
        if vanish is not None and vanish.get(W + "val") not in ("0", "false"):
            d["hidden"] = True
        return d

    def _ppr_dict(self, ppr):
        d = {}
        if ppr is None:
            return d
        jc = _v(ppr, "jc")
        if jc:
            d["align"] = {"both": "justify", "center": "center", "right": "right", "end": "right"}.get(jc, "left")
        sp = ppr.find(W + "spacing")
        if sp is not None:
            for k in ("before", "after"):
                v = sp.get(W + k)
                if v and v.lstrip("-").isdigit():
                    d[k] = int(v) / 20
            line, rule = sp.get(W + "line"), sp.get(W + "lineRule")
            if line and line.isdigit() and rule in (None, "auto"):
                d["line"] = max(0.9, min(int(line) / 240, 3))
        ind = ppr.find(W + "ind")
        if ind is not None:
            for k, key in (("left", "left"), ("start", "left"), ("hanging", "hanging"), ("firstLine", "first")):
                v = ind.get(W + k)
                if v and v.lstrip("-").isdigit():
                    d[key] = int(v) / 20
        shd = ppr.find(W + "shd")
        if shd is not None and _hex(shd.get(W + "fill")):
            d["bg"] = _hex(shd.get(W + "fill"))
        numpr = ppr.find(W + "numPr")
        if numpr is not None:
            nid, lvl = _v(numpr, "numId"), _v(numpr, "ilvl")
            if nid and nid != "0":
                d["num"] = (nid, int(lvl) if lvl and lvl.isdigit() else 0)
        bdr = ppr.find(W + "pBdr")
        if bdr is not None:
            bottom = bdr.find(W + "bottom")
            if bottom is not None and bottom.get(W + "val") not in (None, "none", "nil"):
                d["border_bottom"] = _hex(bottom.get(W + "color")) or "#999999"
        return d

    def _load_styles(self):
        root = self._xml("word/styles.xml")
        if root is None:
            return
        dd = root.find(W + "docDefaults")
        if dd is not None:
            self.default_rpr = self._rpr_dict(dd.find(f"{W}rPrDefault/{W}rPr"))
            self.default_ppr = self._ppr_dict(dd.find(f"{W}pPrDefault/{W}pPr"))
        raw = {}
        for st in root.findall(W + "style"):
            sid = st.get(W + "styleId")
            if not sid:
                continue
            raw[sid] = {
                "type": st.get(W + "type"),
                "based": _v(st, "basedOn"),
                "r": self._rpr_dict(st.find(W + "rPr")),
                "p": self._ppr_dict(st.find(W + "pPr")),
                "default": st.get(W + "default") in ("1", "true"),
            }
        def resolve(sid, depth=0):
            s = raw.get(sid)
            if not s or depth > 10:
                return {"r": {}, "p": {}}
            base = resolve(s["based"], depth + 1) if s["based"] else {"r": {}, "p": {}}
            return {"r": {**base["r"], **s["r"]}, "p": {**base["p"], **s["p"]}}
        for sid in raw:
            self.styles[sid] = resolve(sid)
        self.default_para_style = next((sid for sid, s in raw.items() if s["type"] == "paragraph" and s["default"]), None)

    def _load_numbering(self):
        root = self._xml("word/numbering.xml")
        if root is None:
            return
        for an in root.findall(W + "abstractNum"):
            aid = an.get(W + "abstractNumId")
            lv = {}
            for l in an.findall(W + "lvl"):
                il = int(l.get(W + "ilvl", "0"))
                ind = l.find(f"{W}pPr/{W}ind")
                left = ind.get(W + "left") if ind is not None else None
                lv[il] = (_v(l, "numFmt") or "bullet", _v(l, "lvlText") or "•",
                          int(left) / 20 if left and left.isdigit() else 18 * (il + 1))
            self.abstract[aid] = lv
        for n in root.findall(W + "num"):
            self.num_map[n.get(W + "numId")] = _v(n, "abstractNumId")

    # ── rendering ──
    def render(self):
        parts = []
        for name in sorted(n for n in self.names if re.match(r"word/header\d*\.xml$", n)):
            root = self._xml(name)
            if root is not None:
                body = self._children(root, name)
                if re.sub(r"<[^>]+>|\s", "", body):
                    parts.append(f'<div class="hdr">{body}</div>')
        doc = self._xml("word/document.xml")
        body = doc.find(W + "body") if doc is not None else None
        parts.append(self._children(body, "word/document.xml") if body is not None else "")
        base = self.default_rpr
        font = _font_css(base.get("font")) or "Calibri, Arial, Helvetica, sans-serif"
        size = base.get("size") or 11
        page_css = (f"body{{margin:0;background:#e9ecf2;font-family:{font};font-size:{size}pt;color:#000;line-height:1.15}}"
                    ".page{background:#fff;max-width:794px;margin:18px auto;padding:56px 64px;box-shadow:0 2px 10px rgba(0,0,0,.15);box-sizing:border-box}"
                    "p{margin:0;min-height:1em;white-space:pre-wrap;word-wrap:break-word}"
                    "table{border-collapse:collapse;width:100%;margin:4px 0}td,th{vertical-align:top;padding:3px 6px}"
                    "img{max-width:100%;height:auto}.hdr{border-bottom:1px dashed #ddd;margin-bottom:12px;padding-bottom:6px}"
                    ".li{display:flex;gap:6px}.li .mk{flex-shrink:0;min-width:14px;text-align:right}"
                    "@media(max-width:820px){.page{padding:24px 18px;margin:0}}")
        return (f"<!doctype html><html><head><meta charset='utf-8'><style>{page_css}</style></head>"
                f"<body><div class='page'>{''.join(parts)}</div></body></html>")

    def _children(self, el, part):
        out = []
        for child in el:
            tag = child.tag
            if tag == W + "p":
                out.append(self._paragraph(child, part))
            elif tag == W + "tbl":
                out.append(self._table(child, part))
            elif tag == W + "sdt":
                content = child.find(W + "sdtContent")
                if content is not None:
                    out.append(self._children(content, part))
            elif tag in (MC + "AlternateContent",):
                choice = child.find(MC + "Choice")
                if choice is not None:
                    out.append(self._children(choice, part))
        return "".join(out)

    def _table(self, tbl, part):
        rows = []
        for tr in tbl.findall(W + "tr"):
            cells = []
            for tc in tr.findall(W + "tc"):
                tcpr = tc.find(W + "tcPr")
                attrs, css = "", []
                span = _v(tcpr, "gridSpan")
                if span and span.isdigit() and int(span) > 1:
                    attrs += f' colspan="{int(span)}"'
                vmerge = tcpr.find(W + "vMerge") if tcpr is not None else None
                if vmerge is not None and vmerge.get(W + "val") != "restart":
                    continue  # continuation of a vertically merged cell
                shd = tcpr.find(W + "shd") if tcpr is not None else None
                if shd is not None and _hex(shd.get(W + "fill")):
                    css.append(f"background:{_hex(shd.get(W + 'fill'))}")
                width = tcpr.find(W + "tcW") if tcpr is not None else None
                if width is not None and width.get(W + "type") == "dxa" and (width.get(W + "w") or "").isdigit():
                    css.append(f"width:{int(width.get(W + 'w')) / 20:.0f}pt")
                style = f' style="{";".join(css)}"' if css else ""
                cells.append(f"<td{attrs}{style}>{self._children(tc, part)}</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
        borders = tbl.find(f"{W}tblPr/{W}tblBorders")
        has_border = borders is not None and any(
            b.get(W + "val") not in (None, "none", "nil") for b in borders)
        cls = ' style="border:1px solid #bbb"' if has_border else ""
        if has_border:
            rows = [r.replace("<td", '<td style="border:1px solid #bbb"', 1) if 'style="' not in r[:30] else r for r in rows]
        return f"<table{cls}>{''.join(rows)}</table>"

    def _paragraph(self, p, part):
        ppr = p.find(W + "pPr")
        sid = _v(ppr, "pStyle") or self.default_para_style
        style = self.styles.get(sid, {"r": {}, "p": {}})
        pp = {**self.default_ppr, **style["p"], **self._ppr_dict(ppr)}
        base_r = {**self.default_rpr, **style["r"]}
        if ppr is not None:
            base_r = {**base_r, **{k: v for k, v in self._rpr_dict(ppr.find(W + "rPr")).items() if k not in ("hidden",)}}
        inner = self._runs(p, base_r, part)
        css = []
        if pp.get("align") and pp["align"] != "left":
            css.append(f"text-align:{pp['align']}")
        if pp.get("before"):
            css.append(f"margin-top:{pp['before']:.1f}pt")
        css.append(f"margin-bottom:{pp.get('after', 0):.1f}pt")
        if pp.get("line"):
            css.append(f"line-height:{pp['line']:.2f}")
        if pp.get("bg"):
            css.append(f"background:{pp['bg']}")
        if pp.get("border_bottom"):
            css.append(f"border-bottom:1px solid {pp['border_bottom']};padding-bottom:2px")
        size = base_r.get("size")
        if size:
            css.append(f"font-size:{size}pt")
        font = _font_css(base_r.get("font"))
        if font:
            css.append(f"font-family:{font}")
        marker = ""
        num = pp.get("num")
        left = pp.get("left", 0)
        if num:
            nid, lvl = num
            fmt, text, ind = self.abstract.get(self.num_map.get(nid), {}).get(lvl, ("bullet", "•", 18 * (lvl + 1)))
            left = pp.get("left", ind)
            key = (nid, lvl)
            if fmt == "bullet":
                ch = text if text and len(text) <= 2 else "•"
                if ch in ("", "", "", "", "", ""):
                    ch = {"": "▪", "": "➢", "": "✓", "": "■"}.get(ch, "•")
                if ch.strip() == "o":
                    ch = "○"
                marker = ch
            elif fmt != "none":
                self.counters[key] = self.counters.get(key, 0) + 1
                for k in list(self.counters):  # reset deeper levels
                    if k[0] == nid and k[1] > lvl:
                        self.counters.pop(k)
                n = self.counters[key]
                label = {"lowerLetter": chr(96 + (n - 1) % 26 + 1), "upperLetter": chr(64 + (n - 1) % 26 + 1),
                         "lowerRoman": _roman(n).lower(), "upperRoman": _roman(n)}.get(fmt, str(n))
                marker = re.sub(r"%\d", label, text or "%1.")
        if left:
            css.append(f"padding-left:{max(left - (pp.get('hanging', 0) if num else 0), 0):.0f}pt")
        if pp.get("first") and not num:
            css.append(f"text-indent:{pp['first']:.0f}pt")
        style_attr = f' style="{";".join(css)}"'
        if marker:
            mk_style = f' style="color:{base_r["color"]}"' if base_r.get("color") else ""
            return (f'<div class="li"{style_attr}><span class="mk"{mk_style}>{html.escape(marker)}</span>'
                    f'<p style="margin:0">{inner or "&nbsp;"}</p></div>')
        return f"<p{style_attr}>{inner}</p>"

    def _runs(self, el, base_r, part):
        out = []
        for child in el:
            tag = child.tag
            if tag == W + "r":
                out.append(self._run(child, base_r, part))
            elif tag in (W + "hyperlink", W + "smartTag", W + "ins", W + "fldSimple", W + "customXml"):
                out.append(self._runs(child, base_r, part))
            elif tag == W + "sdt":
                c = child.find(W + "sdtContent")
                if c is not None:
                    out.append(self._runs(c, base_r, part))
            elif tag == MC + "AlternateContent":
                choice = child.find(MC + "Choice")
                if choice is not None:
                    out.append(self._runs(choice, base_r, part))
        return "".join(out)

    def _run(self, r, base_r, part):
        rpr = r.find(W + "rPr")
        rs = {**base_r}
        if rpr is not None:
            rstyle = _v(rpr, "rStyle")
            if rstyle in self.styles:
                rs.update(self.styles[rstyle]["r"])
            rs.update(self._rpr_dict(rpr))
        if rs.get("hidden"):
            return ""
        pieces = []
        for c in r:
            tag = c.tag
            if tag == W + "t":
                t = c.text or ""
                pieces.append(html.escape(t.upper() if rs.get("caps") else t))
            elif tag == W + "tab":
                pieces.append("&emsp;&emsp;")
            elif tag in (W + "br", W + "cr"):
                pieces.append("<br>")
            elif tag == W + "noBreakHyphen":
                pieces.append("-")
            elif tag == W + "sym":
                pieces.append("•")
            elif tag == W + "drawing":
                pieces.append(self._drawing(c, part))
            elif tag == W + "pict":
                pieces.append(self._vml(c, part))
            elif tag == MC + "AlternateContent":
                choice = c.find(MC + "Choice")
                if choice is not None:
                    for d in choice:
                        if d.tag == W + "drawing":
                            pieces.append(self._drawing(d, part))
        text = "".join(pieces)
        if not text:
            return ""
        css = []
        if rs.get("bold"):
            css.append("font-weight:bold")
        if rs.get("italic"):
            css.append("font-style:italic")
        deco = [d for d, k in (("underline", "underline"), ("line-through", "strike")) if rs.get(k)]
        if deco:
            css.append("text-decoration:" + " ".join(deco))
        if rs.get("color") and rs["color"] != base_r.get("color"):
            css.append(f"color:{rs['color']}")
        elif rs.get("color"):
            css.append(f"color:{rs['color']}")
        if rs.get("size") and rs["size"] != base_r.get("size"):
            css.append(f"font-size:{rs['size']}pt")
        if rs.get("font") and rs["font"] != base_r.get("font"):
            f = _font_css(rs["font"])
            if f:
                css.append(f"font-family:{f}")
        if rs.get("highlight"):
            css.append(f"background:{rs['highlight']}")
        if rs.get("valign"):
            css.append("vertical-align:" + ("super" if rs["valign"] == "superscript" else "sub") + ";font-size:75%")
        return f'<span style="{";".join(css)}">{text}</span>' if css else text

    def _rels(self, part):
        folder, fname = part.rsplit("/", 1)
        root = self._xml(f"{folder}/_rels/{fname}.rels")
        rels = {}
        if root is not None:
            for rel in root.findall(PKG_REL + "Relationship"):
                if rel.get("TargetMode") == "External":
                    continue
                rels[rel.get("Id")] = rel.get("Target")
        return rels

    def _image(self, rid, part, width_px=None):
        target = self._rels(part).get(rid)
        if not target:
            return ""
        folder = part.rsplit("/", 1)[0]
        path = target.lstrip("/") if target.startswith("/") else f"{folder}/{target}"
        path = re.sub(r"[^/]+/\.\./", "", path)
        ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
        mime = IMAGE_TYPES.get(ext)
        if not mime or path not in self.names:
            return ""
        data = self.z.read(path)
        if len(data) > MAX_IMAGE_BYTES or len(data) > self.image_budget:
            return '<span style="color:#999;font-size:9pt">[image]</span>'
        self.image_budget -= len(data)
        w = f' width="{int(width_px)}"' if width_px else ""
        return f'<img src="data:{mime};base64,{base64.b64encode(data).decode()}"{w} alt="">'

    def _drawing(self, d, part):
        out = []
        extent = d.find(f".//{WP}extent")
        width = int(extent.get("cx")) / 9525 if extent is not None and (extent.get("cx") or "").isdigit() else None
        for blip in d.iter(A + "blip"):
            rid = blip.get(R + "embed")
            if rid:
                out.append(self._image(rid, part, width))
        for box in d.iter(W + "txbxContent"):
            out.append(f'<div style="display:block">{self._children(box, part)}</div>')
        return "".join(out)

    def _vml(self, pict, part):
        out = []
        for im in pict.iter(V + "imagedata"):
            rid = im.get(R + "id")
            if rid:
                out.append(self._image(rid, part))
        for box in pict.iter(W + "txbxContent"):
            out.append(f'<div>{self._children(box, part)}</div>')
        return "".join(out)


def _roman(n):
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
            (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


def docx_to_html(data):
    return DocxRenderer(data).render()


def text_to_html(text):
    body = html.escape(text)
    return ("<!doctype html><html><head><meta charset='utf-8'><style>body{margin:0;background:#e9ecf2;font-family:"
            "Consolas,Menlo,monospace;font-size:10.5pt}.page{background:#fff;max-width:794px;margin:18px auto;"
            "padding:48px 56px;box-shadow:0 2px 10px rgba(0,0,0,.15);white-space:pre-wrap;word-wrap:break-word}"
            f"</style></head><body><div class='page'>{body}</div></body></html>")
