# Fin360 | Python 3.10+ | Double-click on Windows with Python installed
import sys, os, math, datetime as dt, subprocess, importlib.util, traceback, json
from pathlib import Path
FIELDS=['Revenue','EBITDA','EBIT','PAT','Operating cash flow','Capex','Assets','Equity','Debt','Cash','Current assets','Current liabilities','Inventory','Receivables','Cost of revenue','Interest expense','Shares']
ALIASES=[['Total Revenue','Operating Revenue'],['EBITDA','Normalized EBITDA'],['EBIT','Operating Income'],['Net Income','Net Income Common Stockholders'],['Operating Cash Flow','Total Cash From Operating Activities'],['Capital Expenditure'],['Total Assets'],['Stockholders Equity','Common Stock Equity'],['Total Debt'],['Cash Cash Equivalents And Short Term Investments','Cash And Cash Equivalents'],['Current Assets'],['Current Liabilities'],['Inventory'],['Accounts Receivable','Receivables'],['Cost Of Revenue'],['Interest Expense'],['Ordinary Shares Number']]
def number(x):
    try:
        x=float(x); return x if math.isfinite(x) else None
    except (ValueError,TypeError): return None
def calc(fn,*xs):
    if any(x is None for x in xs): return None
    try: return number(fn(*xs))
    except (ZeroDivisionError,ValueError,OverflowError): return None
def div(a,b): return calc(lambda x,y:x/y if y>0 else None,a,b)
def sub(a,b): return calc(lambda x,y:x-y,a,b)
def fmt(x,dec=2): return 'N/A' if x is None else f'{x:,.{dec}f}'
def growth(a,b): return calc(lambda x,y:(x/y-1)*100 if y>0 else None,a,b)
def metrics(r,price=None,prev=None):
    g=r.get; p=(prev or {}).get
    avg=lambda k:calc(lambda x,y:(x+y)/2,g(k),p(k)) if prev else g(k)
    pct=lambda a,b:calc(lambda x:x*100,div(a,b))
    fcf=sub(g('Operating cash flow'),g('Capex')); eps=div(g('PAT'),g('Shares')); mc=calc(lambda x,y:x*y,price,g('Shares')); ev=calc(lambda x,y,z:x+y-z,mc,g('Debt'),g('Cash'))
    return {'EBITDA margin %':pct(g('EBITDA'),g('Revenue')),'EBIT margin %':pct(g('EBIT'),g('Revenue')),'Net margin %':pct(g('PAT'),g('Revenue')),'ROE %':pct(g('PAT'),avg('Equity')),'ROA %':pct(g('PAT'),avg('Assets')),'ROCE %':pct(g('EBIT'),sub(avg('Assets'),avg('Current liabilities'))),'Current ratio':div(g('Current assets'),g('Current liabilities')),'Quick ratio':div(sub(g('Current assets'),g('Inventory')),g('Current liabilities')),'Debt / Equity':div(g('Debt'),g('Equity')),'Debt / EBITDA':div(g('Debt'),g('EBITDA')),'Interest coverage':div(g('EBIT'),g('Interest expense')),'Cash conversion':div(g('Operating cash flow'),g('PAT')),'FCF margin %':pct(fcf,g('Revenue')),'Asset turnover':div(g('Revenue'),avg('Assets')),'Inventory days':calc(lambda x:x*365,div(avg('Inventory'),g('Cost of revenue'))),'Receivable days':calc(lambda x:x*365,div(avg('Receivables'),g('Revenue'))),'EPS':eps,'P/E':div(price,eps),'P/B':div(mc,g('Equity')),'EV / EBITDA':div(ev,g('EBITDA')),'FCF yield %':pct(fcf,mc),'Revenue growth %':growth(g('Revenue'),p('Revenue')),'PAT growth %':growth(g('PAT'),p('PAT'))}
def health(m):
    rules=[('EBITDA margin %',lambda x:x>=15,'Low EBITDA margin'),('ROE %',lambda x:x>=12,'Weak return on equity'),('Current ratio',lambda x:x>=1.2,'Liquidity below 1.2x'),('Debt / Equity',lambda x:x<=1,'Elevated leverage'),('Interest coverage',lambda x:x>=3,'Weak interest coverage'),('Cash conversion',lambda x:x>=1,'Profit exceeds operating cash flow'),('FCF margin %',lambda x:x>0,'Non-positive free cash flow'),('Revenue growth %',lambda x:x>=0,'Revenue contracted'),('PAT growth %',lambda x:x>=0,'Profit contracted')]
    valid=[(k,test,msg) for k,test,msg in rules if m.get(k) is not None]; flags=[msg for k,test,msg in valid if not test(m[k])]; return (round(100*(len(valid)-len(flags))/len(valid)) if valid else None,len(valid),flags)
def technical(prices):
    p=[number(x) for x in prices]; p=[x for x in p if x is not None and x>0]
    if not p:return {}
    last=p[-1]; out={'Latest close':last}
    for n in (10,20,50,200):out[f'DMA {n}']=sum(p[-n:])/n if len(p)>=n else None
    out['52-week high (closing)']=max(p[-252:]) if len(p)>=252 else None; out['52-week low (closing)']=min(p[-252:]) if len(p)>=252 else None
    if len(p)>=15:
        changes=[b-a for a,b in zip(p,p[1:])]; up=sum(max(x,0) for x in changes[:14])/14; down=sum(max(-x,0) for x in changes[:14])/14
        for x in changes[14:]:up=(up*13+max(x,0))/14;down=(down*13+max(-x,0))/14
        out['RSI 14']=50 if up==down==0 else 100 if down==0 else 100-100/(1+up/down)
    return out
