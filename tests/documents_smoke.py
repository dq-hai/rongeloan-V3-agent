from documents import blocks,document
from knowledge import Knowledge,ROOT
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
from docx import Document
from openpyxl import Workbook

with TemporaryDirectory(dir=ROOT/".local") as tmp:
    d=Path(tmp)
    book=Workbook()
    book.active.append(["项目","说明"])
    book.active.append(["流水","补件"])
    book.save(d/"t.xlsx")
    assert "说明=补件" in next(blocks(d/"t.xlsx"))[1]
    doc=Document()
    doc.add_paragraph("营业执照")
    doc.add_table(rows=1,cols=2).cell(0,0).text="表格"
    doc.save(d/"t.docx")
    assert "表格" in list(blocks(d/"t.docx"))[1][1]
    image=ROOT/"v3/tests/example.png"
    assert "370000" in next(blocks(image))[1]
    Image.open(image).convert("RGB").save(d/"scan.pdf","PDF",quality=98)
    assert "370000" in next(blocks(d/"scan.pdf"))[1]
    assert list(blocks(ROOT/"v3/knowledge/handbook.json"))[0][0]==1
    text=d/"policy.md"
    text.write_text("申请材料审核。"*130,"utf8")
    doc=document(text,code="DOC",title="核对",version="1",scope="employee")
    assert len(doc["chunks"])>1 and max(map(lambda c:len(c["text"]),doc["chunks"]))<=400
    db=Knowledge(d/"index")
    db.index([doc])
    text.write_text("只有修订版","utf8")
    updated=document(text,code="DOC",title="核对",version="2",scope="employee")
    assert db.index([updated])["removed"]>0
    rows=db.scroll(None)
    assert len(rows)==1 and rows[0].payload["version"]=="2"
    assert db.index([updated])["unchanged"]==1
    assert db.index([{**updated,"published":False}])["removed"]==1
    assert db.scroll(None)==[]
    db.close()
    print("DOCX, spreadsheet, JSON, PNG, scanned PDF OCR, Markdown, update, retirement OK")
