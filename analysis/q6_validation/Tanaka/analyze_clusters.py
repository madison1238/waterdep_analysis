import numpy as np
from ovito.io import import_file
from ovito.modifiers import ClusterAnalysisModifier
import matplotlib.pyplot as plt

TRAJ_FILE = "traj_mw_12345.lammpstrj"
OUT_CSV = "clusters_5d.csv"
R_CUT = 3.33
TS = 2.0

T_WATER = 395.0
P_SAT_PA = 4882.1# placeholder
K_B = 1.380649e-23


pipeline = import_file(TRAJ_FILE)
pipeline.modifiers.append(ClusterAnalysisModifier( cutoff=R_CUT,sort_by_size=True))

times, n1_arr,n20_arr, n30_arr, n40_arr = [], [], [], [], []
box_vol_cm3 = None

with open(OUT_CSV, "w") as out:
    out.write("time_ns,N1,N_gt20,N_gt30,N_gt40,imax\n")
    for frame in range(pipeline.source.num_frames):
        data = pipeline.compute(frame)
        if box_vol_cm3 is None:
            box_vol_cm3 = data.cell.volume * 1e-24  # A^3 -> cm^3
            box_vol_m3 = data.cell.volume * 1e-30   # A^3 -> m^3

        t_ns = data.attributes["Timestep"] * TS * 1e-6
        sizes = data.tables["clusters"]["Cluster Size"][:]

        n1 = int(np.sum(sizes == 1))
        n20 = int(np.sum(sizes > 20))
        n30 = int(np.sum(sizes > 30))
        n40 = int(np.sum(sizes > 40))
        imax = int(sizes[0]) 

        times.append(t_ns)
        n1_arr.append(n1)
        n20_arr.append(n20)
        n30_arr.append(n30)
        n40_arr.append(n40)
        out.write(f"{t_ns:.4f},{n1},{n20},{n30},{n40},{imax}\n") 
        if frame % 75 == 0:
            print(f"t={t_ns:5.2f} ns | N1={n1:4d} | N(>20)={n20:2d} | N(>30)={n30:2d} | N(>40)={n40:2d} | i_max={imax:4d}")

times = np.array(times)
n1_arr = np.array(n1_arr)
n20_arr = np.array(n20_arr)
n30_arr = np.array(n30_arr)
n40_arr = np.array(n40_arr)

P1_pa = (n1_arr / box_vol_m3) * K_B * T_WATER
S_arr = P1_pa / P_SAT_PA

fig, (ax1, ax2) = plt.subplots(2, 1,sharex=True,figsize=(6, 7),gridspec_kw={"height_ratios": [1, 1.3], "hspace": 0.0},)

#top panel supersaturation plot
ax1.plot(times, S_arr, "k-", lw=1.2)
ax1.set_ylabel("S")
ax1.tick_params(direction="in", top=True, right=True)

#bottom panel N > i_th 
ax2.plot(times, n20_arr, "k-", lw=1.2, label=r"$i_{\mathrm{th}} = 20$")
ax2.plot(times, n30_arr, "b-", lw=1.2, label=r"$i_{\mathrm{th}} = 30$")
ax2.plot(times, n40_arr, "g-", lw=1.2, label=r"$i_{\mathrm{th}} = 40$")


mask_j = (n20_arr >= 2) & (n20_arr <= 4)
if np.sum(mask_j) >= 2:
    slope_ns, intercept = np.polyfit(times[mask_j], n20_arr[mask_j], 1)
    J_md = (slope_ns * 1e9) / box_vol_cm3  # cm^-3 s^-1
    t_fit = np.linspace(times[mask_j][0], times[mask_j][-1], 50)
    ax2.plot(
        t_fit,
        slope_ns * t_fit + intercept,
        "r--",
        lw=2,
        label=rf"Fit ($J \approx {J_md:.2e}\ \mathrm{{cm}}^{{-3}}\mathrm{{s}}^{{-1}}$)",
    )

    t_start, t_end = times[mask_j][0], times[mask_j][-1]
    S_avg = np.mean(S_arr[mask_j])
    ax1.plot([t_start, t_end], [S_arr[mask_j][0], S_arr[mask_j][-1]], "ro-", ms=5, lw=1.5)
    ax1.text(
        0.5 * (t_start + t_end),
        S_avg * 1.05,
        f"S = {S_avg:.2f}",
        ha="center",
        fontsize=9,
    )

ax2.set_xlabel("t [ns]")
ax2.set_ylabel(r"$N(>i_{\mathrm{th}})$")
ax2.tick_params(direction="in", top=True, right=True)
ax2.legend(frameon=False, fontsize=9)

plt.tight_layout()
plt.savefig("fig1_full.png", dpi=300)
plt.close()

print(f"Saved {OUT_CSV} and fig1_full.png")
