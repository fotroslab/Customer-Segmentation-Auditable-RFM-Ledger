"""Acceptance tests. Tiny synthetic records in this file exercise edge cases only."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.rfm_engine import (  
    SchemaValidationError, assign_segment, load_rules, run_rfm_pipeline,
    sanitize_excel_text, score_frequency, score_monetary, score_recency,
)
from src.generate_reports_and_visuals import safe_csv  

RULES=load_rules()
BASE=ROOT/'data/processed/transactions_baseline_2011_11.csv'
BATCH=ROOT/'data/processed/transactions_batch_2011_12.csv'
FULL=ROOT/'data/processed/transactions_full_2010_2011.csv'


def transaction(tid="T1", customer="K1", day="2024-01-01", amount="10.00", currency="GBP", ret=False, **extra):
    return {"transaction_id":tid,"customer_key":customer,"purchase_date":day,"net_amount":amount,"currency":currency,"return_flag":ret,**extra}


def frame(*rows):
    return pd.DataFrame(list(rows),columns=None)


def run(*rows):
    return run_rfm_pipeline(frame(*rows),"2024-01-15")


@pytest.mark.parametrize("days,expected",[(0,5),(14,5),(15,4),(30,4),(31,3),(90,3),(91,2),(180,2),(181,1),(999,1)])
def test_recency_boundaries(days,expected):
    assert score_recency(days,RULES)==expected


@pytest.mark.parametrize("n,expected",[(0,0),(1,1),(2,2),(3,3),(4,4),(7,4),(8,5),(500,5)])
def test_frequency_boundaries(n,expected):
    assert score_frequency(n,RULES)==expected


@pytest.mark.parametrize("money,expected",[(-1,1),(0,1),(249.99,1),(250,2),(499.99,2),(500,3),(999.99,3),(1000,4),(1999.99,4),(2000,5)])
def test_monetary_boundaries(money,expected):
    assert score_monetary(money,RULES)==expected


@pytest.mark.parametrize("freq,net,r,f,m,code",[
    (0,-3,5,5,5,"SEG-08"),(1,0,5,5,5,"SEG-07"),(1,-1,5,5,5,"SEG-07"),
    (8,3000,5,5,5,"SEG-01"),(3,500,3,3,3,"SEG-02"),(1,10,4,1,1,"SEG-03"),
    (4,10,2,4,1,"SEG-04"),(1,1000,1,1,4,"SEG-04"),
    (1,10,3,1,1,"SEG-05"),(1,10,2,1,1,"SEG-06"),
])
def test_segment_waterfall(freq,net,r,f,m,code):
    assert assign_segment(freq,net,r,f,m,RULES)[0]==code


def test_ties_are_deterministic_and_not_rank_split():
    r=run(transaction("T1","A",amount="250.00"),transaction("T2","B",amount="250.00"))
    cols=["recency_days","valid_purchase_count","net_monetary","r_score","f_score","m_score","segment_code"]
    a,b=r.customer_features.set_index("customer_key").loc[["A","B"],cols].to_numpy()
    assert list(a)==list(b)
    assert a[-1]=="SEG-03"


def test_penny_exact_returns_and_eligible_return_only_and_zero_only():
    r=run(transaction("a","A",amount="0.10"),transaction("b","A",amount="0.20"),
          transaction("c","A",amount="-0.30",ret=True), transaction("d","B",amount="-7.50",ret=True),
          transaction("e","C",amount="0.00"), transaction("f","D",amount="0.00",txn_type="NON_MERCH_ONLY"))
    c=r.customer_features.set_index("customer_key")
    assert c.loc["A","gross_monetary"]==0.30
    assert c.loc["A","return_monetary"]==-0.30
    assert c.loc["A","net_monetary"]==0.00
    assert c.loc["A","valid_purchase_count"]==2 and c.loc["A","return_txn_count"]==1
    assert c.loc["A","segment_code"]=="SEG-07"
    assert c.loc["B","segment_code"]=="SEG-08" and c.loc["B","net_monetary"]==-7.50
    assert pd.isna(c.loc["B","recency_days"]) and c.loc["B","rfm_code"]=="000"
    assert c.loc["C","segment_code"]==c.loc["D","segment_code"]=="SEG-08"
    assert r.reconciliation.status.eq("PASS").all()


def test_exact_duplicate_retains_one_and_quarantines_extra():
    first=transaction("D1",amount="10.00")
    second=transaction("D1",amount="10.0")
    r=run(first,second)
    assert len(r.eligible_transactions)==1
    assert r.exceptions.exception_reason.tolist()==["EXACT_DUPLICATE_TXN"]
    assert r.customer_features.iloc[0].net_monetary==10
    assert r.reconciliation.status.eq("PASS").all()


def test_conflicting_duplicates_quarantine_all_even_if_one_future():
    r=run(transaction("D1",amount="10.00"),transaction("D1",day="2024-02-01",amount="15.00"),transaction("D1",amount="10.00"))
    assert len(r.eligible_transactions)==0
    assert r.exceptions.exception_reason.tolist()==["CONFLICTING_DUPLICATE_TXN"]*3
    assert r.customer_features.empty and r.reconciliation.status.eq("PASS").all()


def test_extra_column_disagreement_makes_duplicate_conflicting():
    r=run(transaction("D1",country="France"),transaction("D1",country="Germany"))
    assert set(r.exceptions.exception_reason)=={"CONFLICTING_DUPLICATE_TXN"}
    assert len(r.exceptions)==2


def test_missing_and_invalid_fields_are_quarantined_with_primary_reason():
    data=[transaction("",customer="A"),transaction("x",customer=""),transaction("y",day="2024-02-30"),
          transaction("z",day="2024/01/01"),transaction("f",day="2024-01-16"),transaction("m",amount=""),
          transaction("v",amount="12.345"),transaction("i",amount="NaN"),transaction("e",amount="1e2"),
          transaction("n",currency=""),transaction("r",ret="unknown"),transaction("s",amount="-1",ret=False),
          transaction("t",amount="1",ret=True),transaction("q",amount="0",txn_type="BAD_DEBT_ADJUSTMENT")]
    r=run(*data)
    reasons=r.exceptions.set_index("transaction_id").exception_reason
    assert reasons.loc[""]=="MISSING_TRANSACTION_ID"
    assert reasons.loc["x"]=="MISSING_CUSTOMER_KEY"
    assert reasons.loc["y"]==reasons.loc["z"]=="INVALID_OR_MISSING_DATE"
    assert reasons.loc["f"]=="FUTURE_DATED_TXN"
    assert all(reasons.loc[x]=="INVALID_OR_MISSING_NET_AMOUNT" for x in ("m","v","i","e"))
    assert reasons.loc["n"]=="MISSING_CURRENCY" and reasons.loc["r"]=="INVALID_RETURN_FLAG"
    assert reasons.loc["s"]==reasons.loc["t"]=="SIGN_FLAG_MISMATCH"
    assert reasons.loc["q"]=="ZERO_OR_NON_MERCH_AMOUNT"
    assert "12.345" in r.exceptions.raw_net_amount.tolist()
    assert r.customer_features.empty  
    assert r.reconciliation.status.eq("PASS").all()


def test_asof_is_inclusive_and_missing_asof_is_not_defaulted():
    r=run(transaction("today",day="2024-01-15"),transaction("future",day="2024-01-16"))
    assert r.customer_features.iloc[0].recency_days==0
    assert r.exceptions.iloc[0].exception_reason=="FUTURE_DATED_TXN"
    with pytest.raises(ValueError): run_rfm_pipeline(frame(transaction()),"")
    with pytest.raises(ValueError): run_rfm_pipeline(frame(transaction()),"2024-02-30")


def test_no_currency_mixing_and_missing_currency_visible():
    r=run(transaction("a",amount="10.00"),transaction("b",amount="100.00",currency="USD"),transaction("c",amount="200.00",currency=""))
    assert r.customer_features.iloc[0].net_monetary==10.00
    assert set(r.exceptions.exception_reason)=={"CURRENCY_MISMATCH","MISSING_CURRENCY"}
    currencies=r.currency_isolation_summary.set_index("currency")
    assert currencies.loc["GBP","eligible_net_sum"]==10
    assert currencies.loc["USD","quarantined_net_sum"]==100
    assert currencies.loc["<MISSING>","quarantined_net_sum"]==200
    assert r.reconciliation.status.eq("PASS").all()
    with pytest.raises(ValueError): run_rfm_pipeline(frame(transaction()),"2024-01-15","USD")


def test_missing_schema_duplicate_columns_and_empty_input():
    with pytest.raises(SchemaValidationError): run_rfm_pipeline(pd.DataFrame({"transaction_id":["A"]}))
    d=frame(transaction()); d.columns=["transaction_id","customer_key","purchase_date","net_amount","currency","currency"]
    with pytest.raises(SchemaValidationError): run_rfm_pipeline(d)
    empty=pd.DataFrame(columns=["transaction_id","customer_key","purchase_date","net_amount","currency","return_flag"])
    out=run_rfm_pipeline(empty,"2024-01-15")
    assert out.customer_features.empty and len(out.segment_summary)==8 and out.reconciliation.status.eq("PASS").all()


@pytest.mark.parametrize("raw",["=2+3","+cmd","-cmd","@cmd","\tcmd","\rcmd","\n=2","  =2+3","  @calc","'=2+3"])
def test_formula_injection_is_escaped_in_xlsx_and_csv(raw,tmp_path):
    escaped=sanitize_excel_text(raw)
    assert escaped.startswith("'") and escaped!=raw
    wb=openpyxl.Workbook(); ws=wb.active; ws["A1"]=escaped; path=tmp_path/'security.xlsx'; wb.save(path)
    cell=openpyxl.load_workbook(path,data_only=False).active['A1']
    assert cell.data_type=='s' and cell.value==escaped
    csv=tmp_path/'security.csv'; safe_csv(pd.DataFrame({'untrusted':[raw]}),csv)
    assert pd.read_csv(csv,keep_default_na=False).iloc[0,0]==escaped


def test_sanitizer_preserves_safe_text_and_distinguishes_leading_quote():
    assert sanitize_excel_text('CUST-12346')=='CUST-12346'
    assert sanitize_excel_text('=x') != sanitize_excel_text("'=x")


@pytest.fixture(scope="module")
def actual_runs():
    b=pd.read_csv(BASE,dtype=str,keep_default_na=False); batch=pd.read_csv(BATCH,dtype=str,keep_default_na=False); full=pd.read_csv(FULL,dtype=str,keep_default_na=False)
    baseline=run_rfm_pipeline(b,"2011-11-30"); full_now=run_rfm_pipeline(full,"2011-12-09"); old=run_rfm_pipeline(full,"2011-11-30")
    return b,batch,full,baseline,full_now,old


def test_manifest_hashes_and_batch_partition(actual_runs):
    b,batch,full,*_=actual_runs
    assert (len(b),len(batch),len(full))==(24885,1015,25900)
    joined=pd.concat([b,batch],ignore_index=True).sort_values(['purchase_date','transaction_id']).reset_index(drop=True)
    pd.testing.assert_frame_equal(joined,full)
    manifest=json.loads((ROOT/'data/data_manifest.json').read_text())
    for p in (BASE,BATCH,FULL):
        assert hashlib.sha256(p.read_bytes()).hexdigest()==manifest['processed_files'][p.name]['sha256']


def test_baseline_and_refresh_deltas_and_return_whales(actual_runs):
    _,_,_,baseline,refreshed,old=actual_runs
    assert len(baseline.customer_features)==4331 and len(refreshed.customer_features)==4372
    assert round(baseline.customer_features.net_monetary.sum(),2)==7927324.91
    assert round(refreshed.customer_features.net_monetary.sum(),2)==8265476.93
    assert round(refreshed.customer_features.net_monetary.sum()-baseline.customer_features.net_monetary.sum(),2)==338152.02
    assert old.exceptions.exception_reason.eq('FUTURE_DATED_TXN').sum()==1015
    pd.testing.assert_frame_equal(baseline.customer_features,old.customer_features)
    cf=refreshed.customer_features.set_index('customer_key')
    assert cf.loc['CUST-12346','segment_code']=='SEG-07' and cf.loc['CUST-12346','net_monetary']==0
    assert cf.loc['CUST-16446','net_monetary']==2.9 and cf.loc['CUST-16446','m_score']==1
    assert cf.loc['CUST-16446','segment_code']!='SEG-01'
    assert all(x.reconciliation.status.eq('PASS').all() for x in (baseline,refreshed,old))


def test_idempotence_same_input_and_stable_order(actual_runs):
    b,_,_,baseline,_,_=actual_runs
    again=run_rfm_pipeline(b.copy(),"2011-11-30")
    for field in ['eligible_transactions','exceptions','customer_features','segment_summary','reconciliation','currency_isolation_summary']:
        pd.testing.assert_frame_equal(getattr(baseline,field),getattr(again,field))


def test_workbook_formula_caches_manual_check_charts_and_macro_free(actual_runs):
    path=ROOT/'workbook/excel_rfm.xlsx'
    formulas=openpyxl.load_workbook(path,data_only=False,read_only=False)
    cached=openpyxl.load_workbook(path,data_only=True,read_only=True)
    assert {'Guide','Inputs_Config','Manual_Walkthrough','customer_features','segment_summary','exceptions','reconciliation','currency_audit'} <= set(formulas.sheetnames)
    assert formulas['Inputs_Config'].tables['tblConfig'].ref=='A5:B8'
    assert formulas['segment_summary']['C8'].value.startswith('=COUNTIFS(')
    assert formulas['segment_summary']['J8'].value.startswith('=ROUND(SUMIFS(')
    assert cached['segment_summary']['C8'].value==818
    assert cached['segment_summary']['J8'].value==5160399.06
    assert cached['segment_summary']['C17'].value==4331
    assert cached['segment_summary']['J17'].value==7927324.91
    for row,code in [(24,'SEG-07'),(25,'SEG-02'),(26,'SEG-08'),(27,'SEG-03')]:
        assert cached['Manual_Walkthrough'][f'M{row}'].value==code
        assert cached['Manual_Walkthrough'][f'O{row}'].value=='PASS'
        assert formulas['Manual_Walkthrough'][f'M{row}'].data_type=='f'
    assert len(formulas['segment_summary']._charts)==2
    with zipfile.ZipFile(path) as z:
        names=z.namelist(); assert not any('vbaProject' in name for name in names)
        assert 'xl/connections.xml' not in names  
        charts=[z.read(n).decode('utf-8') for n in names if re.fullmatch(r'xl/charts/chart\d+\.xml',n)]
        assert len(charts)==2
        assert all('segment_summary' in chart and 'numCache' in chart for chart in charts)
        assert any('$C$8:$C$15' in chart for chart in charts)
        assert any('$J$8:$J$15' in chart for chart in charts)
    formulas.close();cached.close()


def test_independent_audit_reports_and_visuals_exist():
    for name in ['independent_audit_baseline.csv','independent_audit_refreshed.csv','independent_audit_full_input_baseline_asof.csv']:
        assert pd.read_csv(ROOT/'reports'/name).status.eq('PASS').all()
    for name in ['segment_customers_baseline.png','segment_net_baseline.png','segment_customers_refreshed.png','segment_net_refreshed.png']:
        assert (ROOT/'assets'/name).stat().st_size>10000
    html=(ROOT/'docs/browser_preview.html').read_text()
    assert 'class="chart-row"' in html and 'After December batch' in html
    assert 'not connected to a live data source' in html
    assert (ROOT/'docs/index.html').read_bytes()==(ROOT/'docs/browser_preview.html').read_bytes()


def test_project_text_and_metadata_use_portable_encoding():
    """Inspect source text, names, image metadata and decoded spreadsheet XML."""
    from html.parser import HTMLParser
    from xml.etree import ElementTree as ET
    from PIL import Image

    class HTMLTextCheck(HTMLParser):
        def handle_data(self, data):

            assert all(char.isascii() or char=='\xa0' for char in data), 'Unexpected character in HTML text.'

        def handle_starttag(self, tag, attrs):
            assert tag.isascii()
            assert all(key.isascii() and (value is None or value.isascii()) for key, value in attrs)

    text_extensions={'.md','.txt','.csv','.py','.json','.html','.pq','.js','.cjs'}
    excluded={'__pycache__','.pytest_cache','.venv','node_modules'}
    for file in ROOT.rglob('*'):
        if not file.is_file() or any(part in excluded for part in file.parts):
            continue
        assert file.relative_to(ROOT).as_posix().isascii(), str(file)
        if file.suffix.lower() in text_extensions or file.name=='.gitignore':
            content=file.read_text(encoding='utf-8')
            assert content.isascii(), str(file)
            if file.suffix.lower()=='.html':
                parser=HTMLTextCheck(convert_charrefs=True)
                parser.feed(content)
        if file.suffix.lower()=='.png':
            with Image.open(file) as image:
                for key,value in image.info.items():
                    assert str(key).isascii(), str(file)
                    if isinstance(value,str):
                        assert value.isascii(), str(file)
        if file.suffix.lower()=='.xlsx':
            with zipfile.ZipFile(file) as z:
                assert z.comment.decode('ascii').isascii()
                for item in z.namelist():
                    assert item.isascii(), f'{file}:{item}'
                    if item.endswith(('.xml','.rels')):
                        raw=z.read(item)
                        assert raw.decode('utf-8').isascii(), f'{file}:{item}'

                        for element in ET.fromstring(raw).iter():
                            if item=='xl/theme/theme1.xml':
                                assert not (element.tag.endswith('}font') and 'script' in element.attrib), f'{file}:{item}'
                            assert (element.text is None or element.text.isascii()), f'{file}:{item}'
                            assert (element.tail is None or element.tail.isascii()), f'{file}:{item}'
                            assert all(k.isascii() and v.isascii() for k,v in element.attrib.items()), f'{file}:{item}'


def test_precision_guard_and_fractional_zero_acceptance():
    r=run(transaction('A',amount='12.3400'),transaction('B',amount='90000000000.01'))
    assert r.customer_features.iloc[0].net_monetary==12.34
    assert r.exceptions.iloc[0].exception_reason=='INVALID_OR_MISSING_NET_AMOUNT'
    excessive=frame(*(transaction(f'T{i}',amount='90000000000.00') for i in range(101)))
    with pytest.raises(ValueError, match='precision limit'):
        run_rfm_pipeline(excessive,'2024-01-15')


def test_offline_preview_snapshot_switch_with_simulated_dom():
    """JavaScript smoke test only; no real browser layout is asserted."""
    import shutil
    import subprocess
    if not shutil.which('node'):
        pytest.skip('Node.js is not installed; browser interaction needs manual testing.')
    js=r'''
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const html=fs.readFileSync(process.argv[1],'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
class El { constructor(id){this.id=id;this.textContent='';this.children=[];this.listeners={};this.attrs={};this.style={};}
 setAttribute(k,v){this.attrs[k]=String(v)} addEventListener(k,f){this.listeners[k]=f}
 append(...x){this.children.push(...x)} replaceChildren(){this.children=[]} }
const ids={}; global.document={getElementById:(id)=>ids[id]||(ids[id]=new El(id)),createElement:(id)=>new El(id)};
vm.runInThisContext(script);
ids.fullBtn.listeners.click();
assert.strictEqual(ids.customers.textContent,'4,372'); assert.strictEqual(ids.rows.textContent,'25,900');
assert.strictEqual(ids.net.textContent,'8,265,476.93'); assert.strictEqual(ids.segmentRows.children.length,8);
assert.strictEqual(ids.fullBtn.attrs['aria-pressed'],'true'); assert.strictEqual(ids.netChart.children.length,8);
assert.strictEqual(ids.netChart.children[0].children[0].textContent,'Champions');
assert.strictEqual(ids.netChart.children[0].children[2].textContent,'5,344,943.62');
ids.baseBtn.listeners.click();
assert.strictEqual(ids.customers.textContent,'4,331'); assert.strictEqual(ids.rows.textContent,'24,885');
assert.strictEqual(ids.segmentRows.children.length,8); assert.strictEqual(ids.baseBtn.attrs['aria-pressed'],'true');
'''
    result=subprocess.run(['node','-e',js,str(ROOT/'docs/browser_preview.html')],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr


def test_manual_benchmark_against_hand_calculated_real_invoice_totals():
    ws=openpyxl.load_workbook(ROOT/'workbook/excel_rfm.xlsx',data_only=True,read_only=True)['Manual_Walkthrough']

    expected={
        24:(1,1,325,77183.60,-77183.60,0.00,1,1,1,'111','SEG-07'),
        25:(4,2,57,6310.03,-127.05,6182.98,3,4,5,'345','SEG-02'),
        26:(0,1,None,0.00,-7.50,-7.50,0,0,0,'000','SEG-08'),
        27:(2,1,0,168472.50,-168469.60,2.90,5,2,1,'521','SEG-03'),
    }
    for row,values in expected.items():
        assert tuple(ws[f'{col}{row}'].value for col in ('B','C','E','F','G','H','I','J','K','L','M'))==values


def test_python_generated_refreshed_excel_snapshot():
    path=ROOT/'workbook/excel_rfm_refreshed_snapshot.xlsx'
    f=openpyxl.load_workbook(path,data_only=False,read_only=True)
    v=openpyxl.load_workbook(path,data_only=True,read_only=True)
    assert v['Guide']['B6'].value=='4,372 customers'
    assert v['Inputs_Config']['B6'].value=='2011-12-09'
    assert v['segment_summary']['C8'].value==847
    assert v['segment_summary']['J8'].value==5344943.62
    assert v['segment_summary']['C17'].value==4372
    assert v['segment_summary']['J17'].value==8265476.93
    assert f['segment_summary']['C8'].data_type=='f'
    assert all(v['reconciliation'][f'I{r}'].value=='PASS' for r in range(5,12))
    assert all(v['reconciliation'][f'I{r}'].value=='PASS' for r in (15,16,17))
    f.close();v.close()


def test_workbook_builder_refuses_overwrite_without_explicit_force(tmp_path):
    from src.build_workbook import build
    output=tmp_path/'existing.xlsx'; output.write_bytes(b'existing content')
    with pytest.raises(FileExistsError,match='--force'):
        build(output_path=output)
    assert output.read_bytes()==b'existing content'


@pytest.mark.parametrize('filename,run_index', [('excel_rfm.xlsx',3),('excel_rfm_refreshed_snapshot.xlsx',4)])
def test_all_eight_workbook_summary_caches_match_customer_ledger(filename,run_index,actual_runs):
    from decimal import Decimal, ROUND_HALF_UP
    result=actual_runs[run_index]
    wf=openpyxl.load_workbook(ROOT/'workbook'/filename,data_only=False,read_only=True)
    wv=openpyxl.load_workbook(ROOT/'workbook'/filename,data_only=True,read_only=True)
    f=wf['segment_summary']; v=wv['segment_summary']
    total_customers=len(result.customer_features)
    total_net=Decimal(str(round(result.customer_features.net_monetary.sum(),2)))
    for r,s in enumerate(result.segment_summary.itertuples(),8):
        assert v[f'A{r}'].value==s.segment_code
        assert v[f'C{r}'].value==s.customer_count
        assert v[f'D{r}'].value==pytest.approx(s.customer_count/total_customers if total_customers else 0)
        assert v[f'E{r}'].value==s.valid_purchase_count
        assert v[f'F{r}'].value==s.return_txn_count
        for col,val in [('H',s.gross_monetary),('I',s.return_monetary),('J',s.net_monetary)]:
            assert v[f'{col}{r}'].value==pytest.approx(val,abs=0.001)
            assert 'SUMIFS' in f[f'{col}{r}'].value
        rec=result.customer_features.loc[result.customer_features.segment_code==s.segment_code,'recency_days'].dropna()
        expect_rec=float((Decimal(str(int(rec.sum())))/len(rec)).quantize(Decimal('.1'),rounding=ROUND_HALF_UP)) if len(rec) else None
        assert v[f'G{r}'].value==expect_rec
        avg=float((Decimal(str(s.net_monetary))/s.customer_count).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)) if s.customer_count else 0
        assert v[f'L{r}'].value==pytest.approx(avg)
        assert v[f'K{r}'].value==pytest.approx(float(Decimal(str(s.net_monetary))/total_net) if total_net>0 else 0)
    wf.close();wv.close()


def test_untrusted_custom_input_is_inert_in_the_built_workbook(tmp_path):
    from src.build_workbook import build
    data=frame(transaction('=TX','+CLIENT',day='2024-01-01',amount='10.00',country='@untrusted'),
               transaction('=BAD','@CLIENT',day='2024-01-01',amount='=1+1',country='France'))
    source=tmp_path/'input.csv'; output=tmp_path/'result.xlsx'; data.to_csv(source,index=False)
    build(input_path=source,as_of='2024-01-15',output_path=output)
    w=openpyxl.load_workbook(output,data_only=False,read_only=True)
    for sheet,cell,value in [('customer_features','A5',"'+CLIENT"),('customer_features','D5',"'@untrusted"),
                             ('exceptions','B5',"'=BAD"),('exceptions','C5',"'@CLIENT"),('exceptions','F5',"'=1+1")]:
        assert w[sheet][cell].value==value and w[sheet][cell].data_type=='s'
    w.close()


def test_empty_input_snapshot_has_zero_totals_and_date_mismatch_warning(tmp_path):
    from src.build_workbook import build
    source=tmp_path/'empty.csv'; output=tmp_path/'empty.xlsx'
    pd.DataFrame(columns=['transaction_id','customer_key','purchase_date','net_amount','currency','return_flag']).to_csv(source,index=False)
    build(input_path=source,as_of='2024-01-15',output_path=output)
    w=openpyxl.load_workbook(output,data_only=True,read_only=True)
    assert w['segment_summary']['C17'].value==0
    assert w['segment_summary']['D17'].value==0
    assert w['segment_summary']['J17'].value==0
    assert w['segment_summary']['K17'].value==0
    assert w['segment_summary']['I4'].value=='NO CUSTOMER ROWS'
    assert w['segment_summary']['I5'].value=='Mismatch - refresh queries'
    w.close()


def test_workbook_openxml_parts_are_well_formed():
    import xml.etree.ElementTree as ET
    for name in ('excel_rfm.xlsx','excel_rfm_refreshed_snapshot.xlsx'):
        with zipfile.ZipFile(ROOT/'workbook'/name) as archive:
            for part in archive.namelist():
                if part.endswith(('.xml','.rels')):
                    ET.fromstring(archive.read(part))


def test_workbook_builder_rejects_more_than_20000_customers(tmp_path):
    from src.build_workbook import build
    data=pd.DataFrame([transaction(f'T{i}',f'K{i}',amount='1.00') for i in range(20001)])
    source=tmp_path/'large.csv'; output=tmp_path/'large.xlsx'; data.to_csv(source,index=False)
    with pytest.raises(ValueError,match='formula capacity'):
        build(input_path=source,as_of='2024-01-15',output_path=output)
    assert not output.exists()


def test_pdf_report_matches_real_segment_ledgers_and_has_source_links():
    from decimal import Decimal
    from unicodedata import normalize
    from pypdf import PdfReader

    reader=PdfReader(ROOT/'docs/RFM_Portfolio_Report.pdf')
    assert len(reader.pages)==3
    pages=[normalize('NFKC',page.extract_text()) for page in reader.pages]
    assert all(594 <= float(page.mediabox.width) <= 596 and 841 <= float(page.mediabox.height) <= 843 for page in reader.pages)
    assert all(item in pages[0] for item in ('4,331','7,927,324.91','24,885','4,012'))
    base=pd.read_csv(ROOT/'reports/segment_summary_baseline.csv')
    full=pd.read_csv(ROOT/'reports/segment_summary_refreshed.csv').set_index('segment_code')
    total=int(base.customer_count.sum())
    for row in base.itertuples():
        share=100*row.customer_count/total
        net=Decimal(str(row.net_monetary))
        expected=f'{row.segment_code}\n{row.segment_name} {row.customer_count:,} {share:.2f}% {net:,.2f}'
        assert expected in pages[1]
        later=full.loc[row.segment_code]
        delta_count=int(later.customer_count)-row.customer_count
        delta_net=Decimal(str(later.net_monetary))-net
        comparison=f'{row.segment_name} {row.customer_count:,} {int(later.customer_count):,} {delta_count:+,} {delta_net:+,.2f}'
        assert comparison in pages[2]
    combined=' '.join(' '.join(pages).split())
    assert 'not a client engagement' in combined
    assert 'connections are not preinstalled' in combined
    assert 'native Excel refresh remains unverified' in combined
    assert 'CC BY 4.0' in combined and '10.24432/C5BW33' in combined
    links=[str(annotation.get_object()['/A']['/URI']) for annotation in reader.pages[2].get('/Annots',[])]
    assert 'https://doi.org/10.24432/C5BW33' in links
    assert 'https://creativecommons.org/licenses/by/4.0/' in links


def test_report_cover_is_a_real_high_resolution_png():
    from PIL import Image
    path=ROOT/'assets/portfolio_report_page1.png'
    with Image.open(path) as image:
        assert image.format=='PNG'
        assert image.width>=1500 and image.height>=2200
        assert image.width<image.height


def test_data_preparation_refuses_to_replace_existing_outputs():
    from src.prepare_uci_data import build_invoice_transactions
    target=ROOT/'data/processed/transactions_baseline_2011_11.csv'
    before=hashlib.sha256(target.read_bytes()).hexdigest()
    with pytest.raises(FileExistsError,match='--force'):
        build_invoice_transactions(ROOT)
    assert hashlib.sha256(target.read_bytes()).hexdigest()==before


def test_client_package_contains_review_materials_without_private_or_test_files(tmp_path):
    import subprocess
    target=tmp_path/'handoff.zip'
    subprocess.run([sys.executable,str(ROOT/'src/package_client_handoff.py'),'--output',str(target)],check=True,capture_output=True,text=True)
    with zipfile.ZipFile(target) as archive:
        names=set(archive.namelist())
        assert archive.testzip() is None
        assert {'START_HERE.txt','RFM_Project_Walkthrough.pdf','RFM_Project_Walkthrough_Cover.png',
                'RFM_Portfolio_Report.pdf','RFM_Portfolio_Preview.png','Website/index.html',
                'workbook/excel_rfm.xlsx','workbook/excel_rfm_refreshed_snapshot.xlsx',
                'docs/POWER_QUERY_AND_REFRESH_GUIDE.md','docs/GITHUB_UPLOAD_GUIDE.md',
                'data/DATA_PROVENANCE_AND_LICENSE.md'} <= names
        assert len([name for name in names if name.startswith('power_query/')])==6
        assert all(not name.startswith(('src/','tests/')) for name in names)
        assert all('prompt' not in name.lower() and 'assessment' not in name.lower() for name in names)
        assert archive.read('Website/index.html')==(ROOT/'docs/index.html').read_bytes()
        assert archive.read('RFM_Portfolio_Report.pdf')==(ROOT/'docs/RFM_Portfolio_Report.pdf').read_bytes()
        assert archive.read('RFM_Project_Walkthrough.pdf')==(ROOT/'docs/RFM_Project_Walkthrough.pdf').read_bytes()


def test_project_code_has_no_explanatory_comments():
    import tokenize
    for directory in ('src','tests'):
        for path in (ROOT/directory).rglob('*.py'):
            with path.open('rb') as source:
                assert not [token for token in tokenize.tokenize(source.readline) if token.type==tokenize.COMMENT],str(path)
    for directory in ('src','tests','power_query'):
        for path in (ROOT/directory).rglob('*'):
            if path.suffix not in ('.cjs','.js','.pq') or not path.is_file():
                continue
            assert not any(line.lstrip().startswith(('//','/*')) for line in path.read_text(encoding='utf-8').splitlines()),str(path)


def test_website_snapshots_match_the_real_engine(actual_runs):
    from decimal import Decimal
    content=(ROOT/'docs/index.html').read_text(encoding='utf-8')
    matched=re.search(r'const snapshots=(\{.*?\});\s*const fmt',content)
    assert matched is not None
    snapshots=json.loads(matched.group(1))
    for key,run in (('base',actual_runs[3]),('full',actual_runs[4])):
        snapshot=snapshots[key]
        assert snapshot['asof']==run.as_of_date
        assert snapshot['customers']==len(run.customer_features)
        assert snapshot['rows']==run.input_row_count
        assert snapshot['exceptions']==len(run.exceptions)
        assert Decimal(str(snapshot['net']))==sum(Decimal(str(x)) for x in run.customer_features.net_monetary)
        segments={item['code']:item for item in snapshot['segments']}
        assert len(segments)==len(run.segment_summary)==8
        for row in run.segment_summary.itertuples():
            item=segments[row.segment_code]
            assert item['name']==row.segment_name and item['priority']==row.action_priority
            assert item['count']==row.customer_count
            assert Decimal(str(item['net']))==Decimal(str(row.net_monetary))
    baseline=snapshots['base']
    assert f'id="customers">{baseline["customers"]:,}</div>' in content
    assert f'id="net">{baseline["net"]:,.2f}</div>' in content
    assert f'id="rows">{baseline["rows"]:,}</div>' in content
    assert f'id="exceptions">{baseline["exceptions"]:,}</div>' in content


def test_complete_guide_explains_actual_data_rules_and_test_boundaries(actual_runs):
    from unicodedata import normalize
    from pypdf import PdfReader
    from PIL import Image

    reader=PdfReader(ROOT/'docs/RFM_Project_Walkthrough.pdf')
    assert len(reader.pages)==8
    pages=[normalize('NFKC',page.extract_text()) for page in reader.pages]
    assert all(594 <= float(page.mediabox.width) <= 596 and 841 <= float(page.mediabox.height) <= 843 for page in reader.pages)
    for i,text in enumerate(pages,1):
        assert f'{i:02d} / 08' in text
        assert all(character.isascii() or character.isspace() for character in text)
    manifest=json.loads((ROOT/'data/data_manifest.json').read_text(encoding='utf-8'))
    base,full=actual_runs[3],actual_runs[4]
    page4=' '.join(pages[3].split())
    for value in (manifest['raw_workbook']['raw_line_rows'],manifest['raw_workbook']['exact_duplicate_line_rows_removed'],
                  full.input_row_count,base.input_row_count,len(base.eligible_transactions),len(base.exceptions)):
        assert f'{value:,}' in page4
    reasons=base.exceptions.exception_reason.value_counts()
    assert f'{reasons["MISSING_CUSTOMER_KEY"]:,}' in page4
    assert f'{reasons["ZERO_OR_NON_MERCH_AMOUNT"]:,}' in page4
    for code in ('SEG-08','SEG-07','SEG-01','SEG-02','SEG-03','SEG-04','SEG-05','SEG-06'):
        assert code in pages[4]
    for tab in ('Guide','Inputs_Config','Manual_Walkthrough','customer_features','segment_summary','exceptions','reconciliation','currency_audit'):
        assert tab in pages[5]
    normalized=' '.join(' '.join(pages).split()).lower()
    assert 'no power query connection is preinstalled' in normalized
    assert 'not evidence of an excel refresh' in normalized
    assert 'not a client engagement' in normalized
    assert 'still unverified' in normalized
    assert pages[6].count('11/11')==3
    assert 'CUST-12346' in pages[4] and 'CUST-16446' in pages[4]
    links=[str(annotation.get_object()['/A']['/URI']) for annotation in reader.pages[7].get('/Annots',[])]
    assert 'https://doi.org/10.24432/C5BW33' in links
    assert 'https://creativecommons.org/licenses/by/4.0/' in links
    assert 'https://github.com/edaletsadigov/RFM-analysis' in links
    assert 'https://github.com/Gayathri-cell2005/rfm-customer-segmentation-excel' in links
    with Image.open(ROOT/'assets/project_walkthrough_cover.png') as image:
        assert image.format=='PNG' and image.width>=1500 and image.height>=2200


def test_github_upload_guide_references_the_actual_root_layout():
    guide=(ROOT/'docs/GITHUB_UPLOAD_GUIDE.md').read_text(encoding='utf-8')
    for path in ('README.md','.gitignore','assets','config','data','docs','power_query','reports','src','tests','workbook',
                 'requirements.txt','package.json','package-lock.json'):
        assert (ROOT/path).exists()
        assert path in guide
    assert (ROOT/'docs/index.html').exists()
    assert '/docs' in guide and 'not the outer' in guide.lower()
    assert 'native power query refresh remains unverified' in guide.lower()


def test_walkthrough_builder_reproduces_source_and_rejects_new_exception_types(actual_runs):
    from dataclasses import replace
    from src.build_project_walkthrough import build_document

    base,full=actual_runs[3],actual_runs[4]
    assert build_document(base,full)==(ROOT/'docs/RFM_Project_Walkthrough_Print.html').read_text(encoding='utf-8')
    modified=base.exceptions.copy()
    modified.loc[modified.index[0],'exception_reason']='NEW_EXCEPTION_TYPE'
    with pytest.raises(ValueError,match='Baseline exception reasons changed'):
        build_document(replace(base,exceptions=modified),full)