def valuation(r,rate=.12,growth_rate=.08,terminal=.04):
    if not (rate>terminal>=0 and growth_rate>-1 and rate>0):return None
    # OCF + after-tax interest - capex approximates FCFF if interest paid is in OCF.
    g=r.get; f=calc(lambda o,c,i:o-c+i*.75,g('Operating cash flow'),g('Capex'),g('Interest expense'))
    if f is None or f<=0 or not g('Shares') or g('Shares')<=0 or g('Debt') is None or g('Cash') is None:return None
    flows=[f*(1+growth_rate)**i for i in range(1,6)]; ev=sum(x/(1+rate)**i for i,x in enumerate(flows,1))+flows[-1]*(1+terminal)/(rate-terminal)/(1+rate)**5
    return (ev-g('Debt')+g('Cash'))/g('Shares')
def original_sample():
    rows=[]
    for i,y in enumerate((2022,2023,2024,2025,2026)):
        vals=[1000+200*i,200+32*i,160+25*i,105+15*i,140-5*i,70+15*i,1450+150*i,800+80*i,350+40*i,110+10*i,480+20*i,350+30*i,110+10*i,150+25*i,650+140*i,28+4*i,10]
        rows.append(dict(zip(FIELDS,[x*1e7 for x in vals]),Year=f'{y}-03-31'))
    prices=[45+i*.08+3*math.sin(i/12) for i in range(280)]
    return dict(name='Fin360 Sample Industries (fictional)',symbol='DEMO',sector='Industrial manufacturing (illustrative)',industry='Industrial products',currency='INR',rows=rows,tech=technical(prices),price=prices[-1],source='Synthetic demonstration data — NOT a listed company',peers=[('Demo Peer A',12,0.9,6),('Demo Peer B',15,1.2,8)],profile='Fictional demonstration. No company guidance is available.')
def original_yahoo(symbol):
    import yfinance as yf
    t=yf.Ticker(symbol); info=t.info or {}; frames=[t.income_stmt,t.cashflow,t.balance_sheet]; dates=sorted(set(c for df in frames for c in df.columns))[-5:]; rows=[]
    def get(names,d):
        for df in frames:
            if d not in df.columns:continue
            for n in names:
                if n in df.index:
                    v=number(df.loc[n,d]);
                    if v is not None:return v
        return None
    for d in dates:
        r={k:get(a,d) for k,a in zip(FIELDS,ALIASES)}; r['Year']=str(d.date()); r['Capex']=abs(r['Capex']) if r['Capex'] is not None else None; r['Interest expense']=abs(r['Interest expense']) if r['Interest expense'] is not None else None
        if r['Revenue'] is not None or r['Assets'] is not None:rows.append(r)
    h=t.history(period='2y',auto_adjust=False); tech=technical(h['Close'].tolist()) if not h.empty else {}; price=tech.get('Latest close');
    if not h.empty and len(h)>=252:
        tech['52-week high (intraday)']=number(h['High'].tail(252).max());tech['52-week low (intraday)']=number(h['Low'].tail(252).min())
    if not rows:raise ValueError('No usable annual statements returned by Yahoo Finance for '+symbol)
    if rows[-1]['Shares'] is None:rows[-1]['Shares']=number(info.get('sharesOutstanding'))
    currency=info.get('financialCurrency') or info.get('currency') or 'Unknown'; quote=info.get('currency')
    if quote and currency!=quote:price=None
    return dict(name=info.get('longName') or symbol,symbol=symbol,sector=info.get('sector') or 'Unknown',industry=info.get('industry') or 'Unknown',currency=currency,quote_currency=quote or currency,close_date=str(h.index[-1].date()) if not h.empty else None,rows=rows,tech=tech,price=price,source=f'Yahoo Finance | {dt.datetime.now():%Y-%m-%d %H:%M} local | latest close {str(h.index[-1].date()) if not h.empty else "unavailable"}',profile=info.get('longBusinessSummary') or 'Business description unavailable.',peers=[])
def lookup(q):
    import yfinance as yf
    result=yf.Search(q,max_results=30,news_count=0).quotes
    return [(x.get('symbol',''),x.get('longname') or x.get('shortname') or x.get('symbol','')) for x in result if x.get('symbol','').endswith(('.NS','.BO'))]
PEERS={'Technology':['TCS.NS','INFY.NS','HCLTECH.NS','WIPRO.NS','TECHM.NS'],'Financial Services':['HDFCBANK.NS','ICICIBANK.NS','SBIN.NS','AXISBANK.NS','KOTAKBANK.NS'],'Energy':['RELIANCE.NS','ONGC.NS','BPCL.NS','IOC.NS'],'Consumer Defensive':['HINDUNILVR.NS','ITC.NS','NESTLEIND.NS','BRITANNIA.NS'],'Healthcare':['SUNPHARMA.NS','DRREDDY.NS','CIPLA.NS','DIVISLAB.NS'],'Basic Materials':['TATASTEEL.NS','JSWSTEEL.NS','HINDALCO.NS','VEDL.NS'],'Consumer Cyclical':['MARUTI.NS','TATAMOTORS.NS','M&M.NS','BAJAJ-AUTO.NS'],'Industrials':['LT.NS','SIEMENS.NS','ABB.NS','BEL.NS'],'Communication Services':['BHARTIARTL.NS','IDEA.NS','INDUSTOWER.NS'],'Utilities':['NTPC.NS','POWERGRID.NS','TATAPOWER.NS'],'Real Estate':['DLF.NS','GODREJPROP.NS','OBEROIRLTY.NS']}
def peer_data(symbols,sector):
    import yfinance as yf
    out=[]
    for s in symbols:
        try:
            i=yf.Ticker(s).info; actual=i.get('sector'); out.append((s+' | '+str(actual or 'sector unknown'),number(i.get('trailingPE')),number(i.get('priceToBook')),number(i.get('enterpriseToEbitda'))))
        except Exception:out.append((s+' | unavailable',None,None,None))
    return out
