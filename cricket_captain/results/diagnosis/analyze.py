import json, statistics as st, sys
rows=[json.loads(l) for l in open(sys.argv[1])]
live=[r for r in rows if 0.02<r["value_rules"]<0.98]
P=lambda x: 100*x
print(f"positions {len(rows)}, live (rules win chance 2-98%) {len(live)}")
s=[r for r in rows if r["source"]=="search"]
print(f"\nSEARCH LABELS ({len(s)} of {len(rows)} = {len(s)/len(rows):.0%}): as the training labeller produces them")
cl=[P(r["claimed_gain"]) for r in s]; rt=[P(r["retest_gain"]) for r in s]
print(f"  claimed gain  mean {st.mean(cl):+.2f} points")
print(f"  retest gain   mean {st.mean(rt):+.2f} ± {st.stdev(rt)/len(rt)**.5:.2f} points (1000 fresh playouts each)")
print(f"  retest > 0: {sum(g>0 for g in rt)}/{len(rt)};  retest < 0: {sum(g<0 for g in rt)}/{len(rt)};  retest > 2 SE: {sum(r['retest_gain']>2*r['retest_se'] for r in s)}/{len(s)}")
print(f"  typical retest SE {P(st.median(r['retest_se'] for r in s)):.2f} points; claimed SE {P(st.median(r['claimed_se'] for r in s)):.2f}")
o=[P(r["oracle_gain"]) for r in live]
print(f"\nHEADROOM (live positions, cross-fitted: best of all candidates on 300 playouts, re-measured on 1000 fresh)")
print(f"  oracle gain over rules: mean {st.mean(o):+.3f} ± {st.stdev(o)/len(o)**.5:.3f} points per decision; oracle picks the rules call {sum(r['oracle_is_rules'] for r in live)/len(live):.0%}")
for k in ("bowling","batting","new_batter"):
    x=[P(r["oracle_gain"]) for r in live if r["kind"]==k]
    if x: print(f"    {k:10s} n {len(x):3d}  {st.mean(x):+.3f} ± {st.stdev(x)/len(x)**.5:.3f}")
sp=[P(r["rank_spread"]) for r in live]
print(f"  stakes: best-minus-worst candidate (300 playouts) median {st.median(sp):.1f} points, mean {st.mean(sp):.1f}")
