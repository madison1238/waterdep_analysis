import numpy as np
from ovito.io import import_file
from ovito.modifiers import ClusterAnalysisModifier

TRAJ_FILE = "traj_mw_5d.lammpstrj"
OUT_CSV = "clusters_5d.csv"
R_CUT = 3.33
TS = 2.0

pipeline = import_file(TRAJ_FILE)
pipeline.modifiers.append(ClusterAnalysisModifier( cutoff=R_CUT,sort_by_size=True))

with open(OUT_CSV, "w") as out:
    out.write("time_ns,N1,N_gt20,N_gt30,N_gt40,i_max\n")

    for frame in range(pipeline.source.num_frames):
        data = pipeline.compute(frame)
        step = data.attributes["Timestep"]
        t_ns = step * TS * 1e-6
        sizes = data.tables["clusters"]["Cluster Size"][:]
        n1 = int(np.sum(sizes == 1))
        n20 = int(np.sum(sizes > 20))
        n30 = int(np.sum(sizes > 30))
        n40 = int(np.sum(sizes > 40))
        imax = int(sizes[0]) 

        out.write(f"{t_ns:.4f},{n1},{n20},{n30},{n40},{imax}\n")
        if frame % 75 == 0:
            print(f"t={t_ns:5.2f} ns | N1={n1:4d} | N(>20)={n20:2d} | N(>30)={n30:2d} | i_max={imax:4d}")
print(f"\nSaved to {OUT_CSV}")