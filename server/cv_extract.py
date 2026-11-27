"""
Vendora AI - CV text extraction (offline, Python standard library only).

Supported: PDF (text-based), DOCX, TXT/MD.
If the optional packages `pypdf` or `pdfminer.six` happen to be installed they are used
as a fallback for unusual PDFs, but nothing beyond the standard library is required.
"""
import base64
import re
import zipfile
import zlib
import io
import xml.etree.ElementTree as ET


class ExtractionError(Exception):
    pass


SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".txt", ".md")


def extract_text(filename, data):
    return extract_text_and_hints(filename, data)[0]


def _large_lines(sized):
    """Lines set in a clearly larger font than the body text (names, headings), biggest first."""
    vals = sorted(sz for t, sz in sized if t.strip() and sz)
    if not vals:
        return []
    body = vals[len(vals) // 2]
    big = [(i, normalise(t), sz) for i, (t, sz) in enumerate(sized) if sz and sz >= body * 1.3 and t.strip()]
    big.sort(key=lambda x: (-x[2], x[0]))
    return [{"order": i, "text": t, "size": sz} for i, t, sz in big[:10] if t]


def extract_text_and_hints(filename, data):
    """Return (text, hints). hints['large_lines'] lists text set in large fonts (likely the name)."""
    name = (filename or "").lower()
    sized = []
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        text, sized = extract_pdf(data, with_sizes=True)
    elif name.endswith(".docx") or (data[:2] == b"PK" and not name.endswith((".txt", ".md"))):
        text = extract_docx(data)
        sized = docx_sized_paragraphs(data)
    elif name.endswith((".txt", ".md")):
        text = decode_text(data)
    elif name.endswith(".doc"):
        raise ExtractionError("Old Word .doc files are not supported. Please save the CV as PDF or DOCX and upload again.")
    else:
        raise ExtractionError("Unsupported file type. Please upload a PDF, DOCX or TXT file.")
    text = normalise(text)
    hints = {"large_lines": _large_lines(sized)}
    if len(re.sub(r"\s", "", text)) < 40:
        raise ExtractionError("No readable text was found. The file looks like a scanned image or is damaged; "
                              "please upload a text-based PDF or a DOCX file.")
    return text, hints


def decode_text(data):
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            t = data.decode(enc)
            if enc == "utf-16" and not data[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return t
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", "ignore")


def fix_letter_spacing(line):
    """'S U R E S H   P A T E L' -> 'SURESH PATEL' (only for runs of 3+ single letters)."""
    def join(chunk):
        return chunk.replace(" ", "") if re.fullmatch(r"(?:[^\W\d_] ){2,}[^\W\d_]", chunk.strip()) else chunk
    if not re.search(r"(?:[^\W\d_] ){2,}[^\W\d_]", line):
        return line
    parts = re.split(r"( {2,}|\t)", line)
    return "".join(join(p) if not p.isspace() else " " for p in parts)


def normalise(text):
    repl = {" ": " ", " ": " ", " ": " ", " ": " ", "​": "", "﻿": "",
            "‐": "-", "‑": "-", "": "•", "": "•", "\x00": ""}
    for a, b in repl.items():
        text = text.replace(a, b)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", fix_letter_spacing(ln)).strip() for ln in text.split("\n")]
    out, blank = [], 0
    for ln in lines:
        if not ln:
            blank += 1
            if blank <= 1:
                out.append("")
            continue
        blank = 0
        out.append(ln)
    return "\n".join(out).strip()


# ════════════════════════════════════════════════════════════════════════════
# DOCX
# ════════════════════════════════════════════════════════════════════════════
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def extract_docx(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ExtractionError("The DOCX file appears to be damaged and could not be opened.")
    names = z.namelist()
    if "word/document.xml" not in names:
        raise ExtractionError("This file is not a valid Word (DOCX) document.")
    parts = sorted(n for n in names if re.match(r"word/header\d*\.xml$", n))
    parts.append("word/document.xml")
    parts += sorted(n for n in names if re.match(r"word/footer\d*\.xml$", n))
    chunks = []
    for part in parts:
        try:
            root = ET.fromstring(z.read(part))
        except ET.ParseError:
            continue
        buf = []
        _walk_docx(root, buf)
        chunks.append("".join(buf))
    return "\n".join(chunks)


def docx_sized_paragraphs(data):
    """(text, size_pt) per paragraph; Title/Heading styles count as large."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        parts = sorted(n for n in z.namelist() if re.match(r"word/header\d*\.xml$", n)) + ["word/document.xml"]
        style_size = {}
        if "word/styles.xml" in z.namelist():
            sroot = ET.fromstring(z.read("word/styles.xml"))
            for st in sroot.iter(W + "style"):
                sid = st.get(W + "styleId")
                sz = st.find(f"{W}rPr/{W}sz")
                if sid and sz is not None and (sz.get(W + "val") or "").isdigit():
                    style_size[sid] = int(sz.get(W + "val")) / 2
        out = []
        for part in parts:
            root = ET.fromstring(z.read(part))
            for para in root.iter(W + "p"):
                texts, size = [], 0.0
                pstyle = para.find(f"{W}pPr/{W}pStyle")
                sid = pstyle.get(W + "val") if pstyle is not None else ""
                if sid in style_size:
                    size = style_size[sid]
                if sid and re.match(r"(title|heading1|name)", sid, re.I):
                    size = max(size, 26.0)
                for run in para.findall(W + "r"):
                    t = "".join(x.text or "" for x in run.findall(W + "t"))
                    texts.append(t)
                    sz = run.find(f"{W}rPr/{W}sz")
                    if t.strip() and sz is not None and (sz.get(W + "val") or "").isdigit():
                        size = max(size, int(sz.get(W + "val")) / 2)
                txt = "".join(texts).strip()
                if txt:
                    out.append((txt, size or 11.0))
        return out
    except Exception:
        return []


def _walk_docx(el, buf):
    tag = el.tag
    if tag == MC_FALLBACK:  # duplicate of the mc:Choice content
        return
    if tag == W + "t":
        buf.append(el.text or "")
    elif tag == W + "tab":
        buf.append("\t")
    elif tag in (W + "br", W + "cr"):
        buf.append("\n")
    for child in el:
        _walk_docx(child, buf)
    if tag == W + "p":
        buf.append("\n")
    elif tag == W + "tc":  # table cell
        buf.append(" | ")


# ════════════════════════════════════════════════════════════════════════════
# PDF
# ════════════════════════════════════════════════════════════════════════════
def extract_pdf(data, with_sizes=False):
    if b"/Encrypt" in data[-4096:] or re.search(rb"/Encrypt\s+\d+\s+\d+\s+R", data):
        text = _optional_pdf_libs(data)
        if text:
            return (text, []) if with_sizes else text
        raise ExtractionError("This PDF is password protected or encrypted. Please upload an unprotected copy.")
    sized = []
    try:
        ext = PdfTextExtractor(data)
        text = ext.extract()
        sized = ext.sized_lines
    except Exception:
        text = ""
    if len(re.sub(r"\s", "", text)) < 40:
        alt = _optional_pdf_libs(data)
        if alt and len(alt) > len(text):
            text, sized = alt, []
    return (text, sized) if with_sizes else text


def _optional_pdf_libs(data):
    try:
        import logging
        logging.getLogger("pypdf").setLevel(logging.CRITICAL)
        from pypdf import PdfReader  # optional
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                return ""
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    except Exception:
        pass
    try:
        from pdfminer.high_level import extract_text as pm_extract  # optional
        return pm_extract(io.BytesIO(data))
    except Exception:
        return ""


class Ref:
    __slots__ = ("num",)

    def __init__(self, num):
        self.num = num


class Name(str):
    pass


_WS = b" \t\r\n\x0c\x00"
_DELIM = b"()<>[]{}/%"


class Lexer:
    """Minimal PDF object/content tokenizer."""

    def __init__(self, data, pos=0):
        self.d = data
        self.i = pos
        self.n = len(data)

    def skip_ws(self):
        d, n = self.d, self.n
        while self.i < n:
            c = d[self.i]
            if c in _WS:
                self.i += 1
            elif c == 0x25:  # % comment
                while self.i < n and d[self.i] not in b"\r\n":
                    self.i += 1
            else:
                break

    def token(self):
        """Return next token: ('num', v) ('name', s) ('str', bytes) ('hex', bytes) ('op', s) ('[',) etc."""
        self.skip_ws()
        if self.i >= self.n:
            return None
        d = self.d
        c = d[self.i]
        if c == 0x28:  # (
            return ("str", self._literal())
        if c == 0x3C:  # <
            if d[self.i + 1:self.i + 2] == b"<":
                self.i += 2
                return ("<<",)
            return ("str", self._hex())
        if c == 0x3E and d[self.i + 1:self.i + 2] == b">":
            self.i += 2
            return (">>",)
        if c in b"[]{}":
            self.i += 1
            return (chr(c),)
        if c == 0x2F:  # /
            j = self.i + 1
            while j < self.n and d[j] not in _WS and d[j] not in _DELIM:
                j += 1
            raw = d[self.i + 1:j]
            self.i = j
            raw = re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
            return ("name", Name(raw.decode("latin-1")))
        j = self.i
        while j < self.n and d[j] not in _WS and d[j] not in _DELIM:
            j += 1
        if j == self.i:  # stray delimiter
            self.i += 1
            return ("op", chr(c))
        word = d[self.i:j]
        self.i = j
        try:
            if b"." in word:
                return ("num", float(word))
            return ("num", int(word))
        except ValueError:
            return ("op", word.decode("latin-1"))

    def _literal(self):
        d, out, depth = self.d, bytearray(), 1
        self.i += 1
        esc = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12,
               ord("("): 40, ord(")"): 41, ord("\\"): 92}
        while self.i < self.n:
            c = d[self.i]
            if c == 0x5C:  # backslash
                self.i += 1
                if self.i >= self.n:
                    break
                c2 = d[self.i]
                if c2 in esc:
                    out.append(esc[c2])
                    self.i += 1
                elif 0x30 <= c2 <= 0x37:
                    j = self.i
                    while j < self.n and j < self.i + 3 and 0x30 <= d[j] <= 0x37:
                        j += 1
                    out.append(int(d[self.i:j], 8) & 0xFF)
                    self.i = j
                elif c2 in b"\r\n":
                    self.i += 1
                    if c2 == 13 and self.i < self.n and d[self.i] == 10:
                        self.i += 1
                else:
                    out.append(c2)
                    self.i += 1
                continue
            if c == 0x28:
                depth += 1
            elif c == 0x29:
                depth -= 1
                if depth == 0:
                    self.i += 1
                    break
            out.append(c)
            self.i += 1
        return bytes(out)

    def _hex(self):
        j = self.d.find(b">", self.i)
        if j < 0:
            j = self.n
        raw = re.sub(rb"[^0-9a-fA-F]", b"", self.d[self.i + 1:j])
        self.i = j + 1
        if len(raw) % 2:
            raw += b"0"
        try:
            return bytes.fromhex(raw.decode())
        except ValueError:
            return b""

    def parse_object(self):
        tok = self.token()
        return self._build(tok)

    def _build(self, tok):
        if tok is None:
            return None
        kind = tok[0]
        if kind == "num":
            # look ahead for "n g R"
            save = self.i
            t2 = self.token()
            if t2 and t2[0] == "num" and isinstance(tok[1], int):
                t3 = self.token()
                if t3 and t3[0] == "op" and t3[1] == "R":
                    return Ref(tok[1])
            self.i = save
            return tok[1]
        if kind in ("name", "str"):
            return tok[1]
        if kind == "[":
            arr = []
            while True:
                t = self.token()
                if t is None or t[0] == "]":
                    return arr
                arr.append(self._build(t))
        if kind == "<<":
            dct = {}
            while True:
                t = self.token()
                if t is None or t[0] == ">>":
                    return dct
                if t[0] != "name":
                    continue
                dct[str(t[1])] = self._build(self.token())
        if kind == "op":
            if tok[1] == "true":
                return True
            if tok[1] == "false":
                return False
            return None
        return None


# Common glyph names used in /Differences arrays
_GLYPHS = {
    "space": " ", "exclam": "!", "quotedbl": '"', "numbersign": "#", "dollar": "$", "percent": "%",
    "ampersand": "&", "quotesingle": "'", "quoteright": "’", "quoteleft": "‘",
    "parenleft": "(", "parenright": ")", "asterisk": "*", "plus": "+", "comma": ",", "hyphen": "-",
    "period": ".", "slash": "/", "colon": ":", "semicolon": ";", "less": "<", "equal": "=",
    "greater": ">", "question": "?", "at": "@", "bracketleft": "[", "backslash": "\\",
    "bracketright": "]", "underscore": "_", "bar": "|", "endash": "-", "emdash": "-",
    "bullet": "•", "quotedblleft": '"', "quotedblright": '"', "fi": "fi", "fl": "fl",
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "registered": "®", "copyright": "©",
    "trademark": "™", "ellipsis": "...", "middot": "·", "periodcentered": "·",
}


class Font:
    def __init__(self):
        self.cmap = None        # code -> unicode
        self.code_len = 1
        self.encoding = None    # code -> unicode for simple fonts
        self.widths = {}
        self.default_width = 500
        self.type0 = False

    def decode(self, raw):
        """Yield (text, width_in_glyph_units, is_space) for each code."""
        out = []
        step = self.code_len
        i = 0
        while i < len(raw):
            if self.cmap is not None and step == 1 and self.type0 is False:
                code = raw[i]
                i += 1
            elif step == 2:
                code = int.from_bytes(raw[i:i + 2], "big")
                i += 2
            else:
                code = raw[i]
                i += 1
            if self.cmap is not None:
                ch = self.cmap.get(code)
                if ch is None and not self.type0:
                    ch = self._simple(code)
                elif ch is None:
                    ch = ""
            elif self.type0:
                ch = ""
            else:
                ch = self._simple(code)
            out.append((ch, self.widths.get(code, self.default_width), code == 32 and not self.type0))
        return out

    def _simple(self, code):
        if self.encoding and code in self.encoding:
            return self.encoding[code]
        try:
            return bytes([code]).decode("cp1252")
        except UnicodeDecodeError:
            return bytes([code]).decode("latin-1")


class PdfTextExtractor:
    MAX_DEPTH = 6

    def __init__(self, data):
        self.data = data
        self.objs = {}      # num -> (value, raw_stream or None)
        self.fonts = {}     # object num -> Font
        self.sized_lines = []  # (text, font_size) in reading order
        self._load_objects()

    # ── object table ──
    def _load_objects(self):
        d = self.data
        last_end = 0
        for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj\b", d):
            if m.start() < last_end:
                continue
            num = int(m.group(1))
            lex = Lexer(d, m.end())
            try:
                val = lex.parse_object()
            except Exception:
                continue
            stream = None
            lex.skip_ws()
            if d.startswith(b"stream", lex.i):
                s = lex.i + 6
                if d[s:s + 2] == b"\r\n":
                    s += 2
                elif d[s:s + 1] in (b"\n", b"\r"):
                    s += 1
                length = val.get("Length") if isinstance(val, dict) else None
                e = -1
                if isinstance(length, int) and 0 < length and d[s + length:s + length + 30].lstrip().startswith(b"endstream"):
                    e = s + length
                if e < 0:
                    e = d.find(b"endstream", s)
                    if e < 0:
                        e = len(d)
                stream = d[s:e]
                lex.i = e
            end = d.find(b"endobj", lex.i)
            last_end = end if end > 0 else lex.i
            self.objs[num] = (val, stream)
        # compressed object streams (PDF 1.5+)
        for num, (val, stream) in list(self.objs.items()):
            if isinstance(val, dict) and val.get("Type") == "ObjStm" and stream is not None:
                self._load_objstm(val, stream)

    def _load_objstm(self, val, stream):
        data = self.decode_stream(val, stream)
        if not data:
            return
        try:
            n, first = int(val.get("N", 0)), int(val.get("First", 0))
        except (TypeError, ValueError):
            return
        lex = Lexer(data)
        pairs = []
        for _ in range(n):
            a, b = lex.token(), lex.token()
            if not a or not b:
                break
            pairs.append((a[1], b[1]))
        for idx, (onum, off) in enumerate(pairs):
            if onum in self.objs:
                continue
            try:
                o = Lexer(data, first + off).parse_object()
            except Exception:
                continue
            self.objs[onum] = (o, None)

    def resolve(self, v, depth=0):
        while isinstance(v, Ref) and depth < 20:
            v = self.objs.get(v.num, (None, None))[0]
            depth += 1
        return v

    def stream_of(self, ref):
        if not isinstance(ref, Ref):
            return None, None
        val, raw = self.objs.get(ref.num, (None, None))
        if raw is None:
            return val, None
        return val, self.decode_stream(val, raw)

    def decode_stream(self, dct, raw):
        filters = self.resolve(dct.get("Filter")) if isinstance(dct, dict) else None
        if filters is None:
            filters = []
        elif not isinstance(filters, list):
            filters = [filters]
        data = raw
        for f in filters:
            f = str(self.resolve(f))
            if f in ("FlateDecode", "Fl"):
                try:
                    data = zlib.decompress(data)
                except zlib.error:
                    try:
                        data = zlib.decompressobj().decompress(data)
                    except zlib.error:
                        return b""
            elif f in ("ASCIIHexDecode", "AHx"):
                hexs = re.sub(rb"[^0-9a-fA-F]", b"", data.split(b">")[0])
                data = bytes.fromhex((hexs + (b"0" if len(hexs) % 2 else b"")).decode())
            elif f in ("ASCII85Decode", "A85"):
                try:
                    body = data.strip()
                    if body.startswith(b"<~"):
                        body = body[2:]
                    if not body.endswith(b"~>"):
                        body += b"~>"
                    data = base64.a85decode(b"<~" + body, adobe=True)
                except ValueError:
                    return b""
            else:
                return b""  # images (DCT, JBIG2, ...) carry no text
        return data

    # ── pages ──
    def pages(self):
        root = None
        for num in sorted(self.objs):
            val = self.objs[num][0]
            if isinstance(val, dict) and val.get("Type") == "Catalog":
                root = val
        out = []
        if root is not None:
            self._walk_pages(self.resolve(root.get("Pages")), {}, out, set())
        if not out:
            for num in sorted(self.objs):
                val = self.objs[num][0]
                if isinstance(val, dict) and val.get("Type") == "Page":
                    out.append((val, self.resolve(val.get("Resources")) or {}))
        return out

    def _walk_pages(self, node, inherited, out, seen):
        if not isinstance(node, dict) or id(node) in seen:
            return
        seen.add(id(node))
        res = self.resolve(node.get("Resources")) or inherited
        if node.get("Type") == "Page" or ("Contents" in node and "Kids" not in node):
            out.append((node, res))
            return
        for kid in self.resolve(node.get("Kids")) or []:
            self._walk_pages(self.resolve(kid), res, out, seen)

    # ── fonts ──
    def font(self, ref):
        key = ref.num if isinstance(ref, Ref) else id(ref)
        if key in self.fonts:
            return self.fonts[key]
        fd = self.resolve(ref) or {}
        f = Font()
        subtype = fd.get("Subtype")
        if subtype == "Type0":
            f.type0 = True
            f.code_len = 2
            desc = self.resolve(fd.get("DescendantFonts"))
            if isinstance(desc, list) and desc:
                cid = self.resolve(desc[0]) or {}
                f.default_width = cid.get("DW", 1000) if isinstance(cid.get("DW"), (int, float)) else 1000
                self._cid_widths(self.resolve(cid.get("W")), f)
        else:
            fc = self.resolve(fd.get("FirstChar"))
            ws = self.resolve(fd.get("Widths"))
            if isinstance(fc, int) and isinstance(ws, list):
                for k, w in enumerate(ws):
                    w = self.resolve(w)
                    if isinstance(w, (int, float)):
                        f.widths[fc + k] = w
            enc = self.resolve(fd.get("Encoding"))
            if isinstance(enc, dict):
                diffs = self.resolve(enc.get("Differences"))
                if isinstance(diffs, list):
                    f.encoding, code = {}, 0
                    for item in diffs:
                        if isinstance(item, int):
                            code = item
                        elif isinstance(item, str):
                            g = str(item)
                            ch = _GLYPHS.get(g)
                            if ch is None:
                                if len(g) == 1:
                                    ch = g
                                elif re.fullmatch(r"uni[0-9A-Fa-f]{4}", g):
                                    ch = chr(int(g[3:], 16))
                                else:
                                    ch = ""
                            f.encoding[code] = ch
                            code += 1
        tu = fd.get("ToUnicode")
        if isinstance(tu, Ref):
            _, cm = self.stream_of(tu)
            if cm:
                f.cmap, clen = parse_cmap(cm)
                if clen:
                    f.code_len = clen
        self.fonts[key] = f
        return f

    def _cid_widths(self, arr, f):
        if not isinstance(arr, list):
            return
        i = 0
        while i < len(arr):
            first = self.resolve(arr[i])
            nxt = self.resolve(arr[i + 1]) if i + 1 < len(arr) else None
            if isinstance(nxt, list):
                for k, w in enumerate(nxt):
                    w = self.resolve(w)
                    if isinstance(w, (int, float)) and isinstance(first, int):
                        f.widths[first + k] = w
                i += 2
            else:
                last = nxt
                w = self.resolve(arr[i + 2]) if i + 2 < len(arr) else None
                if isinstance(first, int) and isinstance(last, int) and isinstance(w, (int, float)) and last - first < 70000:
                    for c in range(first, last + 1):
                        f.widths[c] = w
                i += 3

    # ── content streams ──
    def extract(self):
        texts = []
        for page, res in self.pages():
            contents = self.resolve(page.get("Contents"))
            refs = contents if isinstance(contents, list) else [page.get("Contents")]
            data = b""
            for r in refs:
                _, s = self.stream_of(r)
                if s:
                    data += s + b"\n"
            buf = TextBuffer()
            self.run(data, res, buf, 0)
            texts.append(buf.text())
            self.sized_lines.extend(buf.lines)
        return "\n\n".join(t for t in texts if t.strip())

    def run(self, data, res, buf, depth):
        if depth > self.MAX_DEPTH or not data:
            return
        res = self.resolve(res) or {}
        fonts = self.resolve(res.get("Font")) or {}
        xobjs = self.resolve(res.get("XObject")) or {}
        lex = Lexer(data)
        stack = []
        font = Font()
        fs = 1.0
        tm = [1, 0, 0, 1, 0, 0]
        lm = [1, 0, 0, 1, 0, 0]
        leading = 0.0
        tc = 0.0
        tw = 0.0
        th = 1.0
        while True:
            tok = lex.token()
            if tok is None:
                break
            kind = tok[0]
            if kind != "op":
                if kind == "[":
                    arr = []
                    while True:
                        t = lex.token()
                        if t is None or t[0] == "]":
                            break
                        if t[0] in ("num", "str"):
                            arr.append(t[1])
                    stack.append(arr)
                elif kind == "<<":
                    lex.i -= 2
                    stack.append(lex.parse_object())
                elif kind in ("num", "str", "name"):
                    stack.append(tok[1])
                continue
            op = tok[1]
            try:
                if op == "BT":
                    tm = [1, 0, 0, 1, 0, 0]
                    lm = [1, 0, 0, 1, 0, 0]
                elif op == "Tf" and len(stack) >= 2:
                    fref = fonts.get(str(stack[-2])) if isinstance(fonts, dict) else None
                    font = self.font(fref) if fref is not None else Font()
                    fs = float(stack[-1]) or 1.0
                    buf.fs = max(abs(fs) * (abs(tm[3]) or abs(tm[0]) or 1.0), 1.0)
                elif op == "Tm" and len(stack) >= 6:
                    tm = [float(x) for x in stack[-6:]]
                    lm = tm[:]
                    buf.move(tm, fs)
                elif op in ("Td", "TD") and len(stack) >= 2:
                    tx, ty = float(stack[-2]), float(stack[-1])
                    if op == "TD":
                        leading = -ty
                    lm = [lm[0], lm[1], lm[2], lm[3], lm[4] + tx * lm[0] + ty * lm[2], lm[5] + tx * lm[1] + ty * lm[3]]
                    tm = lm[:]
                    buf.move(tm, fs)
                elif op == "T*":
                    lm = [lm[0], lm[1], lm[2], lm[3], lm[4] - leading * lm[2], lm[5] - leading * lm[3]]
                    tm = lm[:]
                    buf.move(tm, fs)
                elif op == "TL" and stack:
                    leading = float(stack[-1])
                elif op == "Tc" and stack:
                    tc = float(stack[-1])
                elif op == "Tw" and stack:
                    tw = float(stack[-1])
                elif op == "Tz" and stack:
                    th = float(stack[-1]) / 100.0
                elif op in ("Tj", "'", '"', "TJ") and stack:
                    if op in ("'", '"'):
                        lm = [lm[0], lm[1], lm[2], lm[3], lm[4] - leading * lm[2], lm[5] - leading * lm[3]]
                        tm = lm[:]
                        buf.move(tm, fs)
                    items = stack[-1] if op == "TJ" else [stack[-1]]
                    if not isinstance(items, list):
                        items = [items]
                    for it in items:
                        if isinstance(it, (int, float)):
                            adj = -it / 1000.0 * fs * th
                            if it < -180:
                                buf.space(adj * (abs(tm[0]) or 1.0))
                            tm[4] += adj * tm[0]
                            tm[5] += adj * tm[1]
                        elif isinstance(it, bytes):
                            for ch, w, is_sp in font.decode(it):
                                adv = (w / 1000.0 * fs + tc + (tw if is_sp else 0)) * th
                                buf.add(ch)
                                tm[4] += adv * tm[0]
                                tm[5] += adv * tm[1]
                    buf.after_show(tm)
                elif op == "Do" and stack:
                    xref = xobjs.get(str(stack[-1])) if isinstance(xobjs, dict) else None
                    xval, xdata = self.stream_of(xref)
                    if isinstance(xval, dict) and xval.get("Subtype") == "Form" and xdata:
                        buf.newline()
                        self.run(xdata, xval.get("Resources") or res, buf, depth + 1)
                elif op == "BI":
                    # skip inline image data
                    m = re.compile(rb"\sID\s").search(data, lex.i)
                    if m:
                        e = re.compile(rb"\sEI(\s|$)").search(data, m.end())
                        lex.i = e.end() if e else len(data)
                elif op == "ET":
                    pass
            except (TypeError, ValueError, IndexError, AttributeError):
                pass
            stack = []


class TextBuffer:
    """Turns positioned glyph runs into lines of text (with the font size of each line)."""

    def __init__(self):
        self.lines = []       # (text, font_size)
        self.cur = []         # characters, or ("SP", gap) markers
        self.cur_size = 0.0
        self.last_y = None
        self.end_x = None
        self.fs = 10.0

    def move(self, tm, fs):
        x, y = tm[4], tm[5]
        scale = abs(tm[3]) or abs(tm[0]) or 1.0
        size = max(fs * scale, 1.0)
        self.fs = size
        if self.last_y is not None and abs(y - self.last_y) > size * 0.45:
            self.newline()
        elif self.end_x is not None:
            gap = x - self.end_x
            if gap > size * 0.18:
                self.space(gap)
            elif gap < -size * 4:
                self.space(float("inf"))
        self.last_y = y

    def after_show(self, tm):
        self.end_x = tm[4]
        self.last_y = tm[5]

    def add(self, ch):
        if not ch:
            return
        if ch.isspace():
            self.space(float("inf"))  # a real space glyph is always a word break
            return
        self.cur.append(ch)
        self.cur_size = max(self.cur_size, self.fs)

    def space(self, gap=None):
        gap = float("inf") if gap is None else gap
        if not self.cur:
            return
        if isinstance(self.cur[-1], tuple):
            self.cur[-1] = ("SP", max(self.cur[-1][1], gap))
        else:
            self.cur.append(("SP", gap))

    @staticmethod
    def render(tokens):
        words, gaps, w = [], [], ""
        for t in tokens:
            if isinstance(t, tuple):
                if w:
                    words.append(w)
                    gaps.append(t[1])
                    w = ""
            else:
                w += t
        if w:
            words.append(w)
        gaps = gaps[:max(len(words) - 1, 0)]
        if len(words) >= 4 and sum(1 for x in words if len(x) == 1) / len(words) >= 0.7:
            # Letter-spaced text ("P R U T H V I R A J"): only the wider gaps are word breaks
            finite = sorted(g for g in gaps if g != float("inf"))
            med = finite[len(finite) // 2] if finite else 0
            out = words[0]
            for g, nxt in zip(gaps, words[1:]):
                out += (" " if (g == float("inf") or g > med * 1.6 + 0.01) else "") + nxt
            return out
        return " ".join(words)

    def newline(self):
        if self.cur:
            txt = self.render(self.cur)
            if txt.strip():
                self.lines.append((txt, round(self.cur_size, 1)))
        self.cur = []
        self.cur_size = 0.0
        self.end_x = None

    def text(self):
        self.newline()
        return "\n".join(t for t, _ in self.lines)


def parse_cmap(data):
    """Parse a ToUnicode CMap. Returns (mapping, code_length_bytes)."""
    text = data.decode("latin-1", "ignore")
    mapping = {}
    code_len = 0
    m = re.search(r"begincodespacerange\s*<([0-9A-Fa-f]+)>", text)
    if m:
        code_len = len(m.group(1)) // 2

    def u(hexstr):
        hexstr = re.sub(r"\s", "", hexstr)
        b = bytes.fromhex(hexstr + ("0" if len(hexstr) % 2 else ""))
        try:
            return b.decode("utf-16-be")
        except UnicodeDecodeError:
            return ""

    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            mapping[int(src, 16)] = u(dst)
            code_len = code_len or len(src) // 2
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, rest in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", block):
            a, b = int(lo, 16), int(hi, 16)
            code_len = code_len or len(lo) // 2
            if b - a > 65535:
                continue
            if rest.startswith("["):
                for k, dst in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", rest)):
                    mapping[a + k] = u(dst)
            else:
                base = rest[1:-1]
                if not base:
                    continue
                start = int(base, 16)
                width = len(base)
                for k in range(b - a + 1):
                    mapping[a + k] = u(format(start + k, "0%dX" % width))
    return mapping, code_len
