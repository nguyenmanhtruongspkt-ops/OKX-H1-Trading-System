import pandas as pd
import numpy as np

def indicators(df):
    d=df.copy()
    for n in (50,200): d[f"ema{n}"]=d.close.ewm(span=n,adjust=False).mean()
    prev=d.close.shift()
    tr=pd.concat([(d.high-d.low),(d.high-prev).abs(),(d.low-prev).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean()
    d["volavg"]=d.volume.shift().rolling(20).mean()
    return d

def signal(strategy,setup,side,entry,sl,tp,df):
    if not np.isfinite([entry,sl,tp]).all(): return None
    risk=abs(entry-sl)
    if risk<=0 or (side=="LONG" and not (sl<entry<tp)) or (side=="SHORT" and not (tp<entry<sl)): return None
    rr=abs(tp-entry)/risk
    if rr<1.5: return None
    return dict(strategy=strategy,setup=setup,direction=side,entry=round(entry,8),stop_loss=round(sl,8),take_profit=round(tp,8),rr=round(rr,2),candle_ts=int(df.ts.iloc[-1]))

def s1(df):
    d=indicators(df)
    if len(d)<220:return []
    c=d.iloc[-1]; p=d.iloc[-2]; atr=c.atr
    if not np.isfinite(atr) or atr<=0 or c.volavg<=0:return []
    out=[]
    for side,sgn in (("LONG",1),("SHORT",-1)):
        trend=(c.ema50-c.ema200)*sgn>0 and (c.close-c.ema200)*sgn>0
        if not trend:continue
        # Breakout: current close beyond preceding 20-bar extreme.
        level=d.high.iloc[-21:-1].max() if sgn==1 else d.low.iloc[-21:-1].min()
        body=abs(c.close-c.open)/max(c.high-c.low,1e-12)
        if (c.close-level)*sgn>0 and c.volume>=1.5*c.volavg and body>=.6:
            sl=(d.low.iloc[-6:-1].min()-.2*atr) if sgn==1 else (d.high.iloc[-6:-1].max()+.2*atr)
            x=signal("S1","BREAKOUT",side,c.close,sl,c.close+sgn*2*abs(c.close-sl),d)
            if x:out.append(x)
        touched=any((d.low.iloc[-6:-1]-d.ema50.iloc[-6:-1])<=.3*d.atr.iloc[-6:-1]) if sgn==1 else any((d.high.iloc[-6:-1]-d.ema50.iloc[-6:-1])>=-.3*d.atr.iloc[-6:-1])
        confirmed=(c.close-p.high)>0 if sgn==1 else (c.close-p.low)<0
        if touched and confirmed and c.volume>=1.2*c.volavg:
            sl=(d.low.iloc[-6:-1].min()-.2*atr) if sgn==1 else (d.high.iloc[-6:-1].max()+.2*atr)
            x=signal("S1","PULLBACK",side,c.close,sl,c.close+sgn*2*abs(c.close-sl),d)
            if x:out.append(x)
    return out

def pivots(d,k=3):
    hi=[];lo=[]
    # A pivot is known only after k following closed candles.
    for i in range(k,len(d)-k):
        if d.high.iloc[i]>d.high.iloc[i-k:i].max() and d.high.iloc[i]>d.high.iloc[i+1:i+k+1].max():hi.append(i)
        if d.low.iloc[i]<d.low.iloc[i-k:i].min() and d.low.iloc[i]<d.low.iloc[i+1:i+k+1].min():lo.append(i)
    return hi,lo

def s2(df):
    d=indicators(df)
    if len(d)<70:return []
    # Conservative fully-confirmed sweep -> structural break -> retest approximation.
    hi,lo=pivots(d);out=[]
    for side,sgn,points in (("LONG",1,lo),("SHORT",-1,hi)):
        for j in range(max(20,len(d)-13),len(d)-2):
            prior=[i for i in points if i<j]
            if not prior:continue
            level=d.low.iloc[prior[-1]] if sgn==1 else d.high.iloc[prior[-1]]
            sw=d.iloc[j]
            swept=(sw.low<level and sw.close>level) if sgn==1 else (sw.high>level and sw.close<level)
            if not swept:continue
            # CHoCH proxy: close beyond pre-sweep 5-bar opposite extreme with displacement.
            opposite=d.high.iloc[j-5:j].max() if sgn==1 else d.low.iloc[j-5:j].min()
            breaks=[i for i in range(j+1,min(j+7,len(d)-1)) if (d.close.iloc[i]-opposite)*sgn>0 and abs(d.close.iloc[i]-d.open.iloc[i])>=1.2*d.atr.iloc[i]]
            if not breaks:continue
            b=breaks[0]
            # OB proxy: last opposite-direction candle before displacement.
            candidates=[i for i in range(j,b) if (d.close.iloc[i]-d.open.iloc[i])*sgn<0]
            if not candidates:continue
            ob=d.iloc[candidates[-1]]
            last=d.iloc[-1]
            if len(d)-1>b+6:continue
            overlap=last.low<=ob.high and last.high>=ob.low
            confirm=(last.close-last.open)*sgn>0
            extreme=sw.low if sgn==1 else sw.high
            sl=extreme-sgn*.2*last.atr
            if overlap and confirm and (last.close-extreme)*sgn>0:
                x=signal("S2","SWEEP_CHOCH_RETEST",side,last.close,sl,last.close+sgn*2*abs(last.close-sl),d)
                if x:out.append(x)
            break
    return out

def volume_profile(m5):
    # OHLCV approximation: assign each 5m candle volume to its typical price bin.
    if len(m5)<100:return None
    d=m5.copy(); day=pd.to_datetime(d.ts,unit="ms",utc=True).dt.floor("D")
    yesterday=day.max()-pd.Timedelta(days=1)
    x=d[day==yesterday]
    if len(x)<250 or x.volume.sum()<=0:return None
    typical=(x.high+x.low+x.close)/3
    edges=np.linspace(x.low.min(),x.high.max(),51)
    if edges[0]==edges[-1]:return None
    weights=np.histogram(typical,bins=edges,weights=x.volume)[0]
    poc=int(weights.argmax()); selected={poc}; total=weights[poc]
    while total<.7*weights.sum() and len(selected)<len(weights):
        left=min(selected)-1;right=max(selected)+1
        lv=weights[left] if left>=0 else -1;rv=weights[right] if right<len(weights) else -1
        idx=left if lv>=rv else right
        selected.add(idx);total+=weights[idx]
    return float((edges[poc]+edges[poc+1])/2),float(edges[min(selected)]),float(edges[max(selected)+1])

def s3(df,m5):
    if len(df)<4:return []
    profile=volume_profile(m5)
    if profile is None:return []
    poc,val,vah=profile; c=df.iloc[-1];p=df.iloc[-2];q=df.iloc[-3];out=[]
    for side,sgn,boundary in (("LONG",1,val),("SHORT",-1,vah)):
        # Rejection: prior bar crosses boundary and closes back within value.
        reject=(p.low<val and p.close>val and c.close>val) if sgn==1 else (p.high>vah and p.close<vah and c.close<vah)
        if reject:
            sl=(min(p.low,c.low) if sgn==1 else max(p.high,c.high)) - sgn*.001*c.close
            target=poc if (poc-c.close)*sgn>0 else (vah if sgn==1 else val)
            x=signal("S3","VALUE_REJECTION",side,c.close,sl,target,df)
            if x:out.append(x)
        # Acceptance: two previous closes outside, latest candle retests boundary.
        accepted=(q.close>vah and p.close>vah and c.low<=vah and c.close>vah) if sgn==1 else (q.close<val and p.close<val and c.high>=val and c.close<val)
        if accepted:
            sl=(min(c.low,vah) if sgn==1 else max(c.high,val))-sgn*.001*c.close
            x=signal("S3","VALUE_ACCEPTANCE",side,c.close,sl,c.close+sgn*2*abs(c.close-sl),df)
            if x:out.append(x)
    return out
