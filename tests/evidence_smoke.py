from pathlib import Path
from evidence import inspect_uploads,extract,compare
from pypdf import PdfWriter
import io
ref="RE123456"
row=dict(customer_id=3,amount=100000,term_months=12,approved_amount=90000)
customer={"name":"测试客户","materials":[dict(case_id=case,sha256=sha) for case,sha in [(ref,'a'),(ref,'a'),('RE654321','b')]]}
calls=[]
def tools(path):raise AssertionError(path)
def attachment(uid,f):
    calls.append(uid)
    return Path("v3/tests/example.png").read_bytes()
tools.attachment=attachment
facts=inspect_uploads(tools,row,customer,ref)
assert calls==[3] and facts['识别页数']==1 and '重复' in str(facts["材料疑点"])
print(facts)
pdf=PdfWriter()
pdf.add_blank_page(width=500,height=500)
raw=io.BytesIO()
pdf.write(raw)
assert list(extract(raw.getvalue()))==[(1,'')]
text="""借款人：测试客户
合同金额：9万元
申请期限：2年
2026-01-01,A1,101.01,0
2026-01-02,A2,0,10.22
2026-01-02,A2,0,10.22
2026-01-02,A3,50,90
"""
v=compare([("附件1",text)],row,customer)
assert v["流水净额"]=="90.79" and len(v["材料疑点"])==3 and '申请期限' in str(v)
print("Field reconciliation, duplicate and invalid cash flow, image OCR, empty PDF, cross-case filtering OK")
