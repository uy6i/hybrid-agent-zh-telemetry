"""本地媒体工具及可撤销的批量整理。所有路径由用户明确指定。"""
import json
import os
import secrets
import time
import uuid
from pathlib import Path
from io import BytesIO

from .file_input import _read_bytes, _validate, IMAGES, FileInputError
from .projects import project_path
from .edits import digest, write_change, restore_pair
from .media import require, photo, jpeg


def transform(desk, path, raw, cmd):
    out = BytesIO()
    ext = path.suffix.lower()
    op, _, arg = cmd.strip().partition(" ")
    arg = arg.strip()
    before = after = ""
    if ext in IMAGES:
        im = photo(raw)
        before = jpeg(im.copy(), 320)
        w,h = im.size
        quality = 92
        if op == "缩放":
            width = int(arg)
            height = max(1, round(h*width/w))
            require(0 < width <= 8192 and height <= 8192 and width*height<=32000000, "尺寸超出限制。")
            im = im.resize((width,height), 1)
        elif op == "裁剪":
            a,b,c,d = map(int,arg.split())
            require(0<=a<c<=w and 0<=b<d<=h, "请输入左、上、右、下四个有效像素坐标。")
            im = im.crop((a,b,c,d))
        elif op == "旋转":
            require(arg in ("90","180","270"), "请选择顺时针 90、180 或 270 度。")
            im = im.rotate(-int(arg), expand=True)
        elif op == "压缩":
            quality = int(arg)
            require(1<=quality<=100, "质量应为 1 至 100。")
        else:
            raise FileInputError("支持缩放、旋转、压缩、裁剪。")
        fmt = {".png":"PNG",".jpg":"JPEG",".jpeg":"JPEG",".webp":"WEBP"}[ext]
        if fmt=="JPEG":
            im = im.convert("RGB")
        if fmt=="PNG" and op=="压缩":
            im = im.convert("RGBA").quantize(colors=max(2,round(quality*2.56)))
        im.info.clear()
        im.save(out,format=fmt,quality=quality,optimize=True)
        after = jpeg(photo(out.getvalue()),320)
        summary = f"{w} × {h} → {im.width} × {im.height}，重新编码并清除元数据"
    elif ext==".pdf":
        from pypdf import PdfReader, PdfWriter
        from pypdf.annotations import Text
        src = PdfReader(BytesIO(raw))
        require(not src.is_encrypted and 0<len(src.pages)<=300, "不支持加密或超过 300 页的 PDF。")
        writer = PdfWriter()
        if op=="提取":
            nums=[]
            for token in arg.split(","):
                a,sep,b=token.partition("-")
                start,end=int(a),int(b if sep else a)
                require(1<=start<=end<=len(src.pages) and len(nums)+end-start<300,"请核对页码。")
                nums.extend(range(start-1,end))
            for i in nums:
                writer.add_page(src.pages[i])
        else:
            require(op in ("批注","合并","旋转"), "支持批注、合并、提取和旋转。")
            writer.clone_document_from_reader(src)
            if op=="合并":
                other = project_path(desk.root,arg)
                require(other!=path and other.suffix.lower()==".pdf", "请选择另一份项目 PDF。")
                extra = PdfReader(BytesIO(_read_bytes(other,desk.settings.max_file_bytes)))
                require(not extra.is_encrypted and len(extra.pages)+len(src.pages)<=300,"合并后页数超限或文件加密。")
                writer.append(extra)
            else:
                page, value = arg.split(" ",1)
                page=int(page)-1
                require(0<=page<len(src.pages),"请核对页码。")
                if op=="批注":
                    writer.add_annotation(page,Text(rect=(30,30,55,55),text=value,open=True))
                else:
                    require(value in ("90","180","270"), "旋转角度应为 90、180 或 270。")
                    writer.pages[page].rotate(int(value))
        writer.write(out)
        summary=f"{len(src.pages)} 页 → {len(PdfReader(BytesIO(out.getvalue())).pages)} 页，重写 PDF 会影响签名及交互表单"
    elif ext==".docx":
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt
        from docx.text.paragraph import Paragraph
        from docx.oxml.ns import qn
        from .media import office
        office(raw,ext,desk.settings.max_file_bytes)
        doc=Document(BytesIO(raw))
        paras=[Paragraph(p,doc) for p in doc.element.iter(qn("w:p"))]
        scope,_,value=arg.partition(" ")
        require(scope=="全文" or (scope.startswith("段") and 1<=int(scope[1:])<=len(paras)),"选择全文或具体段落编号。")
        targets=paras if scope=="全文" else [paras[int(scope[1:])-1]]
        align={"居中":WD_ALIGN_PARAGRAPH.CENTER,"左对齐":WD_ALIGN_PARAGRAPH.LEFT,
               "右对齐":WD_ALIGN_PARAGRAPH.RIGHT,"两端对齐":WD_ALIGN_PARAGRAPH.JUSTIFY}
        for para in targets:
            if op=="对齐" and value in align:
                para.alignment=align[value]
            elif op=="行距" and 0.5<=float(value)<=5:
                para.paragraph_format.line_spacing=float(value)
            elif op=="字号" and 6<=float(value)<=96:
                for run in para.runs:
                    run.font.size=Pt(float(value))
            else:
                raise FileInputError("支持对齐、行距和字号，请核对参数。")
        doc.save(out)
        Document(BytesIO(out.getvalue()))
        summary=f"排版范围共 {len(targets)} 段，{cmd}"
    elif ext==".pptx":
        from pptx import Presentation
        from pptx.util import Cm
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        from .media import office
        office(raw,ext,desk.settings.max_file_bytes)
        pres = Presentation(BytesIO(raw))
        slide,shape,args=arg.split(" ",2)
        require(1<=int(slide)<=len(pres.slides),"页码无效。")
        s=pres.slides[int(slide)-1]
        require(1<=int(shape)<=len(s.shapes),"形状序号无效。")
        obj=s.shapes[int(shape)-1]
        summary=f"第 {slide} 页 · {obj.name}"
        if op=="移动":
            x,y=map(float,args.split())
            require(0<=Cm(x)<pres.slide_width and 0<=Cm(y)<pres.slide_height, "坐标超出页面。")
            obj.left,obj.top=Cm(x),Cm(y)
        elif op=="换图":
            require(obj.shape_type==MSO_SHAPE_TYPE.PICTURE, "该形状不是图片。")
            source=project_path(desk.root,args)
            require(source.suffix.lower() in IMAGES,"请选择项目图片。")
            img=photo(_read_bytes(source,desk.settings.max_file_bytes))
            stream=BytesIO()
            img.save(stream,"PNG")
            _,rid=s.part.get_or_add_image_part(stream)
            from pptx.oxml.ns import qn
            obj._element.blipFill.blip.set(qn("r:embed"),rid)
            after=jpeg(img,320)
        else:
            raise FileInputError("支持移动或换图。")
        pres.save(out)
    else:
        raise FileInputError("不支持该操作。")
    data=out.getvalue()
    require(data!=raw and 0<len(data)<=desk.settings.max_file_bytes,"无变化或结果超出文件大小上限。")
    return data,dict(summary=f"{summary}\n{len(raw):,} → {len(data):,} 字节",before=before,after=after)