def original_sections(d,rate=.12,g=.08,t=.04):
    rows=d['rows']; r=rows[-1]; m=metrics(r,d['price'],rows[-2] if len(rows)>1 else None); score,n,flags=health(m); financial='financial' in d['sector'].lower(); v=None if financial else valuation(r,rate,g,t); price=d['price']; gap=growth(v,price); status='Unavailable' if gap is None else ('Undervalued on assumptions' if gap>10 else 'Overvalued on assumptions' if gap<-10 else 'Near estimated fair value'); scale=1e7 if d['currency']=='INR' else 1e6; unit=d['currency']+(' crore' if scale==1e7 else ' million');
    out={}
    out['Financial trends']=[['Metric ('+unit+')']+[x['Year'] for x in rows]]+[[k]+[fmt(calc(lambda a:a/scale,x.get(k))) for x in rows] for k in FIELDS if k!='Shares']
    out['Ratios']=[['Ratio']+[x['Year'] for x in rows]]
    allm=[metrics(x,price if i==len(rows)-1 else None,rows[i-1] if i else None) for i,x in enumerate(rows)]
    out['Ratios'] += [[k]+[fmt(a[k]) for a in allm] for k in m]
    out['Risk & outlook']=[['Indicator','Observation'],['Health score', 'Not applicable to financial firms' if financial else f'{score if score is not None else "N/A"}/100; {n}/9 checks available'],['Flags','Sector-specific assessment required' if financial else '; '.join(flags) or 'No flags among available checks'],['Revenue growth',fmt(m['Revenue growth %'])+' %'],['PAT growth',fmt(m['PAT growth %'])+' %'],['Cash conversion',fmt(m['Cash conversion'])+' x'],['Analytical outlook','Revenue and profit trends are historical, not management guidance. '+('Review flagged areas before extrapolating performance.' if flags else 'Monitor sustainability of operating performance.')],['Management guidance','Not retrieved. Consult latest earnings release and investor presentation.'],['Business profile',d['profile']],['Data source',d['source']]]
    out['Valuation']=[['Item','Value'],['Latest close',fmt(price)],['Intrinsic value (DCF proxy)',fmt(v)],['Upside / downside %',fmt(gap)],['Classification',status],['Discount rate / growth / terminal growth',f'{rate:.1%} / {g:.1%} / {t:.1%}'],['Method','5-year FCFF proxy: OCF less capex plus interest x 75%; terminal perpetuity; subtract debt, add cash; divide by shares. Assumes interest paid is included in OCF.'],['Caution','Not suitable for banks/financial firms. Historical cash flow and assumed 25% tax; not investment advice.'],['Sensitivity: discount rate','Value per share']]+[[f'{rr:.1%}',fmt(None if financial else valuation(r,rr,g,t))] for rr in (rate-.02,rate,rate+.02)]
    out['Technicals']=[['Level','Price','Close vs level %','Interpretation']]+[[k,fmt(x),fmt(growth(d['tech'].get('Latest close'),x)), 'Potential support' if x is not None and d['tech'].get('Latest close',0)>x else 'Potential resistance' if x is not None and d['tech'].get('Latest close',0)<x else 'At level / unavailable'] for k,x in d['tech'].items() if k!='RSI 14']
    out['Peers']=[['Company / sector','P/E','P/B','EV/EBITDA'],[d['symbol']+' (subject)',fmt(m['P/E']),fmt(m['P/B']),fmt(m['EV / EBITDA'])]]+[[a,fmt(b),fmt(c),fmt(e)] for a,b,c,e in d['peers']]
    import statistics
    out['Peers'].append(['Selected peer median']+[fmt(statistics.median(vals)) if vals else 'N/A' for vals in [[p[i] for p in d['peers'] if p[i] is not None and p[i]>0 and (d['symbol']=='DEMO' or p[0].endswith(' | '+d['sector']))] for i in (1,2,3)]])
    med=out['Peers'][-1][1:]
    for label,key,median in zip(('P/E','P/B','EV/EBITDA'),('P/E','P/B','EV / EBITDA'),med):
        try: delta=growth(m[key],float(median.replace(',','')))
        except (ValueError,TypeError): delta=None
        out['Peers'].append([label+' premium / discount vs median',fmt(delta)+' %','',''])
    return out

