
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

T_REFERENCE = 350.0  # K
R_CUT = 3.33
TS = 2.0
K_B = 1.380649e-23  

NITH_VALUES = [ 20, 30, 40]

#range used for nucleation-rate fitting
N_MIN = 5
N_MAX = 10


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
    nith_counts = {ith: int(np.sum(sizes > ith)) for ith in NITH_VALUES}
    imax = int(np.max(sizes)) if len(sizes) > 0 else 0

    row = {
    "frame": frame,
    "timestep": timestep,
    "time_ns": t_ns,
    "volume_A3": data.cell.volume,
    "N1": n1,
    "imax": imax
    }
    for ith, count in nith_counts.items():
        row[f"N_gt{ith}"] = count
    rows.append(row)

    if frame % 75 == 0:
        print(
            f"Frame {frame:4d} | "
            f"t={t_ns:6.2f} ns | "
            f"N1={n1:4d} | "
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



# Plot supersaturation and cluster populations
fig, (ax1, ax2) = plt.subplots(
    2, 1,
    sharex=True,
    figsize=(7, 8),
    gridspec_kw={
        "height_ratios": [1, 1.3],
        "hspace": 0.0
    }
)

times = df["time_ns"].to_numpy()
S_arr = df["S"].to_numpy()

colors = plt.get_cmap("tab10").colors
ax1.plot(
    times,
    S_arr,
    color="black",
    lw=1.2
)

ax1.set_ylabel(r"$S$")
ax1.tick_params(direction="in", top=True, right=True)
box_vol_cm3 = df["volume_A3"].iloc[0] * 1e-24
rate_results = []
for i, ith in enumerate(NITH_VALUES):
    color = colors[i % len(colors)]
    column = f"N_gt{ith}"
    n_arr = df[column].to_numpy()
    start_candidates = np.where(n_arr >= N_MIN)[0]
    if len(start_candidates) == 0:
        print(f"ith={ith}: Population never reaches {N_MIN}.")
        ax2.plot(
            times,
            n_arr,
            color=color,
            lw=1.2,
            label=rf"$i_{{th}}={ith}$ (no fit)"
        )
        continue

    start_idx = start_candidates[0]

    end_candidates = np.where(n_arr[start_idx + 1:] >= N_MAX)[0]
    if len(end_candidates) == 0:
        print(f"ith={ith}: Population never reaches {N_MAX}.")
        ax2.plot(
            times,
            n_arr,
            color=color,
            lw=1.2,
            label=rf"$i_{{th}}={ith}$ (no fit)"
        )
        continue

    end_idx = start_idx + 1 + end_candidates[0]

    fit_indices = np.arange(start_idx, end_idx + 1)
    t_data = times[fit_indices]
    n_data = n_arr[fit_indices]
    slope_ns, intercept = np.polyfit(
        t_data,
        n_data,
        1
    )

    J_md = slope_ns * 1e9 / box_vol_cm3

    S_avg = np.mean(S_arr[fit_indices])

    t_fit = np.linspace(
        t_data[0],
        t_data[-1],
        50
    )

    n_fit = slope_ns * t_fit + intercept
    ax2.plot(
        times,
        n_arr,
        color=color,
        lw=1.2,
        label=rf"$i_{{th}}={ith},\ J={J_md:.2e}$ cm$^{{-3}}$s$^{{-1}}$"
    )
    ax2.plot(
        t_fit,
        n_fit,
        color="red",
        linestyle="--",
        lw=1.5
    )
    ax2.plot(
    [t_data[0], t_data[-1]],
    [n_fit[0], n_fit[-1]],
    linestyle="none",
    marker="o",
    markersize=7,
    markerfacecolor="none",
    markeredgecolor="red",
    markeredgewidth=1.5
)

    rate_results.append({
        "ith": ith,
        "J_cm-3_s-1": J_md,
        "slope_clusters_ns": slope_ns,
        "t_start_ns": t_data[0],
        "t_end_ns": t_data[-1],
        "N_start": n_data[0],
        "N_end": n_data[-1],
        "S_avg": S_avg,
        "n_fit_points": len(fit_indices)
    })

    print(
        f"ith={ith} | "
        f"J={J_md:.3e} cm^-3 s^-1 | "
        f"interval={t_data[0]:.3f}-{t_data[-1]:.3f} ns | "
        f"N={n_data[0]} to {n_data[-1]} | "
        f"S_avg={S_avg:.3f}"
    )


ax2.set_xlabel(r"$t$ [ns]")
ax2.set_ylabel(r"$N(>i_{\mathrm{th}})$")
ax2.tick_params(direction="in", top=True, right=True)
ax2.set_ylim(bottom=0)
ax2.legend(
    frameon=False,
    fontsize=9,
    loc="best"
)

plt.tight_layout()
plt.savefig(OUT_PLOT, dpi=300, bbox_inches="tight")
plt.close()

rate_df = pd.DataFrame(rate_results)
rate_df.to_csv("nucleation_rates_5d.csv", index=False)

print(f"\nSaved {OUT_PLOT}")
print("Saved nucleation_rates_5d.csv")
