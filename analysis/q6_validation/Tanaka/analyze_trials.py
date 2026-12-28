
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
from ovito.io import import_file
from ovito.modifiers import ClusterAnalysisModifier



TRAJ_PATTERN = "*.lammpstrj"
OUT_CSV = "clusters_5d.csv"
OUT_PLOT = "clusters_5d.png"

R_CUT = 3.33
TS = 2.0  


trajectory_files = sorted(Path(".").glob(TRAJ_PATTERN))
if len(trajectory_files) == 0:
    raise FileNotFoundError("No .lammpstrj trajectory found!")
if len(trajectory_files) > 1:
    raise RuntimeError(
        f"Found multiple trajectories: {trajectory_files}. "
        "Please specify which one to analyze."
    )
TRAJ_FILE = str(trajectory_files[0])
print(f"Analyzing: {TRAJ_FILE}")



pipeline = import_file(TRAJ_FILE)
pipeline.modifiers.append(ClusterAnalysisModifier(cutoff=R_CUT,sort_by_size=True))



times = []
n1_arr = []
n20_arr = []
n30_arr = []
n40_arr = []
imax_arr = []

box_vol_A3 = None
with open(OUT_CSV, "w") as out:
    out.write(
        "frame,timestep,time_ns,volume_A3,"
        "N1,N_gt20,N_gt30,N_gt40,imax\n"
    )

    for frame in range(pipeline.source.num_frames):
        data = pipeline.compute(frame)

        if box_vol_A3 is None:
            box_vol_A3 = data.cell.volume
        timestep = data.attributes["Timestep"]
        t_ns = timestep * TS * 1e-6

        sizes = np.asarray(data.tables["clusters"]["Cluster Size"][:] )
        n1 = int(np.sum(sizes == 1))
        n20 = int(np.sum(sizes > 20))
        n30 = int(np.sum(sizes > 30))
        n40 = int(np.sum(sizes > 40))
        imax = int(np.max(sizes)) if len(sizes) > 0 else 0

        times.append(t_ns)
        n1_arr.append(n1)
        n20_arr.append(n20)
        n30_arr.append(n30)
        n40_arr.append(n40)
        imax_arr.append(imax)

        out.write(
            f"{frame},{timestep},{t_ns:.6f},{data.cell.volume:.6f},"
            f"{n1},{n20},{n30},{n40},{imax}\n"
        )

        if frame % 75 == 0:
            print(
                f"Frame {frame:4d} | "
                f"t={t_ns:6.2f} ns | "
                f"N1={n1:4d} | "
                f"N(>20)={n20:3d} | "
                f"N(>30)={n30:3d} | "
                f"N(>40)={n40:3d} | "
                f"i_max={imax:4d}"
            )


times = np.array(times)
n1_arr = np.array(n1_arr)
n20_arr = np.array(n20_arr)
n30_arr = np.array(n30_arr)
n40_arr = np.array(n40_arr)
imax_arr = np.array(imax_arr)


fig, ax = plt.subplots(figsize=(7, 5))
ax.plot( times, n20_arr,"k-", lw=1.2,label=r"$i_{\mathrm{th}} = 20$")

ax.plot(times, n30_arr,"b-", lw=1.2,label=r"$i_{\mathrm{th}} = 30$")

ax.plot(times, n40_arr,"g-", lw=1.2,label=r"$i_{\mathrm{th}} = 40$")

ax.set_xlabel("t [ns]")
ax.set_ylabel(r"$N(>i_{\mathrm{th}})$")
ax.tick_params(direction="in", top=True, right=True)
ax.legend(frameon=False, fontsize=9)

plt.tight_layout()
plt.savefig(OUT_PLOT, dpi=300)
plt.close()


print("\nAnalysis complete!")
print(f"Trajectory: {TRAJ_FILE}")
print(f"Frames analyzed: {len(times)}")
print(f"Simulation duration: {times[-1]:.3f} ns")
print(f"Box volume: {box_vol_A3:.2f} A^3")
print(f"Largest cluster observed: {np.max(imax_arr)}")
print(f"Saved: {OUT_CSV}")
print(f"Saved: {OUT_PLOT}")
