"""Sensitivity-guided control selection for OPF on IEEE-30 (pandapower/MATPOWER case30).
Run:  pip install pandapower numpy  &&  python opf_study.py
Writes results.json and dashboard.html (data embedded; just open the HTML)."""
import json, time, pathlib
import numpy as np, pandapower as pp, pandapower.networks as pn

SCALES = [1.0, 1.2, 1.4]      # load multipliers (1.0 = 283.4 MW)
NPART, ITERS = 12, 40         # PSO swarm size / iterations
KS = [2, 4, 8]                # number of ranked non-P controls tested
SHUNT_BUSES = [10, 12, 15, 17, 20, 21, 23, 24, 29]   # 1-based, as in the paper
TAP_TRAFOS = [0, 1, 4, 6]     # 6-9, 6-10, 4-12, 28-27
RAT = {(1,2):130,(1,3):130,(2,4):65,(3,4):130,(2,5):130,(2,6):65,(4,6):90,(5,7):70,(6,7):130,(6,8):32,
 (12,14):32,(12,15):32,(12,16):32,(14,15):16,(16,17):16,(15,18):16,(18,19):16,(19,20):32,(10,20):32,
 (10,17):32,(10,21):32,(10,22):32,(21,22):32,(15,23):16,(22,24):16,(23,24):16,(24,25):16,(25,26):16,
 (25,27):16,(27,29):16,(27,30):16,(29,30):16,(8,28):32,(6,28):32}   # Table VIII of the paper (MVA)

# Table VI/VII of the paper: bus -> (a, b, Pmin, Pmax, Qmin, Qmax, start P, start V)
PAPER = {1: (.00375, 2, 50, 200, -20, 250, 0, 1.05), 2: (.0175, 1.75, 20, 80, -20, 100, 80, 1.04),
         5: (.0625, 1, 15, 50, -15, 80, 50, 1.01), 8: (.00834, 3.25, 10, 35, -15, 60, 20, 1.01),
         11: (.025, 3, 10, 30, -10, 50, 20, 1.05), 13: (.025, 3, 12, 40, -15, 60, 20, 1.05)}

def paper_data(net):
    """Replace pandapower's cost/limits with the paper's generator data."""
    for i, r in net.poly_cost.iterrows():
        b = 1 if r.et == "ext_grid" else int(net.gen.bus[r.element]) + 1
        a, c1 = PAPER[b][:2]; net.poly_cost.loc[i, ["cp2_eur_per_mw2", "cp1_eur_per_mw", "cp0_eur"]] = [a, c1, 0.0]
    for g in net.gen.index:
        _, _, pl, ph, ql, qh, p0, v0 = PAPER[int(net.gen.bus[g]) + 1]
        net.gen.loc[g, ["min_p_mw", "max_p_mw", "min_q_mvar", "max_q_mvar", "p_mw", "vm_pu"]] = [pl, ph, ql, qh, p0, v0]
    _, _, pl, ph, ql, qh, _, v0 = PAPER[1]
    net.ext_grid.loc[0, ["min_p_mw", "max_p_mw", "min_q_mvar", "max_q_mvar", "vm_pu"]] = [pl, ph, ql, qh, v0]

def build(scale):
    net = pn.case_ieee30(); paper_data(net)
    net.load[["p_mw", "q_mvar"]] *= scale
    for t in TAP_TRAFOS:
        net.trafo.loc[t, ["tap_side", "tap_neutral", "tap_min", "tap_max", "tap_step_percent"]] = ["hv", 0, -8, 8, 1.25]
    sh = [pp.create_shunt(net, b - 1, q_mvar=0.0, p_mw=0.0) for b in SHUNT_BUSES]
    C = []  # (name, kind, index, lo, hi, x0)
    for g in net.gen.index:
        C.append((f"Pg{net.gen.bus[g]+1}", "P", g, net.gen.min_p_mw[g], net.gen.max_p_mw[g], net.gen.p_mw[g]))
    C.append(("Vg1", "Vs", 0, .95, 1.1, 1.0))
    for g in net.gen.index: C.append((f"Vg{net.gen.bus[g]+1}", "V", g, .95, 1.1, 1.0))
    for t in TAP_TRAFOS: C.append((f"T{net.trafo.hv_bus[t]+1}-{net.trafo.lv_bus[t]+1}", "T", t, -8, 8, 0))
    for s, b in zip(sh, SHUNT_BUSES): C.append((f"Qsh{b}", "Q", s, 0, 5, 0))
    net._C = C
    fr = net.line.from_bus.values + 1; to = net.line.to_bus.values + 1
    net._rat = np.array([RAT.get((a, b), RAT.get((b, a), np.inf)) for a, b in zip(fr, to)], float)
    net._lb = np.array([b for b in net.bus.index if b not in set(net.gen.bus) | set(net.ext_grid.bus)])
    return net

