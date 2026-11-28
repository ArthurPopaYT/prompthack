exec(open("second_signal.py").read().split("groups = {")[0])
rows=[]
for d in ["66","79","71","60","72","90","33","45"]:
    sub=a[a.cdiv==d]; ln,hn=lift(sub,NEAR); lf,_=lift(sub,FAR)
    rows.append(dict(div=d,awards=len(sub),lift_near=ln,lift_far=lf,hits=hn))
t=pd.DataFrame(rows); print(t.to_string(index=False)); t.to_csv("lift_by_category.csv",index=False)