DISCLAIMER="For stock analysis, education and information only. Not a recommendation to buy, sell or hold securities. Verify data independently. Valuations are model estimates, not price targets."
PEER_HEADERS=['Company','Market cap INR Cr','Price INR','52w high','52w low','P/E','PEG','Debt/equity','Promoter %','Pledged %','FII %','DII %','Intrinsic INR','P/B','EV/EBITDA']
METRICS=['Revenue','EBITDA','PAT','Operating cash flow']
def sample():
    d=original_sample();d['close_date']='2026-06-15';d['quote_currency']='INR';d['ttm']={k:(v*1.08 if isinstance(v,(int,float)) else v) for k,v in d['rows'][-1].items()};d['ttm']['Year']='TTM (demo)';d['peer_detail']=[[f'Fictional peer {i}',fmt(50000/i),fmt(100*i),fmt(130*i),fmt(75*i),fmt(15+i),fmt(1+i/10),fmt(.3+i/10),'N/A','N/A','N/A','N/A','N/A',fmt(2+i/10),fmt(8+i)] for i in range(1,6)];d['actions']=[['2026-06-15','Dividend','2.50','2026-06-15','Fictional ex-date'],['2025-07-10','Bonus','1:1','2025-07-10','Fictional example']];d['news']=[['Demo','Illustrative news only: capacity expansion','No live article']];d['deals']=[['2026-06-01','Bulk','Fictional Investor A','BUY','1.20','12.00','Demo only']];d['announcements']=[['2026-06-01','Illustrative results announcement','Demo only']];return d

def yahoo(symbol):
    import yfinance as yf
    d=original_yahoo(symbol); t=yf.Ticker(symbol)
    try:
        frames=[t.quarterly_income_stmt,t.quarterly_cashflow]; r={'Year':'TTM'}
        for k,aliases in zip(FIELDS,ALIASES):
            if k not in METRICS:continue
            r[k]=None
            for frame in frames:
                for a in aliases:
                    if a not in frame.index:continue
                    x=frame.loc[a].sort_index().tail(4); vals=[number(v) for v in x]
                    if len(vals)==4 and all(v is not None for v in vals) and all(65<=(b-a).days<=115 for a,b in zip(x.index,x.index[1:])):r[k]=sum(vals);r['Year']='TTM '+str(x.index[-1].date());break
                if r[k] is not None:break
        d['ttm']=r
    except Exception:d['ttm']={'Year':'TTM unavailable'}
    try:
        d['actions']=[[str(date.date()),'Dividend',fmt(number(v)),str(date.date()),'Yahoo Finance; declaration date unavailable'] for date,v in t.dividends.tail(20).items()]
        d['actions'] += [[str(date.date()),'Split / possible bonus',fmt(number(v)),str(date.date()),'Yahoo Finance; verify action type with exchange'] for date,v in t.splits.tail(20).items()]
        d['actions'].sort(reverse=True)
    except Exception:pass
    try:
        d['news']=[]
        for item in t.news[:20]:
            c=item.get('content',item);url=c.get('canonicalUrl') or c.get('clickThroughUrl') or {};d['news'].append([str(c.get('pubDate') or ''),c.get('title',''),url.get('url','') if isinstance(url,dict) else str(url)])
    except Exception:pass
    return d

def peer_research(symbols,sector):
    import yfinance as yf
    result=[]
    for symbol in dict.fromkeys(symbols):
        try:
            t=yf.Ticker(symbol);i=t.info
            if i.get('sector')!=sector or i.get('currency')!='INR':continue
            mc=number(i.get('marketCap'))
            if mc is None:continue
            val=None
            if 'financial' not in sector.lower():
                try:val=valuation(original_yahoo(symbol)['rows'][-1])
                except Exception:pass
            de=number(i.get('debtToEquity')); vals=[mc/1e7,number(i.get('currentPrice')),number(i.get('fiftyTwoWeekHigh')),number(i.get('fiftyTwoWeekLow')),number(i.get('trailingPE')),number(i.get('pegRatio') or i.get('trailingPegRatio')),None if de is None else de/100,None,None,None,None,val,number(i.get('priceToBook')),number(i.get('enterpriseToEbitda'))];result.append((mc,[symbol]+[fmt(v) for v in vals]))
        except Exception:continue
    return [r for _,r in sorted(result,key=lambda a:a[0],reverse=True)[:5]]

def closing_label(d):
    price=number(d.get('tech',{}).get('Latest close'))
    if price is None:return 'Closing price: N/A'
    currency=d.get('quote_currency',d.get('currency','Unknown'))
    date=d.get('close_date') or 'date unavailable'
    return f"Close: {currency} {fmt(price)} ({date}{' | demo' if d.get('symbol')=='DEMO' else ''})"

def action_table(d):
    rows=[['Date','Action','Amount or ratio','UOM','Ex-date','Source / caveat']]
    for date,kind,amount,ex,source in d.get('actions') or [['N/A','N/A','N/A','N/A','No data returned']]:
        unit=(d.get('quote_currency',d.get('currency','Unknown'))+' / share') if kind=='Dividend' else 'Bonus shares : existing shares' if kind=='Bonus' else 'New shares / old share' if 'Split' in kind else 'N/A'
        rows.append([date,kind,amount,unit,ex,source])
    return rows

