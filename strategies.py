import numpy as np
import pandas as pd

def indicators(d):
    x=d.copy()
    for n in (50,200):x[f'ema{n}']=x.close.ewm(span=n,adjust=False).mean()
    prev=x.close.shift()
    tr=pd.concat([x.high-x.low,(x.high-prev).abs(),(x.low-prev).abs()],axis=1).max(axis=1)
    x['atr']=tr.rolling(14).mean()
    x['volavg']=x.volume.shift().rolling(20).mean()
    return x

def make(strategy,setup,side,entry,sl,tp,ts):
    if not np.isfinite([entry,sl,tp]).all():return None
    risk=abs(entry-sl)
    if risk<=0 or (side=='LONG' and not sl<entry<tp) or (side=='SHORT' and not tp<entry<sl):return None
    rr=abs(tp-entry)/risk
    if rr<1.5:return None
    return {'strategy':strategy,'setup':setup,'direction':side,'entry':round(float(entry),8),'stop_loss':round(float(sl),8),'take_profit':round(float(tp),8),'rr':round(float(rr),2),'candle_ts':int(ts)}

def s1(d):
    x=indicators(d); notes=[];out=[]
    if len(x)<220:return out,['insufficient H1 history for EMA200 warmup']
    c=x.iloc[-1];p=x.iloc[-2];atr=c.atr
    if not np.isfinite(atr) or atr<=0 or c.volavg<=0:return out,['invalid ATR or volume baseline']
    for side,sgn in [('LONG',1),('SHORT',-1)]:
        if not ((c.ema50-c.ema200)*sgn>0 and (c.close-c.ema200)*sgn>0):
            notes.append(side+': trend filter failed');continue
        level=x.high.iloc[-21:-1].max() if sgn==1 else x.low.iloc[-21:-1].min()
        body=abs(c.close-c.open)/max(c.high-c.low,1e-12)
        sl=(x.low.iloc[-6:-1].min()-.2*atr) if sgn==1 else (x.high.iloc[-6:-1].max()+.2*atr)
        if (c.close-level)*sgn>0 and c.volume>=1.5*c.volavg and body>=.6:
            z=make('S1','BREAKOUT',side,c.close,sl,c.close+sgn*2*abs(c.close-sl),c.ts)
            if z:out.append(z)
        else:notes.append(side+': breakout price/volume/body filter failed')
        window=x.iloc[-6:-1]
        touch=((window.low-window.ema50)<=.3*window.atr).any() if sgn==1 else ((window.high-window.ema50)>=-.3*window.atr).any()
        confirm=(c.close>p.high) if sgn==1 else (c.close<p.low)
        if touch and confirm and c.volume>=1.2*c.volavg:
            z=make('S1','PULLBACK',side,c.close,sl,c.close+sgn*2*abs(c.close-sl),c.ts)
            if z:out.append(z)
        else:notes.append(side+': pullback touch/confirmation/volume filter failed')
    return out,notes

def pivots(x,k=3):
    hi=[];lo=[]
    for i in range(k,len(x)-k):
        if x.high.iloc[i]>x.high.iloc[i-k:i].max() and x.high.iloc[i]>x.high.iloc[i+1:i+k+1].max():hi.append(i)
        if x.low.iloc[i]<x.low.iloc[i-k:i].min() and x.low.iloc[i]<x.low.iloc[i+1:i+k+1].min():lo.append(i)
    return hi,lo

