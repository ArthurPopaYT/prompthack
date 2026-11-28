exec(open("second_signal.py").read().split("groups = {")[0])
import numpy as np
base=a.copy(); res={d:[] for d in ["66","79","71","60","72","90","33","45"]}
for seed in range(1,31):
    a=base.copy(); a["placebo_end"]=a.groupby(["country","q"]).predicted_end.transform(lambda s: s.sample(frac=1,random_state=seed).values)
    for d in res: res[d].append(lift(a[a.cdiv==d],NEAR)[0])
for d,v in res.items():
    v=np.array(v,dtype=float); print(d, round(np.nanmedian(v),2), round(np.nanpercentile(v,10),2), round(np.nanpercentile(v,90),2))