def sections(d,rate=.12,g=.08,t=.04):
    out=original_sections(d,rate,g,t);r=d['rows'][-1];m=metrics(r,d['price'],d['rows'][-2] if len(d['rows'])>1 else None);v=None if 'financial' in d['sector'].lower() else valuation(r,rate,g,t);rsi=d['tech'].get('RSI 14');zone='Unavailable' if rsi is None else 'Overbought (>=70)' if rsi>=70 else 'Oversold (<=30)' if rsi<=30 else 'Neutral (30–70)';
    summary=[['Research item','Observation'],['Company',d['name']],['Source',d['source']],['Revenue growth',fmt(m.get('Revenue growth %'))+' %'],['Profit growth',fmt(m.get('PAT growth %'))+' %'],['Cash conversion',fmt(m.get('Cash conversion'))+' x'],['Model fair value',fmt(v)],['RSI',fmt(rsi)+' | '+zone],['Analytical outlook','Review growth sustainability, cash conversion, leverage and valuation assumptions. Historical data is not management guidance.'],['Disclaimer',DISCLAIMER]]
    out={'Overview research':summary,**out};rows=d['rows'][-5:]+([d['ttm']] if d.get('ttm') else []);scale=1e7 if d['currency']=='INR' else 1e6
    out['Performance trends']=[['Metric ('+d['currency']+(' Cr' if scale==1e7 else ' Mn')+')']+[x['Year'] for x in rows]]+[[k]+[fmt(calc(lambda x:x/scale,r.get(k))) for r in rows] for k in METRICS]
    out['RSI momentum']=[['Indicator','Reading'],['Wilder RSI (14)',fmt(rsi)],['Zone',zone],['Interpretation','Momentum indicator only; overbought or oversold is not a reversal or trading signal.']]
    out['Sector leaders']=[['Scope','Coverage'],['Universe','Selected sector candidates ranked by market cap; not full sector coverage. 80% coverage cannot be verified.'],['Missing ownership','Promoter, pledge, FII and DII require official shareholding filings.'],['Fair value','Default DCF assumptions; unavailable for financial firms or insufficient data.']]
    # Transpose to make all metrics readable in reports.
    peers=d.get('peer_detail',[]);out['Peer metrics']=[['Metric']+[x[0] for x in peers]]+[[k]+[x[i] for x in peers] for i,k in enumerate(PEER_HEADERS) if i] if peers else [['Status','Detail'],['Not loaded','Use Compare peers.']]
    out['Bulk and block deals']=[['Date','Type','Party','Side','Volume Mn','Value INR Cr','Source']]+d.get('deals',[['N/A','N/A','N/A','N/A','N/A','N/A','Official exchange feed not integrated; see NSE bulk/block deals page.']]);
    out['Corporate actions']=[['Date','Action','Amount or ratio','Ex-date','Source / caveat']]+(d.get('actions') or [['N/A','N/A','N/A','N/A','No data returned']]);out['Announcements']=[['Date','Title','Source']]+d.get('announcements',[['N/A','Official filings not integrated','https://www.nseindia.com/companies-listing/corporate-filings-announcements']]);out['News']=[['Date','Headline','Source URL']]+(d.get('news') or [['N/A','No news returned','Yahoo Finance']]);out['Corporate actions']=action_table(d);out['Overview research'].insert(3,['Closing price',closing_label(d)]);
    for name in ('Peers','Sector leaders','Peer metrics','Announcements'):out.pop(name,None)
    return out

def excel_load(path):
    import openpyxl
    w=openpyxl.load_workbook(path,data_only=True); s=w['Financials'] if 'Financials' in w.sheetnames else w.active; data=list(s.values); headers=list(data[0]);
    if 'Year' not in headers or 'Revenue' not in headers:raise ValueError('Use the supplied template: Year and Revenue headers required; amounts in full INR, not crores.')
    rows=[]
    for line in data[1:]:
        a=dict(zip(headers,line)); y=a.get('Year');
        if y is None:continue
        r={k:number(a.get(k)) for k in FIELDS}; r['Year']=str(y)[:10];
        for k in ('Capex','Interest expense'):
            if r[k] is not None:r[k]=abs(r[k])
        rows.append(r)
    if not rows:raise ValueError('No financial rows found')
    rows.sort(key=lambda x:x['Year']); return dict(name=Path(path).stem,symbol='UPLOAD',sector='Unspecified',industry='Unspecified',currency='INR',rows=rows,tech={},price=None,source='User supplied Excel; full INR units assumed',profile='No published management guidance supplied.',peers=[])
def template(path):
    import openpyxl
    w=openpyxl.Workbook(); s=w.active;s.title='Financials';s.append(['Year']+FIELDS)
    for r in sample()['rows']:s.append([r['Year']]+[r[k] for k in FIELDS])
    w.save(path)
def original_export(path,d,sec):
    ext=Path(path).suffix.lower()
    if ext=='.xlsx':
        import openpyxl
        from openpyxl.styles import Font,PatternFill,Alignment
        w=openpyxl.Workbook();w.remove(w.active)
        for name,rows in sec.items():
            s=w.create_sheet(name);s.append([d['name']]);
            for row in rows:s.append(row)
            for cell in s[2]:cell.fill=PatternFill('solid',fgColor='176B87');cell.font=Font(color='FFFFFF',bold=True)
            s.freeze_panes='B3'
            for col in s.columns:s.column_dimensions[col[0].column_letter].width=min(65,max(18,max(len(str(c.value or '')) for c in col)+2))
            for row in s.iter_rows(min_row=3):
                for c in row:c.alignment=Alignment(wrap_text=True,vertical='top')
                s.row_dimensions[row[0].row].height=max(18,15*max(math.ceil(len(str(c.value or ''))/55) for c in row))
        w.save(path)
    elif ext=='.docx':
        from docx import Document
        w=Document();w.add_heading('Fin360 | Equity research',0);w.add_paragraph(d['name']+' | '+d['source'])
        for name,rows in sec.items():
            w.add_heading(name,1); table=w.add_table(rows=0,cols=len(rows[0]));table.style='Light Shading Accent 1'
            for row in rows:
                for c,x in zip(table.add_row().cells,row):c.text=str(x)
        w.save(path)
    elif ext=='.pdf':
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib import colors
        from xml.sax.saxutils import escape
        st=getSampleStyleSheet(); story=[Paragraph('Fin360 | Equity research',st['Title']),Paragraph(escape(d['name']+' | '+d['source']),st['BodyText'])]
        for name,rows in sec.items():
            story.append(Paragraph(escape(name),st['Heading2'])); cells=[[Paragraph(escape(str(x)),st['BodyText']) for x in row] for row in rows]; widths=[150]+[(360-150)/(len(rows[0])-1)]*(len(rows[0])-1) if len(rows[0])>1 else [360]; tab=Table(cells,colWidths=widths,repeatRows=1);tab.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.lightblue),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.whitesmoke,colors.white]),('BOTTOMPADDING',(0,0),(-1,-1),6)]));story.extend([tab,Spacer(1,10)])
        SimpleDocTemplate(path).build(story)
    else:raise ValueError('Choose .xlsx, .docx or .pdf')
