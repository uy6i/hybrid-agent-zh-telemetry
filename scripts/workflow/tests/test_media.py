import os
os.environ["PYTHON_DOTENV_DISABLED"]="1"
import tempfile
import unittest
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from starlette.datastructures import FormData
from hybrid_agent.config import Settings
from hybrid_agent.web import Desk
from hybrid_agent.file_input import read_files, FileInputError
from hybrid_agent.media import office, photo, jpeg
from hybrid_agent.local_tools import transform
from PIL import Image,ImageDraw,ImageFont
from docx import Document
from openpyxl import Workbook,load_workbook
from pptx import Presentation
from pptx.util import Cm
from pypdf import PdfWriter,PdfReader


class MediaTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.settings=Settings(execution_mode="mock",checkpoint_db_path=self.root/"test.sqlite",
                               audit_log_path=self.root/"audit.jsonl",require_human_approval=True)
        self.desk=Desk(self.settings,self.root)
        self.addCleanup(lambda:self.desk.close())
        self.pic=self.root/"sample.png"
        Image.new("RGB",(500,100),"blue").save(self.pic)

    def call(self,op,**kw):
        return self.desk.handle(FormData(dict(op=op,**kw)))

    def reload(self):
        self.desk.close()
        self.desk=Desk(self.settings,self.root)

    def test_word_approval(self):
        p=self.root/"a.docx"
        d=Document()
        para=d.add_paragraph()
        para.add_run("示例").bold=True
        para.add_run("甲乙")
        d.add_table(1,1).cell(0,0).text="表格"
        d.save(p)
        raw=p.read_bytes()
        self.assertIn("表格",read_files([str(p)]))
        room=self.call("send",mode="mock",edit=p.name,text="甲乙 => 丙丁")["room"]
        self.reload()
        view=self.desk.detail(room)[0]
        self.assertIn("示例丙丁",view["diff"])
        self.assertEqual(raw,p.read_bytes())
        self.call("approve",room=room,tid=view["id"],version=view["version"])
        self.reload()
        self.assertEqual(Document(p).paragraphs[0].text,"示例丙丁")
        self.assertTrue(Document(p).paragraphs[0].runs[0].bold)
        view=self.desk.detail(room)[0]
        self.call("restore",room=room,tid=view["id"],version=view["version"])
        self.assertEqual(raw,p.read_bytes())

    def test_sheet(self):
        p=self.root/"book.xlsx"
        w=Workbook()
        w.active.append(["数量",3,"=SUM(B1:B2)"])
        w.save(p)
        self.assertIn("S1!A1\t数量",read_files([str(p)]))
        new=office(p.read_bytes(),".xlsx",100000,{"S1!B1":"5","S1!C1":"=SUM(B1:B3)"})
        book=load_workbook(BytesIO(new))
        self.assertEqual(book.active["B1"].value,5)
        self.assertEqual(book.active["C1"].value,"=SUM(B1:B3)")
        with self.assertRaises(FileInputError):
            office(p.read_bytes(),".xlsx",100000,{"S1!C1":'=HYPERLINK("https://example.org")'})

    def test_slide(self):
        p=self.root/"deck.pptx"
        pres=Presentation()
        slide=pres.slides.add_slide(pres.slide_layouts[6])
        slide.shapes.add_textbox(0,0,Cm(5),Cm(1)).text="初稿"
        slide.shapes.add_picture(str(self.pic),0,0)
        pres.save(p)
        new=office(p.read_bytes(),".pptx",1000000,{"页1段1":"定稿"})
        self.assertEqual(Presentation(BytesIO(new)).slides[0].shapes[0].text,"定稿")
        data,_=transform(self.desk,p,new,"移动 1 1 2 3")
        self.assertEqual(Presentation(BytesIO(data)).slides[0].shapes[0].left,Cm(2))
        data,_=transform(self.desk,p,new,"换图 1 2 sample.png")
        self.assertEqual(len(Presentation(BytesIO(data)).slides[0].shapes),2)

    def test_pdf(self):
        p=self.root/"a.pdf"
        w=PdfWriter()
        for i in range(3):
            w.add_blank_page(300,400)
        w.write(p)
        (self.root/"b.pdf").write_bytes(p.read_bytes())
        for cmd,count in [("批注 1 需要核对",3),("合并 b.pdf",6),("提取 2-3",2),("旋转 2 90",3)]:
            data,_=transform(self.desk,p,p.read_bytes(),cmd)
            self.assertEqual(len(PdfReader(BytesIO(data)).pages),count)

    def test_local(self):
        name=self.pic.name
        initial=self.pic.read_bytes()
        res=self.call("local_preview",name=name,cmd="裁剪 0 0 50 50")
        self.assertEqual(initial,self.pic.read_bytes())
        self.call("local_save",ticket=res["ticket"])
        self.assertEqual(photo(self.pic.read_bytes()).size,(50,50))
        self.reload()
        self.call("local_undo",id=self.call("local_log")["items"][0]["id"])
        self.assertEqual(initial,self.pic.read_bytes())
        res=self.call("local_preview",name=name,cmd="缩放 250")
        Image.new("RGB",(80,50)).save(self.pic)
        with self.assertRaises(FileInputError):
            self.call("local_save",ticket=res["ticket"])
        self.call("set_access",access="read")
        with self.assertRaises(FileInputError):
            self.call("local_preview",name=name,cmd="旋转 90")

    def test_move(self):
        (self.root/"a.txt").write_text("test")
        (self.root/"folder").mkdir()
        res=self.call("local_preview",cmd="a.txt => folder/b.txt\nsample.png => folder/a.png")
        self.call("local_save",ticket=res["ticket"])
        self.assertTrue((self.root/"folder/b.txt").exists())
        self.call("local_undo",id=self.call("local_log")["items"][0]["id"])
        self.assertTrue(self.pic.exists())
        for dst in ("../b.txt","a.txt",".env.txt"):
            with self.assertRaises(FileInputError):
                self.call("local_preview",cmd="a.txt => "+dst)

    @unittest.skipUnless(Path("C:/Windows/Fonts/msyh.ttc").exists(),"需要中文字体")
    def test_ocr(self):
        im=Image.new("RGB",(620,125),"white")
        ImageDraw.Draw(im).text((10,15),"中文识别测试 2026",font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",54),fill="black")
        for ext in ("png","jpg","webp","pdf"):
            p=self.root/("scan."+ext)
            im.save(p)
            self.assertIn("中文识别测试",read_files([str(p)]))

    def test_visual(self):
        from hybrid_agent.router import HybridRouter
        from hybrid_agent.vision import analyze
        router=HybridRouter(self.settings)
        resolved=router.pick_model(profile="experiment",tier="T1",forced_model="luna")
        with patch("hybrid_agent.vision.httpx.Client") as mock:
            post=mock.return_value.__enter__.return_value.post
            post.return_value.json.return_value={"choices":[{"message":{"content":'{"answer":"蓝色","summary":"色块","confidence":0.9,"recommended_actions":["核对"]}'}}],"usage":{"prompt_tokens":130,"completion_tokens":50}}
            image=jpeg(photo(self.pic.read_bytes()),200)
            r=analyze("颜色","",[image],resolved,router)
            self.assertEqual(r.tokens_in,130)
            self.assertEqual(post.call_args.kwargs["json"]["messages"][0]["content"][0]["image_url"]["url"],image)
        with self.assertRaises(FileInputError):
            self.call("send",mode="mock",vision="1",text="识别照片",refs=self.pic.name)


    def test_split_and_undo(self):
        p=self.root/"test.pdf"
        w=PdfWriter()
        for i in range(3):
            w.add_blank_page(300,400)
        w.write(p)
        old=p.read_bytes()
        res=self.call("local_preview",name=p.name,cmd="拆分 1;2-3")
        self.call("local_save",ticket=res["ticket"])
        self.assertEqual(len(PdfReader(self.root/"test-2.pdf").pages),2)
        self.assertEqual(old,p.read_bytes())
        self.call("local_undo",id=self.call("local_log")["items"][0]["id"])
        self.assertFalse((self.root/"test-1.pdf").exists())

    def test_layout_and_grant(self):
        p=self.root/"sample.docx"
        d=Document()
        d.add_paragraph("标题")
        d.save(p)
        token=self.call("set_access",access="full",confirm_root=str(self.root))["grant"]
        self.assertTrue(self.call("local_preview",name=p.name,cmd="字号 段1 18",grant=token)["saved"])
        self.assertEqual(Document(p).paragraphs[0].runs[0].font.size.pt,18)
        self.call("set_access",access="review")
        with self.assertRaises(FileInputError):
            self.call("local_preview",name=p.name,cmd="对齐 段1 居中",grant=token)

    def test_vision_route(self):
        from dataclasses import replace
        provider=dict(protocol="openai",url="https://example.invalid/v1",models=[
            dict(id="photo",tier="T1",price_in=0,price_out=0,window=32000,cliff=0)])
        opts=replace(self.settings,execution_mode="hybrid",web_provider=provider,web_key="test")
        with patch.object(self.desk.preferences,"options",return_value=opts),patch("hybrid_agent.vision.httpx.Client") as mock:
            post=mock.return_value.__enter__.return_value.post
            post.return_value.json.return_value={"choices":[{"message":{"content":'{"answer":"蓝色","summary":"色块","confidence":0.9,"recommended_actions":["核对"]}'}}],"usage":{"prompt_tokens":130,"completion_tokens":50}}
            room=self.call("send",mode="hybrid",vision="1",model="photo",text="请告诉我颜色",refs=self.pic.name)["room"]
            self.reload()
            view=self.desk.detail(room)[0]
            self.assertEqual(view["reply"],"蓝色")
            self.assertEqual(view["tokens"],180)
            self.assertEqual(post.call_count,1)