def apply(net, x):
    for (nm, k, i, lo, hi, _), v in zip(net._C, x):
        if k == "P": net.gen.at[i, "p_mw"] = v
        elif k == "V": net.gen.at[i, "vm_pu"] = v
        elif k == "Vs": net.ext_grid.at[i, "vm_pu"] = v
        elif k == "T": net.trafo.at[i, "tap_pos"] = int(round(v))
        else: net.shunt.at[i, "q_mvar"] = -v   # capacitive injection

def evaluate(net, x):
    apply(net, x)
    try: pp.runpp(net, numba=False)
    except Exception: return 1e9, dict(cost=1e9, vio=99, vm=None)
    vm = net.res_bus.vm_pu.values; lb = net._lb
    dv = np.maximum(0, .95 - vm[lb]) + np.maximum(0, vm[lb] - 1.1)
    rl = net.res_line
    S = np.sqrt(np.maximum(rl.p_from_mw**2 + rl.q_from_mvar**2, rl.p_to_mw**2 + rl.q_to_mvar**2)).values
    ov = np.maximum(0, S / net._rat - 1)
    q = net.res_gen.q_mvar.values
    dq = np.maximum(0, net.gen.min_q_mvar.values - q) + np.maximum(0, q - net.gen.max_q_mvar.values)
    ps = net.res_ext_grid.p_mw.values[0]; dp = max(0, ps - net.ext_grid.max_p_mw[0], net.ext_grid.min_p_mw[0] - ps)
    cost = 0.0
    for _, r in net.poly_cost.iterrows():
        p = (net.res_gen.p_mw[r.element] if r.et == "gen" else net.res_ext_grid.p_mw[r.element])
        cost += r.cp2_eur_per_mw2 * p**2 + r.cp1_eur_per_mw * p + r.cp0_eur
    pen = 1e6*(dv**2).sum() + 2e4*dv.sum() + 1e3*(ov**2).sum() + 2e3*ov.sum() + 50*dq.sum() + 100*dp
    vio = int((dv > 1e-4).sum() + (ov > 1e-3).sum() + (dq > 1e-3).sum() + (dp > 1e-3))
    return cost + pen, dict(cost=cost, vio=vio, vm=vm)

def sensitivity(net, x0):
    """Finite-difference version of S_u = -gx^-1 gu: dV(load buses)/du, scaled to the full control range."""
    _, b = evaluate(net, x0); vm0 = b["vm"][net._lb]
    low = np.argsort(vm0)[:6]
    viol = np.where((vm0 < .95) | (vm0 > 1.1))[0]
    tg = viol if len(viol) else low
    M = np.zeros((len(tg), len(x0)))
    for j, c in enumerate(net._C):
        x = x0.copy(); step = 0.02 * (c[4] - c[3]); x[j] = min(x[j] + step, c[4]) if x[j] + step <= c[4] else x[j] - step
        d = x[j] - x0[j]
        _, r = evaluate(net, x)
        if r["vm"] is not None and d != 0: M[:, j] = (r["vm"][net._lb][tg] - vm0[tg]) / d * (c[4] - c[3])
    evaluate(net, x0)
    return [int(net._lb[t]) + 1 for t in tg], M, b

def pso(f, lo, hi, x0, rng):
    d = len(lo); X = lo + rng.random((NPART, d)) * (hi - lo); X[0] = x0; V = np.zeros_like(X)
    vmax = .2 * (hi - lo); P = X.copy(); Pf = np.array([f(x) for x in X]); g = P[Pf.argmin()].copy(); gf = Pf.min(); hist = [gf]
    for it in range(ITERS):
        w = .9 - .5 * it / ITERS
        V = np.clip(w*V + 2*rng.random(X.shape)*(P - X) + 2*rng.random(X.shape)*(g - X), -vmax, vmax)
        X = np.clip(X + V, lo, hi)
        for i, x in enumerate(X):
            fx = f(x)
            if fx < Pf[i]: Pf[i], P[i] = fx, x.copy()
        if Pf.min() < gf: gf = Pf.min(); g = P[Pf.argmin()].copy()
        hist.append(gf)
    return g, gf, hist