def export(path,d,sec):
    if Path(path).suffix.lower()!='.pptx':return original_export(path,d,sec)
    from pptx import Presentation
    from pptx.util import Inches,Pt
    from pptx.dml.color import RGBColor
    p=Presentation();p.slide_width=Inches(13.33);p.slide_height=Inches(7.5)
    slide=p.slides.add_slide(p.slide_layouts[0]);slide.shapes.title.text='Fin360 PRO | Equity research';slide.placeholders[1].text=d['name']+'\n'+DISCLAIMER
    for name,rows in sec.items():
        for start in range(1,len(rows),6):
            slide=p.slides.add_slide(p.slide_layouts[5]);slide.shapes.title.text=name
            chunk=[rows[0]]+rows[start:start+6];table=slide.shapes.add_table(len(chunk),len(chunk[0]),Inches(.4),Inches(1.5),Inches(12.5),Inches(5.1)).table
            for i,row in enumerate(chunk):
                for j,x in enumerate(row):
                    cell=table.cell(i,j);cell.text=str(x);cell.fill.solid();cell.fill.fore_color.rgb=RGBColor.from_string('165DAD' if i==0 else 'E9F3FC' if i%2 else 'FFFFFF')
                    for para in cell.text_frame.paragraphs:
                        para.font.size=Pt(11 if len(row)>5 else 15);para.font.color.rgb=RGBColor.from_string('FFFFFF' if i==0 else '16324A')
    p.save(path)