def destination(desk,name):
    p=Path(name)
    require(p.name and not p.name.startswith(".") and p.as_posix()==name and not p.anchor
            and "\\" not in name and ":" not in name and ".." not in p.parts,"仅允许当前分区内的相对路径。")
    path=project_path(desk.root,p.parent.as_posix(),folder=True)/p.name
    _validate(path)
    require(not os.path.lexists(path),"目标文件已存在，已停止。")
    return path


def check_moves(desk,pairs):
    require(1<=len(pairs)<=50,"每批可整理 1 至 50 份文件。")
    plan=[]
    for src,dst,sha in pairs:
        a=project_path(desk.root,src)
        b=destination(desk,dst)
        require(a.suffix.lower()==b.suffix.lower() and all(a!=x and b!=y for x,y,_ in plan),
                "请保留扩展名，避免重复路径。")
        current=digest(_read_bytes(a,desk.settings.max_file_bytes))
        require(not sha or sha==current,"文件已变化，已停止整理。")
        plan.append((a,b,current))
    return plan


def move_exclusive(src,dst):
    if os.name=="nt":
        os.rename(src,dst)
    else:
        os.link(src,dst)
        try:
            src.unlink()
        except OSError:
            dst.unlink()
            raise


def moves(desk,pairs):
    done=[]
    try:
        for src,dst,sha in check_moves(desk,pairs):
            require(digest(_read_bytes(project_path(desk.root,src.relative_to(desk.root).as_posix()),
                                       desk.settings.max_file_bytes))==sha,"整理期间文件发生变化。")
            move_exclusive(src,dst)
            done.append((src,dst))
    except Exception:
        for src,dst in reversed(done):
            move_exclusive(dst,src)
        raise


