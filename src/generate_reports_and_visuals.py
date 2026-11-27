"""Generate independent audit reports, analytical PNGs, and offline HTML preview."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import sys
from decimal import Decimal
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.rfm_engine import load_rules, run_rfm_pipeline, sanitize_excel_text  

NAVY="#16324F"
COPPER="#C85A32"
BLUE="#2B6CB0"
PALE="#F5F8FB"
TEXT="#253344"


def safe_csv(df, path):
    out = df.copy()
    for col in out.select_dtypes(include=["object", "string"]).columns:
        out[col] = out[col].map(lambda v: sanitize_excel_text(v) if isinstance(v,str) else v)
    out.to_csv(path, index=False, float_format="%.2f")


def pennies(value):
    return int(Decimal(str(value)) * 100)


def independent_audit(data, result, asof):
    """Separate Pandas/Decimal check of the actual public, unique-ID CSV snapshot.

    This intentionally does not call the engine classifier and is not a substitute
    for adversarial edge tests. Its preconditions are checked explicitly.
    """
    d = data.copy()
    assert d.transaction_id.ne("").all() and not d.transaction_id.duplicated().any()
    assert d.currency.eq("GBP").all()
    flags = d.return_flag.map(lambda x: str(x).lower())
    assert flags.isin(["true","false"]).all()
    d["pence"] = d.net_amount.map(pennies)
    dates = pd.to_datetime(d.purchase_date, format="%Y-%m-%d", errors="raise")
    assert dates.notna().all()
    positive = (flags=="false") & (d.pence > 0)
    negative = (flags=="true") & (d.pence < 0)
    eligible = (dates <= pd.Timestamp(asof)) & d.customer_key.ne("") & ~d.txn_type.isin(["BAD_DEBT_ADJUSTMENT", "NON_MERCH_ONLY"]) & (positive | negative)
    purchases = d.loc[eligible & positive]
    returns = d.loc[eligible & negative]
    raw_sum = int(d.pence.sum())
    sale_sum = int(purchases.pence.sum())
    return_sum = int(returns.pence.sum())
    exception_sum = int(d.loc[~eligible,"pence"].sum())
    actual_net = sum(pennies(n) for n in result.customer_features.net_monetary)
    rows = [
        ("Input rows",len(d),result.input_row_count,"rows"),
        ("Eligible rows",int(eligible.sum()),len(result.eligible_transactions),"rows"),
        ("Quarantined rows",int((~eligible).sum()),len(result.exceptions),"rows"),
        ("Input parsed merchandise amount",raw_sum, sum(pennies(n) for n in result.currency_isolation_summary.loc[result.currency_isolation_summary.currency=="GBP","raw_parsed_net_sum"]),"pence"),
        ("Quarantined parsed merchandise amount",exception_sum, sum(pennies(n) for n in result.currency_isolation_summary.loc[result.currency_isolation_summary.currency=="GBP","quarantined_net_sum"]),"pence"),
        ("Valid purchases gross",sale_sum,sum(pennies(n) for n in result.customer_features.gross_monetary),"pence"),
        ("Valid returns",return_sum,sum(pennies(n) for n in result.customer_features.return_monetary),"pence"),
        ("Valid purchase plus return net",sale_sum+return_sum,actual_net,"pence"),
        ("Customer net vs segment net",actual_net,sum(pennies(n) for n in result.segment_summary.net_monetary),"pence"),
        ("Customer rows vs segment count",len(result.customer_features),int(result.segment_summary.customer_count.sum()),"rows"),
        ("Rows dated after as-of",int((dates > pd.Timestamp(asof)).sum()),int((result.exceptions.exception_reason == "FUTURE_DATED_TXN").sum()),"rows"),
    ]
    checks = [{"check":name,"independent_value":v,"engine_value":actual,"unit":unit,"variance":v-actual,"status":"PASS" if v==actual else "FAIL"} for name,v,actual,unit in rows]
    assert all(row["status"] == "PASS" for row in checks), checks
    return pd.DataFrame(checks)


def draw_chart(summary, name, mode, destination):
    frame=summary.sort_values("customer_count" if mode=="customers" else "net_monetary",ascending=True).reset_index(drop=True)
    labels=frame.segment_name.tolist()
    vals=frame.customer_count.tolist() if mode=="customers" else frame.net_monetary.tolist()
    fig,ax=plt.subplots(figsize=(10.8,5.7),dpi=150,facecolor="white")
    fig.subplots_adjust(left=.28,right=.88,top=.76,bottom=.17)
    ax.set_facecolor("white")
    ax.barh(labels, vals, color=COPPER if mode=="customers" else BLUE, height=.58, zorder=3)
    ax.axvline(0,color="#9AAAB9",linewidth=.8)
    ax.xaxis.grid(True,color="#E2E9EF",linewidth=.8,zorder=0)
    ax.yaxis.grid(False)
    for spine in ax.spines.values(): spine.set_visible(False)
    ax.tick_params(axis="y",length=0,labelsize=10,colors=TEXT,pad=8)
    ax.tick_params(axis="x",length=0,labelsize=9,colors="#697988")
    ax.set_axisbelow(True)
    ax.set_title("CUSTOMERS BY SEGMENT" if mode=="customers" else "NET MERCHANDISE BY SEGMENT",loc="left",fontsize=15,fontweight="bold",color=NAVY,pad=26)
    ax.text(0,1.035, f"{name}  |  " + ("Customer count" if mode=="customers" else "GBP, purchases less returns"),transform=ax.transAxes,ha="left",va="bottom",fontsize=10,color="#617283")
    span=max(max(abs(x) for x in vals),1)
    ax.set_xlim(-span*.03,span*1.24)
    if mode == "net":
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x/1_000_000:g}m"))
    for i,v in enumerate(vals):
        label=f"{v:,.0f}" if mode=="customers" else f"{v:,.2f}"


        ax.text((v+span*.02) if v>=0 else span*.02,i,label,va="center",ha="left",fontsize=9,color=TEXT)
    fig.text(.02,.03,"Source: UCI Online Retail  |  Rule-based RFM  |  fotroslab",fontsize=9,color="#697988")
    fig.savefig(destination,facecolor="white",bbox_inches="tight")
    plt.close(fig)


def make_preview(baseline, refreshed):
    def payload(run):
        total=sum(pennies(x) for x in run.customer_features.net_monetary)/100
        return {"asof":run.as_of_date,"customers":len(run.customer_features),"net":total,"rows":run.input_row_count,"exceptions":len(run.exceptions),
                "segments":[{"code":s.segment_code,"name":s.segment_name,"count":int(s.customer_count),"net":float(s.net_monetary),"priority":s.action_priority} for s in run.segment_summary.itertuples()]}
    base=payload(baseline); full=payload(refreshed)
    def rows(payload_obj):
        return "\n".join(f'<tr><td><span class="code">{html.escape(r["code"])}</span><br><strong>{html.escape(r["name"])}</strong></td><td>{r["count"]:,}</td><td>{100*r["count"]/payload_obj["customers"]:.2f}%</td><td>{r["net"]:,.2f}</td><td>{html.escape(r["priority"])}</td></tr>' for r in payload_obj["segments"])
    def chart_rows(payload_obj, metric):
        ordered=sorted(payload_obj["segments"],key=lambda item:item[metric],reverse=True)
        maximum=max(abs(item[metric]) for item in ordered) or 1
        output=[]
        for item in ordered:
            amount=item[metric]
            width=100*abs(amount)/maximum
            negative=" negative" if amount<0 else ""
            label=f"{amount:,}" if metric=="count" else f"{amount:,.2f}"
            output.append(f'<div class="chart-row"><div class="chart-name">{html.escape(item["name"])}</div><div class="chart-track" aria-hidden="true"><div class="chart-bar {metric}{negative}" style="width:{width:.4f}%"></div></div><div class="chart-value">{label}</div></div>')
        return "\n".join(output)
    template='''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Customer Segmentation | RFM Ledger</title>
<style>
:root{--navy:#16324f;--ink:#233345;--muted:#536779;--copper:#ad4320;--blue:#2b6cb0;--line:#dce5ec;--paper:#f4f7f9;--white:#fff}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:system-ui,-apple-system,"Segoe UI",sans-serif;line-height:1.5} .wrap{max-width:1280px;margin:auto;padding:0 32px}header{background:var(--navy);color:white}.topbar{display:flex;justify-content:space-between;gap:24px;align-items:center;padding-top:25px;font-size:12px;letter-spacing:.13em;text-transform:uppercase}.mark{font-weight:800}.mark span{color:#f1a182}.hero{display:grid;grid-template-columns:1.3fr .7fr;gap:54px;padding-top:60px;padding-bottom:72px}.eyebrow{font-size:12px;font-weight:800;letter-spacing:.15em;text-transform:uppercase;color:#f4af90}.hero h1{font-size:clamp(38px,5vw,66px);line-height:1.05;letter-spacing:-.045em;max-width:800px;margin:16px 0 22px}.hero p{color:#dce6ed;max-width:670px;font-size:16px}.hero-note{border-left:1px solid #7990a5;padding-left:28px;align-self:end}.hero-note strong{font-size:14px;letter-spacing:.02em}.hero-note p{font-size:14px;margin-bottom:0}.panel{position:relative;margin-top:-34px;background:white;border:1px solid var(--line);border-radius:8px;box-shadow:0 10px 28px #203b4c0b}.toolbar{padding:20px 26px;display:flex;gap:20px;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);flex-wrap:wrap}.toolbar small{color:var(--muted)}.toolbar strong{display:block}.switch{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));min-width:300px;background:#f0f4f7;border-radius:6px;padding:4px;gap:3px}.switch button{appearance:none;border:0;border-radius:4px;background:transparent;padding:10px 14px;color:var(--navy);font-weight:700;cursor:pointer}.switch button[aria-pressed="true"]{background:var(--navy);color:white}.switch button:focus-visible{outline:3px solid var(--copper);outline-offset:2px}.metrics{display:grid;grid-template-columns:repeat(4,1fr)}.metric{padding:25px 26px;border-right:1px solid var(--line)}.metric:last-child{border-right:0}.metric .label{font-size:11px;letter-spacing:.1em;text-transform:uppercase;font-weight:800;color:var(--muted)}.metric .number{font-size:clamp(22px,2.4vw,31px);font-weight:750;color:var(--navy);letter-spacing:-.03em;margin-top:8px}.metric small{color:var(--muted)}main{padding-bottom:60px}.section-head{display:flex;align-items:end;justify-content:space-between;gap:20px;margin:55px 0 19px}.section-head .over{font-size:11px;font-weight:800;letter-spacing:.13em;color:var(--copper);text-transform:uppercase}.section-head h2{font-size:27px;letter-spacing:-.025em;color:var(--navy);margin:4px 0}.section-head p{margin:0;color:var(--muted);font-size:14px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}.card{background:white;border:1px solid var(--line);border-radius:8px;overflow:hidden}.chart-card{padding:22px}.chart-card h3{margin:0;color:var(--navy);font-size:16px}.chart-sub{margin:2px 0 16px;color:var(--muted);font-size:12px}.chart-rows{display:grid;gap:8px}.chart-row{display:grid;grid-template-columns:minmax(82px,1.15fr) minmax(32px,1fr) max-content;align-items:center;gap:8px;min-height:28px}#customersChart .chart-row{grid-template-columns:minmax(82px,1.15fr) minmax(32px,1fr) 42px}#netChart .chart-row{grid-template-columns:minmax(82px,1.15fr) minmax(32px,1fr) 94px}.chart-name{font-size:12px;line-height:1.3;font-weight:600}.chart-value{font-size:12px;text-align:right;font-weight:700;font-variant-numeric:tabular-nums;color:var(--navy)}.chart-track{height:10px;border-radius:5px;background:#edf2f5;overflow:hidden}.chart-bar{height:100%;border-radius:5px}.chart-bar.count{background:#c85a32}.chart-bar.net{background:#2b6cb0}.chart-bar.negative{background:#9b2c2c;min-width:2px}.caption{padding:16px 0 0;color:var(--muted);font-size:12px}.table-wrap{overflow:auto}.table-wrap:focus-visible{outline:3px solid var(--copper);outline-offset:2px}.data{width:100%;border-collapse:collapse;text-align:left;font-size:14px}.data th{background:#eaf0f4;padding:14px 18px;color:var(--navy);text-transform:uppercase;letter-spacing:.06em;font-size:10px;white-space:nowrap}.data td{padding:14px 18px;border-bottom:1px solid #ecf0f3;white-space:nowrap}.data td:not(:first-child){font-variant-numeric:tabular-nums}.code{font-size:11px;color:var(--muted)}.note-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}.note{padding:22px;background:white;border:1px solid var(--line);border-top:3px solid var(--copper);border-radius:5px}.note h3{margin:0 0 8px;color:var(--navy);font-size:15px}.note p{font-size:13px;color:var(--muted);margin:0}footer{background:#e9eff3;color:#52687a;padding:25px 0;font-size:12px}footer a{color:var(--navy)}@media(max-width:780px){.wrap{padding:0 19px}.switch{width:100%;min-width:0}.switch button{padding:11px 6px}.chart-card{padding:16px}.chart-row{gap:6px}.hero{grid-template-columns:1fr;gap:20px;padding-top:40px}.hero-note{display:block;border-left:2px solid #7990a5;padding-left:14px}.metrics{grid-template-columns:1fr 1fr}.metric{padding:20px 12px}.metric .number{font-size:clamp(16px,4.8vw,22px)}.metric:nth-child(2){border-right:0}.metric:nth-child(-n+2){border-bottom:1px solid var(--line)}.grid,.note-grid{grid-template-columns:1fr}.topbar .right{display:none}.section-head{margin-top:40px}}
</style></head><body>
<header><div class="wrap"><div class="topbar"><div class="mark">FOTROSLAB <span>/</span> RFM LEDGER</div><div class="right">PORTFOLIO CASE STUDY &nbsp; / &nbsp; PUBLIC DATA</div></div><div class="hero"><div><div class="eyebrow">Customer analytics / Excel</div><h1>Every segment has a ledger behind it.</h1><p>A transparent, rule-based customer segmentation of real historical retail transactions, with returns netted, exceptions quarantined, and figures reconciled.</p></div><div class="hero-note"><strong>Self-initiated portfolio concept / planned demo; not a client engagement.</strong><p>Historical UCI Online Retail data. This offline preview shows generated snapshots; it is not connected to a live data source.</p></div></div></div></header>
<main class="wrap"><section class="panel" aria-label="Snapshot overview"><div class="toolbar"><div><strong id="snapshotLabel">Baseline snapshot</strong><small id="dateLabel">As of __BASE_DATE__ / GBP only</small></div><div class="switch" aria-label="Select report snapshot"><button type="button" id="baseBtn" aria-pressed="true">Baseline</button><button type="button" id="fullBtn" aria-pressed="false">After December batch</button></div></div><div class="metrics"><div class="metric"><div class="label">Customers</div><div class="number" id="customers">__BASE_CUSTOMERS__</div><small>Identified segmentation universe</small></div><div class="metric"><div class="label">Net merchandise GBP</div><div class="number" id="net">__BASE_NET__</div><small>Purchases plus returns</small></div><div class="metric"><div class="label">Input transactions</div><div class="number" id="rows">__BASE_ROWS__</div><small>One row per invoice</small></div><div class="metric"><div class="label">Quarantined rows</div><div class="number" id="exceptions">__BASE_EXCEPTIONS__</div><small>Reported, not silently dropped</small></div></div></section>
<section><div class="section-head"><div><div class="over">01 / Segment profile</div><h2>Customers and contribution</h2><p>Counts and net GBP are calculated from the customer-level ledger.</p></div></div><div class="grid"><div class="card chart-card"><h3>Customers by segment</h3><p class="chart-sub">Number of customers</p><div id="customersChart" class="chart-rows">__CUSTOMER_BARS__</div><div class="caption">Counts include return-only and valid zero-only customers in No Valid Purchase.</div></div><div class="card chart-card"><h3>Net merchandise by segment</h3><p class="chart-sub">GBP, purchases less returns</p><div id="netChart" class="chart-rows">__NET_BARS__</div><div class="caption">Bars show magnitude; minus signs identify negative values.</div></div></div></section>
<section><div class="section-head"><div><div class="over">02 / Auditable results</div><h2>Segment detail</h2><p>Percent of customers is based on the current snapshot. Values are descriptive, not forecasts. Scroll the table sideways on small screens.</p></div></div><div class="card table-wrap" role="region" aria-label="Segment details; scroll horizontally if needed" tabindex="0"><table class="data"><thead><tr><th scope="col">Segment</th><th scope="col">Customers</th><th scope="col">Customer share</th><th scope="col">Net GBP</th><th scope="col">Review priority</th></tr></thead><tbody id="segmentRows">__ROWS__</tbody></table></div></section>
<section><div class="section-head"><div><div class="over">03 / Control framework</div><h2>What is included</h2></div></div><div class="note-grid"><article class="note"><h3>Observable rules</h3><p>Fixed recency, frequency and GBP monetary thresholds with a deterministic first-match segment waterfall.</p></article><article class="note"><h3>Reconciliation first</h3><p>Returns are netted. Duplicate conflicts, future dates, missing fields and other currencies are quarantined.</p></article><article class="note"><h3>Honest test boundary</h3><p>Python checks ran in Linux. Native Excel Desktop Power Query refresh, Pivot execution and desktop rendering remain unverified.</p></article></div></section></main>
<footer><div class="wrap">Source: <a href="https://archive.ics.uci.edu/dataset/352/online+retail">UCI Online Retail, Daqing Chen</a> / <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> / <a href="https://doi.org/10.24432/C5BW33">DOI 10.24432/C5BW33</a>. Adaptation: 5,268 identical source lines were removed under an explicit assumption, service and charge codes were excluded from merchandise values, and remaining lines were aggregated to invoice grain. Identical lines may represent legitimate repeated purchases.</div></footer>
<script>
const snapshots=__JSON__;
const fmt=n=>new Intl.NumberFormat('en-GB').format(n);const money=n=>new Intl.NumberFormat('en-GB',{minimumFractionDigits:2,maximumFractionDigits:2}).format(n);
function updateChart(id,segments,metric){const target=document.getElementById(id);target.replaceChildren();const maximum=Math.max(1,...segments.map(s=>Math.abs(s[metric])));[...segments].sort((a,b)=>b[metric]-a[metric]).forEach(s=>{const row=document.createElement('div');row.className='chart-row';const name=document.createElement('div');name.className='chart-name';name.textContent=s.name;const track=document.createElement('div');track.className='chart-track';track.setAttribute('aria-hidden','true');const bar=document.createElement('div');bar.className='chart-bar '+metric+(s[metric]<0?' negative':'');bar.style.width=(100*Math.abs(s[metric])/maximum).toFixed(4)+'%';track.append(bar);const value=document.createElement('div');value.className='chart-value';value.textContent=metric==='count'?fmt(s.count):money(s.net);row.append(name,track,value);target.append(row)})}
function render(which){const x=snapshots[which];document.getElementById('snapshotLabel').textContent=which==='base'?'Baseline snapshot':'After December batch';document.getElementById('dateLabel').textContent='As of '+x.asof+' / GBP only';document.getElementById('customers').textContent=fmt(x.customers);document.getElementById('net').textContent=money(x.net);document.getElementById('rows').textContent=fmt(x.rows);document.getElementById('exceptions').textContent=fmt(x.exceptions);document.getElementById('baseBtn').setAttribute('aria-pressed',which==='base');document.getElementById('fullBtn').setAttribute('aria-pressed',which==='full');updateChart('customersChart',x.segments,'count');updateChart('netChart',x.segments,'net');const target=document.getElementById('segmentRows');target.replaceChildren();x.segments.forEach(s=>{const tr=document.createElement('tr');const first=document.createElement('td');const code=document.createElement('span');code.className='code';code.textContent=s.code;const name=document.createElement('strong');name.textContent=s.name;first.append(code,document.createElement('br'),name);tr.append(first);[fmt(s.count),(100*s.count/x.customers).toFixed(2)+'%',money(s.net),s.priority].forEach(v=>{const cell=document.createElement('td');cell.textContent=v;tr.append(cell)});target.append(tr)})}
document.getElementById('baseBtn').addEventListener('click',()=>render('base'));document.getElementById('fullBtn').addEventListener('click',()=>render('full'));
</script></body></html>'''
    replacements={"__ROWS__":rows(base),"__JSON__":json.dumps({"base":base,"full":full},ensure_ascii=True),
                  "__CUSTOMER_BARS__":chart_rows(base,"count"),"__NET_BARS__":chart_rows(base,"net"),
                  "__BASE_DATE__":html.escape(base["asof"]),"__BASE_CUSTOMERS__":f'{base["customers"]:,}',
                  "__BASE_NET__":f'{base["net"]:,.2f}',"__BASE_ROWS__":f'{base["rows"]:,}',
                  "__BASE_EXCEPTIONS__":f'{base["exceptions"]:,}'}
    for key,value in replacements.items(): template=template.replace(key,value)
    (ROOT/"docs/browser_preview.html").write_text(template,encoding="utf-8")
    (ROOT/"docs/index.html").write_text(template,encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(description="Generate audits, charts, and the offline presentation.")
    parser.add_argument("--force",action="store_true",help="Replace existing generated files after backup.")
    args=parser.parse_args()
    outputs=[
        "reports/independent_audit_baseline.csv", "reports/independent_audit_refreshed.csv",
        "reports/independent_audit_full_input_baseline_asof.csv", "reports/customer_features_baseline.csv",
        "reports/customer_features_refreshed.csv", "reports/segment_summary_baseline.csv",
        "reports/segment_summary_refreshed.csv", "reports/batch_delta_by_segment.csv",
        "reports/batch_segment_transition_matrix.csv", "reports/INDEPENDENT_RECONCILIATION.md",
        "reports/BATCH_DELTA.md", "assets/segment_customers_baseline.png", "assets/segment_net_baseline.png",
        "assets/segment_customers_refreshed.png", "assets/segment_net_refreshed.png",
        "docs/browser_preview.html", "docs/index.html",
    ]
    if not args.force and any((ROOT/name).exists() for name in outputs):
        raise FileExistsError("Generated outputs already exist. Back them up and use --force to replace them.")
    manifest=json.loads((ROOT/"data/data_manifest.json").read_text(encoding="utf-8"))
    if manifest.get("doi")!="10.24432/C5BW33" or manifest["raw_workbook"]["exact_duplicate_line_rows_removed"]!=5268:
        raise ValueError("Source or transformation changed. Review attribution before generating the presentation.")
    for name in ("transactions_baseline_2011_11.csv","transactions_batch_2011_12.csv","transactions_full_2010_2011.csv"):
        actual=hashlib.sha256((ROOT/"data/processed"/name).read_bytes()).hexdigest()
        if actual!=manifest["processed_files"][name]["sha256"]:
            raise ValueError(f"Input hash mismatch: {name}. Review provenance before generation.")
    rules=load_rules()
    base=pd.read_csv(ROOT/"data/processed/transactions_baseline_2011_11.csv",dtype=str,keep_default_na=False)
    batch=pd.read_csv(ROOT/"data/processed/transactions_batch_2011_12.csv",dtype=str,keep_default_na=False)
    full=pd.read_csv(ROOT/"data/processed/transactions_full_2010_2011.csv",dtype=str,keep_default_na=False)
    combined=pd.concat([base,batch],ignore_index=True).sort_values(["purchase_date","transaction_id"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(combined,full)
    b=run_rfm_pipeline(base,"2011-11-30",rules=rules)
    f=run_rfm_pipeline(full,"2011-12-09",rules=rules)
    full_at_baseline=run_rfm_pipeline(full,"2011-11-30",rules=rules)
    for x in (b,f,full_at_baseline): assert x.reconciliation.status.eq("PASS").all()
    pd.testing.assert_frame_equal(b.customer_features,full_at_baseline.customer_features)
    base_audit=independent_audit(base,b,"2011-11-30")
    full_audit=independent_audit(full,f,"2011-12-09")
    historic_audit=independent_audit(full,full_at_baseline,"2011-11-30")
    safe_csv(base_audit,ROOT/"reports/independent_audit_baseline.csv")
    safe_csv(full_audit,ROOT/"reports/independent_audit_refreshed.csv")
    safe_csv(historic_audit,ROOT/"reports/independent_audit_full_input_baseline_asof.csv")
    safe_csv(b.customer_features,ROOT/"reports/customer_features_baseline.csv")
    safe_csv(f.customer_features,ROOT/"reports/customer_features_refreshed.csv")
    safe_csv(b.segment_summary,ROOT/"reports/segment_summary_baseline.csv")
    safe_csv(f.segment_summary,ROOT/"reports/segment_summary_refreshed.csv")
    bs=b.segment_summary.set_index(["segment_code","segment_name"])
    fs=f.segment_summary.set_index(["segment_code","segment_name"])
    delta=pd.DataFrame({"baseline_customers":bs.customer_count,"refreshed_customers":fs.customer_count,"delta_customers":fs.customer_count-bs.customer_count,
                        "baseline_net_gbp":bs.net_monetary,"refreshed_net_gbp":fs.net_monetary,"delta_net_gbp":(fs.net_monetary-bs.net_monetary).round(2)}).reset_index()
    safe_csv(delta,ROOT/"reports/batch_delta_by_segment.csv")
    bmap=b.customer_features.set_index("customer_key").segment_code
    fmap=f.customer_features.set_index("customer_key").segment_code
    transitions=pd.DataFrame({"baseline":bmap,"refreshed":fmap}).fillna("NOT_IN_UNIVERSE")
    matrix=pd.crosstab(transitions.baseline,transitions.refreshed).reset_index()
    safe_csv(matrix,ROOT/"reports/batch_segment_transition_matrix.csv")
    new=len(set(fmap.index)-set(bmap.index)); removed=len(set(bmap.index)-set(fmap.index))
    md=['# Independent reconciliation report','',
        'Checks below are recomputed from the processed public CSV using a separate Pandas/Decimal filter, not copied from the RFM classifier. Preconditions: unique transaction IDs, valid ISO dates and flags, GBP only. Adversarial inputs are covered by pytest, not this dataset-specific audit. All monetary integer values in the audit CSVs are pence.','',
        '| Scenario | Input | Eligible | Quarantined | Customers | Customer net GBP | Checks |',
        '|---|---:|---:|---:|---:|---:|---|']
    for label,run,audit in [('Baseline; as-of 2011-11-30',b,base_audit),('Full input; as-of 2011-11-30',full_at_baseline,historic_audit),('Refreshed; as-of 2011-12-09',f,full_audit)]:
        md.append(f'| {label} | {run.input_row_count:,} | {len(run.eligible_transactions):,} | {len(run.exceptions):,} | {len(run.customer_features):,} | {sum(pennies(x) for x in run.customer_features.net_monetary)/100:,.2f} | {int((audit.status=="PASS").sum())}/{len(audit)} PASS |')
    md += ['',f'Full input at the baseline as-of date excludes {int((full_at_baseline.exceptions.exception_reason=="FUTURE_DATED_TXN").sum()):,} future rows; its customer features equal the baseline exactly.',
           'Amounts exclude freight/service stock codes; see the provenance document. Input-to-output conservation is for parsed amounts in a single currency, not a claim that every original line is customer-attributable.',
           '', '## Baseline exception reasons','', '| Primary reason | Rows |','|---|---:|']
    for reason,n in b.exceptions.exception_reason.value_counts().items(): md.append(f'| {reason} | {n:,} |')
    md += ['', '## Refreshed exception reasons','', '| Primary reason | Rows |','|---|---:|']
    for reason,n in f.exceptions.exception_reason.value_counts().items(): md.append(f'| {reason} | {n:,} |')
    md += ['', '## Scope limits','', '- Every input row receives one primary reason according to the documented precedence; multiple faults can coexist.',
           '- Parsed monetary reconciliation cannot assign a value to missing or malformed amounts; the currency audit counts these separately.',
           '- Two future-sensitive checks are tested independently. Native Excel / Power Query execution is not established by these reports.',
           '- De-duplicating identical UCI line rows is an explicit analytical assumption, not proof that the original rows were erroneous.','']
    (ROOT/"reports/INDEPENDENT_RECONCILIATION.md").write_text('\n'.join(md),encoding='utf-8')
    change_cents=sum(pennies(x) for x in f.customer_features.net_monetary)-sum(pennies(x) for x in b.customer_features.net_monetary)
    moved=int(((transitions.baseline!='NOT_IN_UNIVERSE') & (transitions.refreshed!='NOT_IN_UNIVERSE') & (transitions.baseline!=transitions.refreshed)).sum())
    delta_md=['# Batch refresh delta','',
              'Actual historical UCI invoice-grain data; a baseline plus the held-out December batch. These reports are generated snapshots, not evidence of a native Excel refresh.','',
              f'- Baseline: {len(base):,} invoices, as of 2011-11-30; {len(b.customer_features):,} customers; net GBP {sum(pennies(x) for x in b.customer_features.net_monetary)/100:,.2f}.',
              f'- Held-out batch: {len(batch):,} invoices, 2011-12-01 through 2011-12-09.',
              f'- Combined: {len(full):,} invoices, as of 2011-12-09; {len(f.customer_features):,} customers; net GBP {sum(pennies(x) for x in f.customer_features.net_monetary)/100:,.2f}.',
              f'- Net change: GBP {change_cents/100:,.2f}; customer-universe change: +{new:,} new, -{removed:,} removed; {moved:,} existing customers changed segments.',
              '- Changing as-of also changes recency for existing customers; changes are not attributable only to the new transactions.',
              '- `batch_delta_by_segment.csv` contains all eight segment deltas. `batch_segment_transition_matrix.csv` contains movements including `NOT_IN_UNIVERSE`.','']
    (ROOT/"reports/BATCH_DELTA.md").write_text('\n'.join(delta_md),encoding='utf-8')
    for run,label,suffix in [(b,'Baseline / 30 Nov 2011','baseline'),(f,'After batch / 09 Dec 2011','refreshed')]:
        draw_chart(run.segment_summary,label,'customers',ROOT/f'assets/segment_customers_{suffix}.png')
        draw_chart(run.segment_summary,label,'net',ROOT/f'assets/segment_net_{suffix}.png')
    make_preview(b,f)
    print('Generated independent audit, batch deltas, customer/segment CSVs, four analytical PNGs, and browser preview.')
    print(f'Baseline {len(b.customer_features):,}, net {sum(pennies(x) for x in b.customer_features.net_monetary)/100:,.2f} GBP; refreshed {len(f.customer_features):,}, net {sum(pennies(x) for x in f.customer_features.net_monetary)/100:,.2f} GBP.')


if __name__=='__main__': main()
