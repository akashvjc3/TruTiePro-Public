"""Display-only formatting; never changes inputs, claims, or verdicts."""
import json
import re
import hashlib

MONEY_FIELDS = frozenset(('amount_minor','source_amount_minor','target_amount_minor','expected_target_minor','delta_minor','tolerance_minor','source_minor','target_minor'))

def money(value, currency):
    if type(value) is not int or currency not in ('USD','EUR'):
        return str(value)
    whole, cents = divmod(abs(value), 100)
    return f'{currency} {"-" if value < 0 else ""}{whole:,}.{cents:02d}'

def display_field_rows(row):
    """Add display columns only when the engine establishes a currency."""
    computed = row.get('check',{}).get('computed') or {}
    currency = computed.get('currency')
    out=[]
    for field in row['fields']:
        item=dict(field)
        for name in ('submitted','computed'):
            label=item[name]
            if field['field'] in MONEY_FIELDS and currency in ('USD','EUR'):
                try: value=json.loads(label)
                except (ValueError,TypeError): pass
                else:
                    # A submitted currency can differ; don't silently relabel it.
                    cur=currency if name=='computed' else row.get('claim',{}).get('currency')
                    if type(value) is int and cur in ('USD','EUR'):
                        label=f'{money(value,cur)} ({value} minor)'
            item[name]=label
        out.append(item)
    return out

def inventory_display(rows):
    return [{**r,'source_amount':money(r['source_minor'],r['currency']),
             'target_amount':money(r['target_minor'],r['currency'])} for r in rows]

def report_stem(report):
    tag={'Rules-only observations':'rules-only','Paste structured response':'pasted','Saved AI demo JSON':'ai-replay'}[report['source']]
    def slug(s): return re.sub(r'[^A-Za-z0-9_-]+','-',str(s)).strip('-_')[:48] or 'case'
    # Digest differentiates separate reports even for the same case and verdict.
    digest=hashlib.sha256(json.dumps(report,sort_keys=True,ensure_ascii=False,allow_nan=False).encode('utf-8')).hexdigest()[:12]
    return f'trutiepro-{slug(report["case_id"])}-{tag}-{slug(report["trace"]["status"])}-{digest}'

# Static styles only: never interpolate user-provided strings into HTML or CSS.
STYLE = '''<style>
[data-testid="stMetric"] {border:1px solid #D5E1E8;border-radius:12px;padding:16px;}
[data-testid="stSidebar"] {border-right:1px solid #D5E1E8;}
[data-testid="stSidebar"] h1 {font-size:1.55rem;letter-spacing:-.035em;}
.block-container {padding-top:2.25rem;max-width:1500px;}
.tt-hero {padding:25px 30px;background:#163749;color:#F8FAFC;border-radius:16px;margin:0 0 22px;}
.tt-hero strong {color:#9EE7DF;font-size:.83rem;letter-spacing:.12em;text-transform:uppercase;}
.tt-hero h2 {color:#F8FAFC;margin:.3rem 0 .6rem;font-size:1.85rem;}
.tt-hero p {color:#D9E7EE;margin:0;line-height:1.6;}
</style>'''
HERO = '''<div class="tt-hero"><strong>TruTie Pro / Evidence verification</strong><h2>Every Explanation Backed by Evidence</h2><p>Compare supplied financial records, validate structured claims and inspect the evidence behind each verification decision.</p></div>'''
