
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from ovito.io import import_file
from ovito.modifiers import ClusterAnalysisModifier



TRAJ_PATTERN = "*.lammpstrj"
TEMP_FILE = "temperatures.dat"
OUT_CSV = "clusters_5d.csv"
OUT_PLOT = "clusters_5d.png"

T_REFERENCE = 395.0  # K
R_CUT = 3.33
TS = 2.0
K_B = 1.380649e-23  


# mW coexistence data from Coe et al. (2022), Table II
MW_T = np.array([
    300, 315, 320, 330, 340, 360, 380, 400,
    406.61, 420, 440, 460, 467.61, 480, 500,
    520, 548.93, 560, 580, 600, 620, 640,
    660, 680, 701.41, 720, 740, 760, 780,
    800, 813.23, 840, 860, 880, 900
])

MW_RHO_V = np.array([
    0.00000040, 0.00000090, 0.00000115, 0.00001859,
    0.00000286, 0.00000695, 0.00001365, 0.00002678,
    0.00003208, 0.00004942, 0.00008410, 0.00013770,
    0.00016647, 0.00021947, 0.00033988, 0.00050635,
    0.00085316, 0.00103351, 0.00143581, 0.00194302,
    0.00264532, 0.00349588, 0.00460569, 0.00604843,
    0.00793510, 0.01004373, 0.01348412, 0.01648059,
    0.02247354, 0.02846648, 0.03445942, 0.04644531,
    0.06442414, 0.08539944, 0.11236768
])

R = 8.314462618       # J/(mol K)
M_MW = 0.018015       # kg/mol
TC_MW = 917.6         # K

def calculate_mw_saturation_pressure(T):
    if T >= TC_MW or T < MW_T.min() or T > MW_T.max():
        return np.nan
    rho_g_cm3 = np.interp(T, MW_T, MW_RHO_V)
    rho_kg_m3 = rho_g_cm3 * 1000.0
    return (rho_kg_m3 / M_MW) * R * T


P_SAT_FIXED = calculate_mw_saturation_pressure(T_REFERENCE)

print(f"Fixed reference temperature: {T_REFERENCE} K")
print(f"Fixed mW saturation pressure: {P_SAT_FIXED:.2f} Pa")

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


temp_df = pd.read_csv(
    TEMP_FILE,
    comment="#",
    sep=r"\s+",
    names=["timestep", "T_water", "T_ar"]
)

temp_df["timestep"] = temp_df["timestep"].astype(int)


pipeline = import_file(TRAJ_FILE)
pipeline.modifiers.append(ClusterAnalysisModifier(cutoff=R_CUT,sort_by_size=True))


rows = []
box_vol_A3 = None


for frame in range(pipeline.source.num_frames):
    data = pipeline.compute(frame)

    timestep = data.attributes["Timestep"]
    t_ns = timestep * TS * 1e-6

    if box_vol_A3 is None:
        box_vol_A3 = data.cell.volume
    
    sizes = np.asarray(data.tables["clusters"]["Cluster Size"][:] )
    n1 = int(np.sum(sizes == 1))
    n20 = int(np.sum(sizes > 20))
    n30 = int(np.sum(sizes > 30))
    n40 = int(np.sum(sizes > 40))
    imax = int(np.max(sizes)) if len(sizes) > 0 else 0

    rows.append({
        "frame": frame,
        "timestep": timestep,
        "time_ns": t_ns,
        "volume_A3": data.cell.volume,
        "N1": n1,
        "N_gt20": n20,
        "N_gt30": n30,
        "N_gt40": n40,
        "imax": imax
    })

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
cluster_df = pd.DataFrame(rows)
df = cluster_df.merge(
    temp_df,
    on="timestep",
    how="left",
    validate="one_to_one"
)

if df["T_water"].isna().any():
    missing = df.loc[
        df["T_water"].isna(), "timestep"
    ].tolist()

    raise ValueError(
        f"Missing temperature measurements for timesteps: {missing[:10]}"
    )


df["volume_m3"] = df["volume_A3"] * 1e-30
# Fixed-reference supersaturation calculation
df["P_water_pa"] = (df["N1"] * K_B * T_REFERENCE / df["volume_m3"])
df["P_sat_mW_pa"] = P_SAT_FIXED
df["S"] = df["P_water_pa"] / df["P_sat_mW_pa"]

df.to_csv(OUT_CSV, index=False)
print(f"\nSaved {OUT_CSV}")


print(
    df[[
        "time_ns",
        "N1",
        "T_water",
        "P_water_pa",
        "P_sat_mW_pa",
        "S"
    ]].head(20).to_string(index=False)
)

fig, (ax1, ax2) = plt.subplots(
    2, 1, figsize=(7, 8), sharex=True
)

# Top panel Supersaturation
ax1.plot(df["time_ns"], df["S"], "r-", lw=1.2,label=r"$S$")
ax1.set_ylabel(r"Supersaturation, $S$")
ax1.tick_params(direction="in", top=True, right=True)
ax1.legend(frameon=False)

# Bottom panel Cluster counts
ax2.plot(df["time_ns"], df["N_gt20"], "k-", lw=1.2,
         label=r"$i_{\mathrm{th}}=20$")
ax2.plot(df["time_ns"], df["N_gt30"], "b-", lw=1.2,
         label=r"$i_{\mathrm{th}}=30$")
ax2.plot(df["time_ns"], df["N_gt40"], "g-", lw=1.2,
         label=r"$i_{\mathrm{th}}=40$")

ax2.set_xlabel("t [ns]")
ax2.set_ylabel(r"$N(>i_{\mathrm{th}})$")
ax2.tick_params(direction="in", top=True, right=True)
ax2.legend(frameon=False)

plt.tight_layout()
plt.savefig(OUT_PLOT, dpi=300)
plt.close()


print(f"Saved {OUT_PLOT}")

# Temperature evolution plot
fig, ax = plt.subplots(figsize=(7, 5))

ax.plot(
    df["time_ns"],
    df["T_water"],
    color="red",
    lw=1.5,
    label="Water"
)

ax.plot(
    df["time_ns"],
    df["T_ar"],
    color="blue",
    lw=1.5,
    label="Argon"
)

ax.axhline(
    y=350,
    color="black",
    linestyle="--",
    lw=1,
    label="Target temperature (350 K)"
)

ax.set_xlabel("t [ns]")
ax.set_ylabel("Temperature [K]")
ax.tick_params(direction="in", top=True, right=True)
ax.legend(frameon=False)

plt.tight_layout()
plt.savefig("temperature_5d.png", dpi=300)
plt.close()

print("Saved temperature_5d.png")
