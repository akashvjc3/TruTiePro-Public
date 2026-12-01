"""Bounded local ingestion for a user-declared reconciliation case and plan."""
import csv
import io
import json
import re
import hashlib
from trutiepro.claim_validation import parse_json
from trutiepro.verification_step4e import Step4DRegistry, validate_plan

FIELDS = ('id','reference','amount_minor','currency','date','account')
MAX_BYTES = 1024 * 1024
MAX_ROWS = 100
MAX_INT = 10**15


def need(condition, message):
    if not condition:
        raise ValueError(message)


def decode(data):
    need(isinstance(data, bytes) and 0 < len(data) <= MAX_BYTES, 'Each input must contain 1 byte to 1 MiB.')
    return data.decode('utf-8-sig')


def json_input(data):
    return parse_json(decode(data))


def csv_rows(data, mapping=None):
    mapping = dict(zip(FIELDS,FIELDS)) if mapping is None else mapping
    need(isinstance(mapping,dict) and set(mapping)==set(FIELDS), 'Map all six canonical fields.')
    need(all(isinstance(v,str) and v for v in mapping.values()) and len(set(mapping.values()))==len(FIELDS), 'Column mapping must be unique and nonempty.')
    reader=csv.reader(io.StringIO(decode(data),newline=''),strict=True)
    header=next(reader, None)
    need(header and all(header) and len(header)==len(set(header)), 'CSV needs unique, nonempty column headers.')
    need(set(mapping.values())<=set(header), 'Mapped CSV column is missing.')
    indexes={k:header.index(v) for k,v in mapping.items()}
    rows=[]
    for row in reader:
        need(len(rows)<MAX_ROWS, 'Maximum 100 rows per side.')
        need(len(row)==len(header), 'CSV row width differs from header.')
        record={k:row[i] for k,i in indexes.items()}
        money=record['amount_minor']
        need(re.fullmatch(r'[+-]?[0-9]{1,16}',money) is not None, 'amount_minor must be a signed integer, not decimal currency units.')
        record['amount_minor']=int(money)
        rows.append(record)
    return rows


def check_bounds(obj, depth=0):
    need(depth<=12,'Input nesting exceeds 12 levels.')
    if isinstance(obj,dict):
        need(len(obj)<=100,'Too many object fields.')
        for k,v in obj.items():
            need(isinstance(k,str) and len(k)<=128,'Invalid field name.')
            check_bounds(v,depth+1)
    elif isinstance(obj,list):
        need(len(obj)<=MAX_ROWS,'Maximum 100 entries per input list.')
        for v in obj: check_bounds(v,depth+1)
    elif isinstance(obj,str):
        need(len(obj)<=128 and not any(ord(c)<32 or ord(c)==127 or 0xD800<=ord(c)<=0xDFFF for c in obj),'Text fields must be at most 128 characters without control characters.')
    elif type(obj) is int:
        need(abs(obj)<=MAX_INT,'Integer exceeds application magnitude limit (10^15).')
    else:
        need(obj is None or type(obj) is bool,'Only integer numbers, booleans, strings and null are supported.')


def validate_bundle(bundle):
    need(isinstance(bundle,dict) and set(bundle)=={'case','assessment_plan'},'Expected case and assessment_plan only.')
    check_bounds(bundle)
    case,plan=bundle['case'],bundle['assessment_plan']
    try:
        reg=Step4DRegistry(case)
        validate_plan(reg,plan)
    except (TypeError,KeyError,AttributeError,ValueError) as exc:
        if isinstance(exc,ValueError): raise
        raise ValueError('Malformed evidence or assessment plan fields.') from exc
    return case,plan


def from_json(data):
    return validate_bundle(json_input(data))


def from_csv(source,target,metadata,source_mapping=None,target_mapping=None):
    obj=json_input(metadata)
    need(isinstance(obj,dict) and set(obj)=={'case','assessment_plan'} and isinstance(obj['case'],dict),'Metadata needs case and assessment_plan objects.')
    need(not {'source','target'}.intersection(obj['case']),'CSV metadata must omit source and target; no silent record replacement.')
    case={**obj['case'],'source':csv_rows(source,source_mapping),'target':csv_rows(target,target_mapping)}
    return validate_bundle({'case':case,'assessment_plan':obj['assessment_plan']})


def export_csv(rows):
    output=io.StringIO(newline='')
    writer=csv.DictWriter(output,fieldnames=FIELDS,lineterminator='\n')
    writer.writeheader(); writer.writerows(rows)
    return output.getvalue()


def bundle_id(case,plan):
    return hashlib.sha256(json.dumps({'case':case,'assessment_plan':plan},sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')).hexdigest()