def run_set(net, x0, idx, label, kind, k, seed):
    lo = np.array([net._C[i][3] for i in idx], float); hi = np.array([net._C[i][4] for i in idx], float)
    def f(xs): x = x0.copy(); x[idx] = xs; return evaluate(net, x)[0]
    t = time.time(); g, gf, hist = pso(f, lo, hi, x0[idx], np.random.default_rng(seed))
    x = x0.copy(); x[idx] = g; _, b = evaluate(net, x)
    return dict(label=label, kind=kind, k=k, dims=len(idx), vars=[net._C[i][0] for i in idx], cost=round(b["cost"], 3),
                pen=round(gf, 3), vio=b["vio"], evals=NPART*(ITERS+1), sec=round(time.time()-t, 1),
                hist=[round(h, 2) for h in hist]), b["vm"]

def reference_opf(scale):
    try:
        net = pn.case_ieee30(); paper_data(net); net.load[["p_mw", "q_mvar"]] *= scale
        net.bus["min_vm_pu"], net.bus["max_vm_pu"] = .95, 1.1
        net.gen["controllable"] = True; pp.runopp(net, numba=False)
        return round(float(net.res_cost), 3)
    except Exception: return None

def main():
    here = pathlib.Path(__file__).parent; out = dict(meta=dict(case="IEEE 30-bus (MATPOWER case30 via pandapower)", particles=NPART, iters=ITERS), scenarios=[])
    for sc in SCALES:
        net = build(sc); C = net._C; x0 = np.array([c[5] for c in C], float)
        x0[:5] = np.clip(x0[:5], [c[3] for c in C[:5]], [c[4] for c in C[:5]])
        tg, M, b0 = sensitivity(net, x0)
        score = np.abs(M).sum(0); nonP = [j for j in range(len(C)) if C[j][1] != "P"]
        rank = sorted(nonP, key=lambda j: -score[j]); Pidx = [j for j in range(len(C)) if C[j][1] == "P"]
        rng = np.random.default_rng(7); runs = []; vms = {}
        print(f"load x{sc}: start violations={b0['vio']}, ranking top5={[C[j][0] for j in rank[:5]]}", flush=True)
        for k in KS:
            for kind, pick in (("top", rank[:k]), ("random", list(rng.choice(nonP, k, replace=False)))):
                r, vm = run_set(net, x0, np.array(Pidx + list(pick)), f"{'Sensitivity top' if kind=='top' else 'Random'}-{k}", kind, k, 1 + k)
                runs.append(r); vms[r["label"]] = vm; print("  ", r["label"], r["cost"], "viol", r["vio"], flush=True)
        r, vm = run_set(net, x0, np.arange(len(C)), "All controls", "all", len(nonP), 99); runs.append(r); vms[r["label"]] = vm
        ok = [r for r in runs if r["vio"] == 0]; best = min(ok or runs, key=lambda r: r["cost"] if ok else r["pen"])
        _, bs = evaluate(net, x0)
        out["scenarios"].append(dict(scale=sc, load_mw=round(float(net.load.p_mw.sum()), 1), start=dict(cost=round(bs["cost"], 2), vio=bs["vio"]),
            targets=tg, controls=[c[0] for c in C], matrix=np.round(M, 4).tolist(),
            ranking=[dict(name=C[j][0], score=round(float(score[j]), 4)) for j in rank], runs=runs, ref=reference_opf(sc),
            volt=dict(buses=[int(i) + 1 for i in net._lb], start=np.round(bs["vm"][net._lb], 4).tolist(),
                      best=np.round(vms[best["label"]][net._lb], 4).tolist(), label=best["label"])))
    (here / "results.json").write_text(json.dumps(out))
    tpl = here / "dashboard_template.html"
    if tpl.exists(): (here / "dashboard.html").write_text(tpl.read_text().replace("/*DATA*/null", json.dumps(out)))
    print("Done -> results.json, dashboard.html")

if __name__ == "__main__":
    main()
