"""Compare labelled, authorized evidence. OCR text stays within this call."""
import io,re
from datetime import date
from decimal import Decimal
from PIL import Image

def extract(raw):
    from documents import recognize
    if len(raw)>5*1024*1024:raise ValueError("附件过大")
    if raw.startswith(b'%PDF-'):
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(raw))
        if reader.is_encrypted or len(reader.pages)>8:raise ValueError("请人工查看加密或长文档")
        for i,page in enumerate(reader.pages,1):
            text=page.extract_text() or ''
            if not text.strip():
                if len(page.images)>2:raise ValueError("复杂扫描件")
                text='\n'.join(line['text'] for pic in page.images for line in recognize(pic.image))
            yield i,text[:40000]
    else:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format not in ('JPEG','PNG'):raise ValueError("格式不支持")
            yield 1,'\n'.join(x['text'] for x in recognize(image))

def compare(pages,row,customer):
    flags=[]
    seen=set()
    inflow=outflow=Decimal(0)
    checked=0
    for origin,text in pages:
        tag=origin+' '
        for label,value in re.findall(r'(申请金额|借款金额|合同金额|申请期限|借款期限|合同期限)\s*[:：=]?\s*[￥¥]?\s*([0-9][0-9,]*(?:\.[0-9]+)?\s*(?:万元|元|年|月|期)?)',text):
            number=Decimal(re.match(r'[\d.]+',value.replace(',',''))[0])
            field='amount' if '金额' in label else 'term_months'
            expected=row.get(('approved_amount' if field=='amount' else 'approved_term')) if label.startswith('合同') else None
            expected=expected or row[field]
            if '万元' in value:number*=10000
            if '年' in value:number*=12
            checked+=1
            if number!=Decimal(str(expected)):flags.append(tag+label+'与系统不符')
        for name in re.findall(r'(?:借款人|申请人|户名)[:：]\s*([\u4e00-\u9fa5·]{2,24})',text):
            if customer.get('name'):
                checked+=1
                if customer['name']!=name:flags.append(tag+'姓名不一致')
        for day,serial,inc,out in re.findall(r'(?m)^\s*(\d{4}-\d\d-\d\d)[,，|\t ]+([A-Za-z0-9_-]{1,40})[,，|\t ]+(-?\d{1,13}(?:\.\d{1,2})?)[,，|\t ]+(-?\d{1,13}(?:\.\d{1,2})?)\s*$',text):
            if serial in seen:
                flags.append(tag+'流水号重复，重复行已排除')
                continue
            try:date.fromisoformat(day)
            except ValueError:
                flags.append(tag+'流水日期无效')
                continue
            a,b=Decimal(inc),Decimal(out)
            if min(a,b)<0 or bool(a)==bool(b):
                flags.append(tag+'收支方向异常，已排除')
                continue
            seen.add(serial);inflow+=a;outflow+=b
    result={'核对字段数':checked,'有效流水行数':len(seen),'材料疑点':list(dict.fromkeys(flags))[:16]}
    if seen:result.update({'流水收入合计':str(inflow),'流水支出合计':str(outflow),'流水净额':str(inflow-outflow)})
    return result

def inspect_uploads(get,row,customer,ref):
    files=customer['materials']
    related=[f for f in files if f.get('case_id')==ref]
    pages=[];warnings=[];digests=set()
    if not related:warnings.append('未发现本申请关联附件')
    if len(related)>4:warnings.append('仅处理最近四份，余件待人工核实')
    for index,item in enumerate(related[:4],1):
        source='附件'+str(index)
        if item['sha256'] in digests:
            warnings.append(source+'与其他附件重复');continue
        digests.add(item['sha256'])
        try:
            raw=get.attachment(row['customer_id'],item)
            for page,text in extract(raw):
                if text.strip():pages.append((source+'第'+str(page)+'页',text))
                else:warnings.append(source+'无可识别内容')
        except Exception as exc:
            from fastapi import HTTPException
            if isinstance(exc,HTTPException) and exc.status_code in (401,403):raise
            warnings.append(source+'读取或解析失败，待人工核实')
    result=compare(pages,row,customer)
    if pages and not result['核对字段数'] and not result['有效流水行数']:warnings.append('未提取可比对字段')
    result['材料疑点']=warnings+result['材料疑点']
    result.update({'客户档案附件数':len(files),'本申请附件数':len(related),'识别页数':len(pages),
                   '核查提示':'仅核对可识别字段，原件真伪和缺件状态需人工核实'})
    return result
