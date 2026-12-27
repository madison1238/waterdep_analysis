import numpy as np
from ovito.io import import_file
from ovito.modifiers import ClusterAnalysisModifier
import matplotlib.pyplot as plt

TRAJ_FILE = "traj_mw_12345.lammpstrj"
OUT_CSV = "clusters_5d.csv"
R_CUT = 3.33
TS = 2.0

pipeline = import_file(TRAJ_FILE)
pipeline.modifiers.append(ClusterAnalysisModifier( cutoff=R_CUT,sort_by_size=True))

times, n20_arr, n30_arr, n40_arr = [], [], [], []
box_vol_cm3 = None

with open(OUT_CSV, "w") as out:
    out.write("time_ns,N_gt20,N_gt30,N_gt40\n")
    for frame in range(pipeline.source.num_frames):
        data = pipeline.compute(frame)
        if box_vol_cm3 is None:
            box_vol_cm3 = data.cell.volume * 1e-24  # A^3 -> cm^3

        t_ns = data.attributes["Timestep"] * TS * 1e-6
        sizes = data.tables["clusters"]["Cluster Size"][:]

        n1 = int(np.sum(sizes == 1))
        n20 = int(np.sum(sizes > 20))
        n30 = int(np.sum(sizes > 30))
        n40 = int(np.sum(sizes > 40))
        imax = int(sizes[0]) 

        times.append(t_ns)
        n20_arr.append(n20)
        n30_arr.append(n30)
        n40_arr.append(n40)
        out.write(f"{t_ns:.4f},{n1},{n20},{n30},{n40},{imax}\n") 
        if frame % 75 == 0:
            print(f"t={t_ns:5.2f} ns | N1={n1:4d} | N(>20)={n20:2d} | N(>30)={n30:2d} | i_max={imax:4d}")

times = np.array(times)
n20_arr = np.array(n20_arr)
n30_arr = np.array(n30_arr)
n40_arr = np.array(n40_arr)

# plot Fig. 1 bottom panel
fig, ax = plt.subplots(figsize=(6, 4.5))

ax.plot(times, n20_arr, "k-", lw=1.2, label=r"$i_{\mathrm{th}} = 20$")
ax.plot(times, n30_arr, "b-", lw=1.2, label=r"$i_{\mathrm{th}} = 30$")
ax.plot(times, n40_arr, "g-", lw=1.2, label=r"$i_{\mathrm{th}} = 40$")

# Fit nucleation rate J from the linear region N(>20) between 2 and 4
mask_j = (n20_arr >= 2) & (n20_arr <= 4)
if np.sum(mask_j) >= 2:
    slope_ns, intercept = np.polyfit(times[mask_j], n20_arr[mask_j], 1)
    J_md = (slope_ns * 1e9) / box_vol_cm3  # cm^-3 s^-1
    t_fit = np.linspace(times[mask_j][0], times[mask_j][-1], 50)
    ax.plot(
        t_fit,
        slope_ns * t_fit + intercept,
        "r--",
        lw=2,
        label=rf"Fit ($J \approx {J_md:.2e}\ \mathrm{{cm}}^{{-3}}\mathrm{{s}}^{{-1}}$)",
    )

ax.set_xlabel("t [ns]")
ax.set_ylabel(r"$N(>i_{\mathrm{th}})$")
ax.legend(frameon=False, fontsize=9)

plt.tight_layout()
plt.savefig("fig1_clusters.png", dpi=300)
plt.close()

print(f"Saved {OUT_CSV} and fig1_clusters.png")