def s2(d):
    x=indicators(d)
    if len(x)<70:return [],['insufficient history']
    hi,lo=pivots(x);out=[]
    for side,sgn,points in [('LONG',1,lo),('SHORT',-1,hi)]:
        for j in range(max(20,len(x)-13),len(x)-2):
            prior=[i for i in points if i+3<j] # confirmed pivot at sweep time
            if not prior:continue
            level=x.low.iloc[prior[-1]] if sgn==1 else x.high.iloc[prior[-1]]
            sw=x.iloc[j]
            swept=(sw.low<level and sw.close>level) if sgn==1 else (sw.high>level and sw.close<level)
            if not swept:continue
            opposite=x.high.iloc[j-5:j].max() if sgn==1 else x.low.iloc[j-5:j].min()
            breaks=[i for i in range(j+1,min(j+7,len(x)-1)) if (x.close.iloc[i]-opposite)*sgn>0 and abs(x.close.iloc[i]-x.open.iloc[i])>=1.2*x.atr.iloc[i]]
            if not breaks:continue
            b=breaks[0];candidates=[i for i in range(j,b) if (x.close.iloc[i]-x.open.iloc[i])*sgn<0]
            if not candidates or len(x)-1>b+6:continue
            ob=x.iloc[candidates[-1]];last=x.iloc[-1]
            extreme=sw.low if sgn==1 else sw.high
            sl=extreme-sgn*.2*last.atr
            if last.low<=ob.high and last.high>=ob.low and (last.close-last.open)*sgn>0 and (last.close-extreme)*sgn>0:
                z=make('S2','SWEEP_CHOCH_RETEST',side,last.close,sl,last.close+sgn*2*abs(last.close-sl),last.ts)
                if z:out.append(z)
            break
    return out,([] if out else ['no fully confirmed sweep -> displacement -> retest sequence'])

def volume_profile(m5,reference_day):
    if m5.empty:return None
    day=pd.to_datetime(m5.ts,unit='ms',utc=True).dt.floor('D')
    x=m5[day==reference_day]
    if len(x)!=288 or x.volume.sum()<=0:return None
    typical=(x.high+x.low+x.close)/3
    edges=np.linspace(x.low.min(),x.high.max(),51)
    if edges[0]==edges[-1]:return None
    w=np.histogram(typical,bins=edges,weights=x.volume)[0]
    poc=int(w.argmax()); selected={poc};total=w[poc]
    while total<.7*w.sum() and len(selected)<len(w):
        left=min(selected)-1;right=max(selected)+1
        lv=w[left] if left>=0 else -1;rv=w[right] if right<len(w) else -1
        idx=left if lv>=rv else right
        selected.add(idx);total+=w[idx]
    return {'poc':float((edges[poc]+edges[poc+1])/2),'val':float(edges[min(selected)]),'vah':float(edges[max(selected)+1]),'bars':len(x)}

def s3(d,m5):
    if len(d)<4:return [],['insufficient H1 candles'],None
    latest_open=pd.to_datetime(int(d.ts.iloc[-1]),unit='ms',utc=True)
    reference_day=latest_open.floor('D')-pd.Timedelta(days=1)
    profile=volume_profile(m5,reference_day)
    if profile is None:return [],['previous UTC day requires exactly 288 confirmed 5m candles'],None
    poc,val,vah=profile['poc'],profile['val'],profile['vah']
    c,p,q=d.iloc[-1],d.iloc[-2],d.iloc[-3];out=[]
    for side,sgn in [('LONG',1),('SHORT',-1)]:
        reject=(p.low<val and p.close>val and c.close>val) if sgn==1 else (p.high>vah and p.close<vah and c.close<vah)
        if reject:
            sl=(min(p.low,c.low) if sgn==1 else max(p.high,c.high))-sgn*.001*c.close
            target=poc if (poc-c.close)*sgn>0 else (vah if sgn==1 else val)
            z=make('S3','VALUE_REJECTION',side,c.close,sl,target,c.ts)
            if z:out.append(z)
        accepted=(q.close>vah and p.close>vah and c.low<=vah and c.close>vah) if sgn==1 else (q.close<val and p.close<val and c.high>=val and c.close<val)
        if accepted:
            sl=(min(c.low,vah) if sgn==1 else max(c.high,val))-sgn*.001*c.close
            z=make('S3','VALUE_ACCEPTANCE',side,c.close,sl,c.close+sgn*2*abs(c.close-sl),c.ts)
            if z:out.append(z)
    return out,([] if out else ['no valid value rejection/acceptance with RR >=1.5']),profile