def handle(desk, form):
    db=desk.db
    db.execute("CREATE TABLE IF NOT EXISTS local_actions(id TEXT PRIMARY KEY,title TEXT,details TEXT,undone INTEGER DEFAULT 0)")
    op=form["op"]
    if op=="local_log":
        return dict(items=[dict(row) for row in db.execute("SELECT id,title,undone FROM local_actions ORDER BY rowid DESC LIMIT 100")])
    desk.access.writable()
    if op=="local_undo":
        row=db.execute("SELECT * FROM local_actions WHERE id=? AND undone=0",(form["id"],)).fetchone()
        require(row,"没有可撤销的操作。")
        state=json.loads(row["details"])
        if "outputs" in state:
            plan=[]
            for name,sha in state["outputs"]:
                p=project_path(desk.root,name)
                require(digest(_read_bytes(p,desk.settings.max_file_bytes))==sha,"拆分文件已变化，不能撤销。")
                plan.append((p,p.with_name("."+uuid.uuid4().hex+".undo")))
            done=[]
            try:
                for src,dst in plan:
                    move_exclusive(src,dst)
                    done.append((src,dst))
            except Exception:
                for src,dst in reversed(done):
                    move_exclusive(dst,src)
                raise
            for _,temp in done:
                temp.unlink()
        elif "pairs" in state:
            moves(desk,[(b,a,h) for a,b,h in state["pairs"]])
        else:
            project_path(desk.root,state["name"])
            _,raw,data=restore_pair(desk.settings,desk.audit,state,root=desk.root)
            write_change(desk.settings,desk.audit,state,raw,data,True,root=desk.root)
        with db:
            db.execute("UPDATE local_actions SET undone=1 WHERE id=?",(row["id"],))
        return {}
    if op=="local_preview":
        if form.get("grant"):
            require(desk.access.granted(form["grant"]),"完全访问已失效。")
        cmd=form["cmd"].strip()
        require(0<len(cmd)<=5000,"请填写操作要求。")
        name=form.get("name","")
        tid="edit-"+uuid.uuid4().hex[:16]
        if not name:
            pairs=[]
            for line in cmd.splitlines():
                a,sep,b=line.partition("=>")
                require(sep,"每行填写 原路径 => 新路径。")
                pairs.append((a.strip(),b.strip(),None))
            plan=check_moves(desk,pairs)
            state={"pairs":[(a,b,h) for (a,b,_),(_,_,h) in zip(pairs,plan)]}
            raw=data=None
            info=dict(summary=cmd)
            title=f"整理 {len(pairs)} 个文件 · {pairs[0][0]}"
        else:
            path=project_path(desk.root,name)
            raw=_read_bytes(path,desk.settings.max_file_bytes)
            if cmd.startswith("拆分 ") and path.suffix.lower()==".pdf":
                groups=cmd[3:].split(";")
                require(1<=len(groups)<=20,"每次最多拆成 20 份。")
                data=[]
                outputs=[]
                total=0
                for i,group in enumerate(groups,1):
                    target=path.with_name(f"{path.stem}-{i}.pdf").relative_to(desk.root).as_posix()
                    destination(desk,target)
                    part,_=transform(desk,path,raw,"提取 "+group.strip())
                    total+=len(part)
                    require(total<=desk.settings.max_file_bytes*2,"拆分合计大小超限。")
                    data.append(part)
                    outputs.append((target,digest(part)))
                state=dict(name=name,outputs=outputs)
                info=dict(summary="保留原文件，新建以下文件\n"+"\n".join(x[0] for x in outputs))
            else:
                data,info=transform(desk,path,raw,cmd)
                state=dict(thread_id=tid,run_id=tid,name=name,edit=dict(path=str(path),sha=digest(raw)))
            title=name+" · "+cmd
        key=secrets.token_urlsafe(24)
        desk.local_preview=(key,time.monotonic(),tid,title,state,raw,data)
        if not form.get("grant"):
            return dict(ticket=key,title=title,**info)
        require(desk.access.granted(form["grant"]),"完全访问已失效。")
    else:
        key=form.get("ticket","")
    pending=getattr(desk,"local_preview",None)
    require(pending and pending[0]==key and time.monotonic()-pending[1]<600,"预览已失效，请重新操作。")
    desk.local_preview=None
    _,_,tid,title,state,raw,data=pending
    if "outputs" in state:
        require(raw==_read_bytes(project_path(desk.root,state["name"]),desk.settings.max_file_bytes),"原文件已变化。")
        created=[]
        try:
            for (name,sha),part in zip(state["outputs"],data):
                path=destination(desk,name)
                with path.open("xb") as stream:
                    created.append((path,sha))
                    stream.write(part)
                    stream.flush()
                    os.fsync(stream.fileno())
        except Exception:
            for path,sha in created:
                if digest(_read_bytes(path,desk.settings.max_file_bytes))==sha:
                    path.unlink()
            raise
    elif "pairs" in state:
        moves(desk,state["pairs"])
    else:
        project_path(desk.root,state["name"])
        desk.access.save(state,raw,data,automatic=op=="local_preview")
    with db:
        db.execute("INSERT INTO local_actions(id,title,details) VALUES(?,?,?)",(tid,title,json.dumps(state)))
    return dict(saved=True)
