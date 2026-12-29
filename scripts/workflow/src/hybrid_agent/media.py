"""本机图像、扫描件和 Office 处理。仅消费已授权的字节。"""
import base64
import re
import threading
from io import BytesIO
from zipfile import ZipFile

from .file_input import FileInputError, CREDENTIAL, IMAGES

_lock = threading.RLock()
_engine = None


def require(ok, message):
    if not ok:
        raise FileInputError(message)


def photo(raw):
    from PIL import Image, ImageOps
    im = Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"])
    require(im.width * im.height <= 32_000_000 and not getattr(im, "is_animated", False),
            "请选择不超过 3200 万像素的静态图片。")
    return ImageOps.exif_transpose(im)


def jpeg(im, size):
    from PIL import Image
    im.thumbnail((size, size))
    canvas = Image.new("RGB", im.size, "white")
    rgba = im.convert("RGBA")
    canvas.paste(rgba, mask=rgba.getchannel("A"))
    out = BytesIO()
    canvas.save(out, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def ocr(im):
    global _engine
    im.thumbnail((2200, 2200))
    with _lock:
        if _engine is None:
            from rapidocr_onnxruntime import RapidOCR
            _engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
        import numpy as np
        rows, _ = _engine(np.asarray(im.convert("RGB"))[:, :, ::-1].copy())
    return "\n".join(line[1] for line in rows or [])


def pdf_text(raw, limit):
    from pypdf import PdfReader
    reader = PdfReader(BytesIO(raw))
    require(not reader.is_encrypted, "不支持加密 PDF。")
    require(len(reader.pages) <= 300, "请分批处理，每份 PDF 最多 300 页。")
    parts, scans = [], 0
    for i, page in enumerate(reader.pages):
        text = (page.extract_text() or "").strip()
        if not text:
            scans += 1
            require(scans <= 25, "每份最多识别 25 页扫描件，请先拆分。")
            import pypdfium2 as pdfium
            with _lock, pdfium.PdfDocument(raw) as doc:
                p = doc[i]
                scale = min(2, 2000 / max(p.get_size()))
                bmp = p.render(scale=scale)
                text = ocr(bmp.to_pil().copy())
                bmp.close()
                p.close()
        limit -= len(text)
        require(limit >= 0, "PDF 提取结果超过限制。")
        if text:
            parts.append(f"第 {i+1} 页\n{text}")
    return "\n".join(parts)


def office(raw, ext, limit, changes=None, pictures=False):
    """返回定位文本，或仅更新明确指定的段落、形状和单元格。"""
    from lxml import etree as et
    with ZipFile(BytesIO(raw)) as z:
        names = z.namelist()
        require(len(names) <= 5000 and len(names) == len(set(names))
                and sum(x.file_size for x in z.infolist()) <= min(128 << 20, limit * 16),
                "文档解压体积过大或包含重复部件。")
        require(not any(n.lower().endswith(("vbaproject.bin", ".exe")) or "_xmlsignatures/" in n for n in names),
                "不处理带宏或数字签名的文档。")
        lines, updates, seen = [], {}, set()
        parser = et.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
        def xml(name):
            data = z.read(name)
            require(b"<!DOCTYPE" not in data, "不支持带 DTD 的文档。")
            return et.fromstring(data, parser)
        def value(key, old):
            old = str(old).replace("\r", " ").replace("\n", " ")
            lines.append(f"{key}\t{old}")
            if changes and key in changes:
                seen.add(key)
                new = changes[key]
                require(isinstance(new, str) and new.strip() and len(new) <= 32767 and
                        not CREDENTIAL.search(new) and not re.search(r"[\x00-\x1f]", new), "修改值无效。")
                if new != old:
                    return new
        if ext == ".xlsx":
            from openpyxl import load_workbook
            book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
            try:
                for index, sheet in enumerate(book.worksheets, 1):
                    if sheet.sheet_state != "visible":
                        continue
                    name = sheet._worksheet_path
                    doc = xml(name)
                    lines.append(f"工作表 {index}　{sheet.title}")
                    cells = doc.findall(".//{*}sheetData/{*}row/{*}c")
                    require(len(cells) <= 100000, "单表超过十万个单元格，请拆分。")
                    dirty = False
                    for cell in cells:
                        key = f"S{index}!{cell.get('r')}"
                        f, v = cell.find("{*}f"), cell.find("{*}v")
                        typ = cell.get("t", "n")
                        if f is not None:
                            old = "=" + (f.text or "")
                        elif typ == "inlineStr":
                            old = "".join(t.text or "" for t in cell.findall(".//{*}t"))
                        elif v is not None and v.text is not None:
                            old = str(sheet._shared_strings[int(v.text)]) if typ == "s" else v.text
                        else:
                            continue
                        new = value(key, old)
                        if new is None:
                            continue
                        require(not doc.findall("{*}sheetProtection") and not (f is not None and f.attrib),
                                "受保护或共享公式单元格不能直接编辑。")
                        ns = et.QName(cell).namespace
                        for child in list(cell):
                            if et.QName(child).localname in ("v","is","f"):
                                cell.remove(child)
                        if new.startswith("="):
                            require(re.fullmatch(r"=(?:(?:SUM|AVERAGE|MIN|MAX|COUNT|ROUND|IF)\(|[A-Z]{1,3}[1-9]\d*|[0-9()+*/:., $<>=%-])+", new.upper())
                                    and new.count("(") == new.count(")"), "仅支持基础算术、同表引用及常用统计公式。")
                            cell.set("t", "n")
                            et.SubElement(cell, f"{{{ns}}}f").text = new[1:]
                        elif re.fullmatch(r"-?(?:0|[1-9]\d{0,13})(?:\.\d+)?", new):
                            cell.set("t","n")
                            et.SubElement(cell, f"{{{ns}}}v").text = new
                        else:
                            cell.set("t","inlineStr")
                            node = et.SubElement(et.SubElement(cell, f"{{{ns}}}is"), f"{{{ns}}}t")
                            node.set("{http://www.w3.org/XML/1998/namespace}space","preserve")
                            node.text = new
                        dirty = True
                    if dirty:
                        updates[name] = doc
            finally:
                book.close()
        else:
            if ext == ".docx":
                parts = [("段", "word/document.xml", "http://schemas.openxmlformats.org/wordprocessingml/2006/main")]
            else:
                from pptx import Presentation
                pres = Presentation(BytesIO(raw))
                parts = [(f"页{i}段", str(slide.part.partname).lstrip("/"), "http://schemas.openxmlformats.org/drawingml/2006/main")
                         for i, slide in enumerate(pres.slides,1)]
            for prefix, name, ns in parts:
                doc = xml(name)
                for n, para in enumerate(doc.iter(f"{{{ns}}}p"),1):
                    nodes = list(para.iter(f"{{{ns}}}t"))
                    old = "".join(t.text or "" for t in nodes)
                    if not old.strip():
                        continue
                    new = value(prefix+str(n), old)
                    if new is None:
                        continue
                    require(not any(et.QName(x).localname in ("fldChar","instrText","drawing","br","tab","fld")
                                    for x in para.iter() if isinstance(x.tag,str)), "含域、制表或嵌入对象的段落请在 Office 中编辑。")
                    # 将变化限定在差异区间，前后未动文字仍使用原样式。
                    from difflib import SequenceMatcher
                    require(max(len(old),len(new)) < 12000, "单段过长，请拆段后修改。")
                    owners = [i for i,t in enumerate(nodes) for _ in t.text or ""]
                    blocks = [""] * len(nodes)
                    for op,a,b,c,d in SequenceMatcher(None,old,new).get_opcodes():
                        if op=="equal":
                            for j in range(a,b):
                                blocks[owners[j]] += old[j]
                        elif op!="delete":
                            blocks[owners[min(a,len(owners)-1)]] += new[c:d]
                    for t,block in zip(nodes,blocks):
                        t.text = block
                        t.set("{http://www.w3.org/XML/1998/namespace}space","preserve")
                    updates[name] = doc
        if pictures:
            images = [n for n in names if re.match(r"^(word|ppt|xl)/media/",n) and n.lower().endswith((".png",".jpg",".jpeg",".webp"))]
            for n in images[:8]:
                lines.append(f"插图 {n}\n"+ocr(photo(z.read(n))))
            if len(images)>8:
                lines.append("仅识别了前 8 张插图。")
        if changes is None:
            return "\n".join(lines)
        require(seen == set(changes) and updates, "没有匹配的修改，或指定的位置无效。")
        out = BytesIO()
        with ZipFile(out,"w") as target:
            for info in z.infolist():
                name = info.filename
                data = et.tostring(updates[name], encoding="UTF-8", xml_declaration=True, standalone=True) if name in updates else z.read(name)
                target.writestr(info,data)
        return out.getvalue()


def patch(text, request, local):
    import json
    before = dict(row.split("\t",1) for row in text.splitlines() if "\t" in row)
    if local:
        result = {}
        for line in request.splitlines():
            a, sep, b = line.partition("=>")
            a,b = a.strip(),b.strip()
            require(a and sep and b, "每行输入 原文 => 新文字 或 位置 => 新值。")
            if a in before:
                result[a] = b
            else:
                hits = [k for k,v in before.items() if a in v]
                require(hits, "未匹配原文，请核对位置或文字。")
                result.update({k:result.get(k,before[k]).replace(a,b) for k in hits})
    else:
        result = json.loads(request)
    require(isinstance(result,dict) and result and result.keys() <= before.keys(), "请提供有效的位置和值。")
    return result