def bootstrap():
    packages={'PyQt6':'PyQt6','yfinance':'yfinance','openpyxl':'openpyxl','docx':'python-docx','reportlab':'reportlab','pptx':'python-pptx'}; missing=[p for mod,p in packages.items() if importlib.util.find_spec(mod) is None]
    if missing:
        if getattr(sys,'frozen',False):raise RuntimeError('Bundled dependencies missing')
        import tkinter as tk
        from tkinter import messagebox
        root=tk.Tk();root.title('Fin360 | First run');root.geometry('500x130');tk.Label(root,text='Installing required libraries. Internet access is required.',wraplength=450).pack(pady=20);root.update()
        proc=subprocess.Popen([sys.executable.replace('pythonw.exe','python.exe'),'-m','pip','install',*missing],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def check():
            if proc.poll() is None:root.after(300,check)
            else:root.quit()
        root.after(300,check);root.mainloop();root.destroy()
        if proc.returncode:raise RuntimeError('Dependency installation failed. Check internet access and run pip install '+' '.join(missing))
        importlib.invalidate_caches()
def gui():
    from PyQt6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QComboBox,QTabWidget,QTableWidget,QTableWidgetItem,QFileDialog,QMessageBox,QHeaderView,QDoubleSpinBox,QScrollArea,QFrame
    from PyQt6.QtCore import Qt,QThread,pyqtSignal
    from PyQt6.QtGui import QColor,QPainter,QPen,QFont
    class Job(QThread):
        done=pyqtSignal(object); failed=pyqtSignal(str)
        def __init__(self,fn):super().__init__();self.fn=fn
        def run(self):
            try:self.done.emit(self.fn())
            except Exception as e:self.failed.emit(str(e))
    class Trend(QWidget):
        def __init__(self,d,key,color):super().__init__();self.d=d;self.key=key;self.color=color;self.setMinimumHeight(220)
        def paintEvent(self,event):
            p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.fillRect(self.rect(),QColor('#ffffff'));rows=self.d['rows'][-5:]+([self.d['ttm']] if self.d.get('ttm') else []);scale=1e7 if self.d['currency']=='INR' else 1e6;values=[calc(lambda x:x/scale,r.get(self.key)) for r in rows];lo=min([0]+[v for v in values if v is not None]);hi=max([0]+[v for v in values if v is not None]);span=hi-lo or 1;w=self.width();h=self.height();space=(w-70)/len(rows); y=lambda v:int(35+(hi-v)/span*(h-90));base=y(0);p.setPen(QColor('#334155'));p.drawText(15,20,self.key+' | '+self.d['currency']+(' Cr' if scale==1e7 else ' Mn'));p.drawLine(35,base,w-15,base);prev=None
            for i,(r,v) in enumerate(zip(rows,values)):
                x=int(35+(i+.5)*space);bw=int(min(55,space*.45));p.setPen(QColor('#334155'));p.drawText(x-35,h-15,r['Year'] if len(r['Year'])<14 else r['Year'][:14]);
                if v is None:p.drawText(x-12,base-8,'N/A');prev=None;continue
                yy=y(v);p.fillRect(x-bw//2,min(yy,base),bw,max(1,abs(base-yy)),QColor(self.color));p.drawText(x-30,max(32,yy-5),fmt(v,0));p.setPen(QPen(QColor('#f59e0b'),3));
                if prev:p.drawLine(prev[0],prev[1],x,yy)
                p.drawEllipse(x-3,yy-3,6,6);prev=(x,yy)
    class Window(QMainWindow):
        def __init__(self):
            super().__init__();self.setWindowTitle('Fin360 PRO 2.1 | Equity Intelligence');self.resize(1250,800);self.d=None;self.job=None
            root=QWidget();self.setCentralWidget(root);self.layout=QVBoxLayout(root);self.layout.setContentsMargins(24,18,24,18);self.layout.setSpacing(12)
            title=QLabel('Fin360 PRO   /   EQUITY INTELLIGENCE');title.setObjectName('hero');self.layout.addWidget(title);self.layout.addWidget(QLabel('Financial statements  •  Valuation  •  Technical analysis  •  Market intelligence'))
            line=QHBoxLayout();self.query=QLineEdit();self.query.setPlaceholderText('Type 3+ letters or ticker (e.g. TCS, RELIANCE.NS, 500325.BO)');line.addWidget(self.query,3);self.search=self.button('Find company',self.find);line.addWidget(self.search);self.matches=QComboBox();self.matches.setEditable(True);self.matches.setMinimumWidth(230);line.addWidget(self.matches,2);self.go=self.button('Analyze',self.analyze);line.addWidget(self.go);line.addWidget(self.button('Load Sample Company',lambda:self.display(sample())));self.layout.addLayout(line);self.query.returnPressed.connect(self.find)
            self.timer=None
            from PyQt6.QtCore import QTimer
            self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.find);self.query.textEdited.connect(lambda x:self.timer.start(850) if len(x.strip())>=3 else self.timer.stop())
            bar=QHBoxLayout();bar.addWidget(self.button('Import Excel',self.load));bar.addWidget(self.button('Excel template',self.make_template));bar.addWidget(self.button('Export report',self.save));bar.addStretch();self.status=QLabel('Ready');bar.addWidget(self.status);self.layout.addLayout(bar)
            self.company=QLabel();self.company.setObjectName('company');self.company.setWordWrap(True);self.layout.addWidget(self.company);self.source=QLabel();self.source.setWordWrap(True);self.source.setTextFormat(Qt.TextFormat.PlainText);self.company.setTextFormat(Qt.TextFormat.PlainText);self.layout.addWidget(self.source); disclaimer=QLabel(DISCLAIMER);disclaimer.setWordWrap(True);disclaimer.setStyleSheet('background:#fff1c2;color:#854d0e;padding:8px;border-radius:7px;');self.layout.addWidget(disclaimer)
            self.tabs=QTabWidget();self.tabs.setUsesScrollButtons(True);self.layout.addWidget(self.tabs,1);self.display(sample())
        def button(self,text,fn):b=QPushButton(text);b.clicked.connect(fn);return b
        def work(self,fn,done):
            if self.job and self.job.isRunning():return
            self.status.setText('Working…');self.search.setEnabled(False);self.go.setEnabled(False);self.job=Job(fn);self.job.done.connect(done);self.job.failed.connect(lambda e:QMessageBox.warning(self,'Fin360',e));self.job.finished.connect(self.finish);self.job.start()
        def finish(self):self.status.setText('Ready');self.search.setEnabled(True);self.go.setEnabled(True)
        def find(self):
            q=self.query.text().strip();
            if len(q)<3:return
            def done(items):
                self.matches.clear();
                for s,n in items:self.matches.addItem(s+' — '+n,s)
                if not items:self.matches.setEditText(q.upper());self.status.setText('No matches; enter ticker manually')
            self.work(lambda:lookup(q),done)
        def analyze(self):
            s=self.matches.currentText().split(' — ')[0].strip().upper() or self.query.text().strip().upper();
            if not s:return
            if not s.endswith(('.NS','.BO')):s+='.NS'
            self.work(lambda:yahoo(s),self.display)
        def load(self):
            p,_=QFileDialog.getOpenFileName(self,'Import financials','','Excel (*.xlsx)');
            if p:
                try:self.display(excel_load(p))
                except Exception as e:QMessageBox.warning(self,'Import error',str(e))
        def make_template(self):
            p,_=QFileDialog.getSaveFileName(self,'Save Excel template','Fin360_template.xlsx','Excel (*.xlsx)');
            if p:
                try:template(p)
                except Exception as e:QMessageBox.warning(self,'Error',str(e))
        def save(self):
            p,f=QFileDialog.getSaveFileName(self,'Export report','Fin360_report','Excel (*.xlsx);;Word (*.docx);;PDF (*.pdf);;PowerPoint (*.pptx)');
            if p:
                try:
                    if not Path(p).suffix:p+=f[f.index('*.')+1:f.index(')')]
                    export(p,self.d,self.sec);QMessageBox.information(self,'Export','Report saved successfully.')
                except Exception as e:QMessageBox.warning(self,'Export error',str(e))
        def table(self,rows):
            t=QTableWidget(len(rows)-1,len(rows[0]));t.setHorizontalHeaderLabels([str(x) for x in rows[0]]);t.setAlternatingRowColors(True);t.setWordWrap(True)
            from PyQt6.QtWidgets import QAbstractItemView
            t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);t.verticalHeader().hide();t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            for i,row in enumerate(rows[1:]):
                for j,v in enumerate(row):t.setItem(i,j,QTableWidgetItem(str(v)))
            t.resizeRowsToContents();return t
        def display(self,d):
            self.d=d;self.company.setText(d['name']+'   |   '+d['sector']+'   |   '+closing_label(d));self.source.setText(d['source']+'   •   '+d['industry']);self.tabs.clear();self.sec=sections(d);r=d['rows'][-1];m=metrics(r,d['price'],d['rows'][-2] if len(d['rows'])>1 else None);score,n,flags=health(m);unit=1e7 if d['currency']=='INR' else 1e6
            page=QWidget();l=QVBoxLayout(page);cards=QHBoxLayout()
            for i,(k,v) in enumerate([('Revenue',fmt(calc(lambda x:x/unit,r.get('Revenue')))),('EBITDA',fmt(calc(lambda x:x/unit,r.get('EBITDA')))),('PAT',fmt(calc(lambda x:x/unit,r.get('PAT')))),('Operating cash flow',fmt(calc(lambda x:x/unit,r.get('Operating cash flow')))),('Health score','N/A' if 'financial' in d['sector'].lower() or score is None else str(score)+'/100')]):
                c=QFrame();c.setStyleSheet('QFrame{background:'+['#e0f2fe','#ccfbf1','#fef3c7','#ede9fe','#dcfce7'][i]+';border-radius:12px;}');a=QVBoxLayout(c);a.addWidget(QLabel(k));val=QLabel(v);val.setObjectName('metric');a.addWidget(val);a.addWidget(QLabel(d['currency']+(' crore' if unit==1e7 else ' million') if i<4 else f'{n}/9 tests available'));cards.addWidget(c)
            l.addLayout(cards);l.addWidget(QLabel('Annual financial performance | '+r['Year']));summary=QLabel('  •  '.join(str(x[0])+': '+str(x[1]) for x in self.sec['Overview research'][4:10]));summary.setWordWrap(True);summary.setStyleSheet('background:#e0f2fe;padding:12px;border-radius:8px;');l.addWidget(summary);l.addWidget(QLabel('Financial performance | orange line connects reported values'));
            for key,color in zip(METRICS,['#2563eb','#0d9488','#9333ea','#db2777']):l.addWidget(Trend(d,key,color))
            l.addStretch();scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(page);self.tabs.addTab(scroll,'Overview')
            for name,rows in self.sec.items():
                if name=='Valuation':
                    panel=QWidget();vl=QVBoxLayout(panel);inputs=QHBoxLayout();spins=[]
                    for label,value in [('Discount rate %',12),('5-year growth %',8),('Terminal growth %',4)]:
                        inputs.addWidget(QLabel(label));s=QDoubleSpinBox();s.setRange(0,60);s.setValue(value);spins.append(s);inputs.addWidget(s)
                    holder=self.table(rows);vl.addLayout(inputs);vl.addWidget(holder)
                    def refresh():
                        rate,g,t=[x.value()/100 for x in spins];self.sec=sections(self.d,rate,g,t);new=self.table(self.sec['Valuation']);old=vl.itemAt(1).widget();vl.replaceWidget(old,new);old.deleteLater()
                    inputs.addWidget(self.button('Recalculate',refresh));self.tabs.addTab(panel,name)
                else:self.tabs.addTab(self.table(rows),name)
        def closeEvent(self,event):
            if self.job and self.job.isRunning():QMessageBox.information(self,'Fin360','A data request is still running. Close after it finishes.');event.ignore()
            else:event.accept()
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet('''QWidget{background:#f4f7fb;color:#16324a;font-family:Segoe UI;font-size:13px;} QLabel{background:transparent;} QLabel#hero{background:#dbeafe;padding:12px;border-radius:10px;font-size:29px;font-weight:800;color:#075985;} QLabel#company{font-size:20px;font-weight:700;} QLabel#metric{font-size:24px;font-weight:700;color:#075985;} QPushButton{background:#087eaa;color:white;border:0;border-radius:7px;padding:10px 13px;font-weight:600;} QPushButton:hover{background:#0e7490;} QPushButton:disabled{background:#94a3b8;} QLineEdit,QComboBox,QDoubleSpinBox{background:white;border:1px solid #cbd5e1;border-radius:6px;padding:8px;} QTabWidget::pane{border:1px solid #dbe5ef;background:white;} QTabBar::tab{background:#e2e8f0;padding:12px 16px;margin-right:3px;border-top-left-radius:6px;border-top-right-radius:6px;} QTabBar::tab:selected{background:#6d28d9;color:white;} QTableWidget{background:white;alternate-background-color:#edf6fc;gridline-color:#dbe5ef;} QHeaderView::section{background:#176b87;color:white;padding:9px;border:0;font-weight:bold;}''');w=Window();w.show();sys.exit(app.exec())
if __name__=='__main__':
    try:bootstrap();gui()
    except Exception as e:
        log=Path.home()/'Fin360_error.log';log.write_text(traceback.format_exc(),encoding='utf8')
        try:
            import tkinter as tk
            from tkinter import messagebox
            r=tk.Tk();r.withdraw();messagebox.showerror('Fin360 startup error',str(e)+'\nLog: '+str(log));r.destroy()
        except Exception:print(traceback.format_exc())
