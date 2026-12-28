
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path



TOTAL_TRIALS = 20
CSV_NAME = "clusters_5d.csv"
OUT_CSV = "ensemble_average_5d.csv"
OUT_PLOT = "ensemble_average_5d.png"
SIMS = Path(f"sims/5d")

AVERAGE_COLUMNS = [
    "N1",
    "N_gt20",
    "N_gt30",
    "N_gt40",
    "imax"
]



trial_data = []
for i in range(1, TOTAL_TRIALS + 1):
    csv_file = SIMS / Path(f"sim_{i}") / CSV_NAME
    if not csv_file.exists():
        print(f"WARNING: Missing {csv_file}")
        continue
    df = pd.read_csv(csv_file)
    trial_data.append(df)
    print(f"Loaded sim_{i}: {len(df)} frames")
if len(trial_data) == 0:
    raise RuntimeError("No trial CSV files were found!")
print(f"\nSuccessfully loaded {len(trial_data)} trials.")


reference_times = trial_data[0]["time_ns"].to_numpy()
for i, df in enumerate(trial_data[1:], start=2):
    current_times = df["time_ns"].to_numpy()
    if len(current_times) != len(reference_times):
        raise ValueError(
            f"sim_{i} has {len(current_times)} frames, "
            f"but the reference has {len(reference_times)}."
        )
    if not np.allclose(current_times, reference_times):
        raise ValueError(
            f"Time points do not match between sim_1 and sim_{i}."
        )

print("All trial time points are aligned.")




combined = {}
for column in AVERAGE_COLUMNS:
    combined[column] = np.stack(
        [df[column].to_numpy() for df in trial_data],
        axis=0
    )

results = {"time_ns": reference_times}
n_trials = len(trial_data)
for column in AVERAGE_COLUMNS:
    values = combined[column]
    mean = np.mean(values, axis=0)
    std = np.std(values, axis=0, ddof=1) if n_trials > 1 else np.zeros_like(mean)
    sem = std / np.sqrt(n_trials)
    results[f"{column}_mean"] = mean
    results[f"{column}_std"] = std
    results[f"{column}_sem"] = sem



ensemble_df = pd.DataFrame(results)
ensemble_df.to_csv(OUT_CSV, index=False)
print(f"\nSaved ensemble data: {OUT_CSV}")



fig, ax = plt.subplots(figsize=(7, 5))
plot_settings = [
    ("N_gt20", "black", r"$i_{\mathrm{th}}=20$"),
    ("N_gt30", "blue", r"$i_{\mathrm{th}}=30$"),
    ("N_gt40", "green", r"$i_{\mathrm{th}}=40$")
]

for column, color, label in plot_settings:

    mean = ensemble_df[f"{column}_mean"].to_numpy()
    sem = ensemble_df[f"{column}_sem"].to_numpy()

    ax.plot(
        reference_times,
        mean,
        color=color,
        lw=1.5,
        label=label
    )

    ax.fill_between(
        reference_times,
        mean - sem,
        mean + sem,
        color=color,
        alpha=0.15
    )

ax.set_xlabel("t [ns]")
ax.set_ylabel(r"$N(>i_{\mathrm{th}})$")

ax.tick_params(direction="in", top=True, right=True)
ax.legend(frameon=False)

plt.tight_layout()
plt.savefig(OUT_PLOT, dpi=300)
plt.close()

print(f"Saved ensemble plot: {OUT_PLOT}")

print("\nEnsemble analysis complete!")
print(f"Trials included: {n_trials}")
print(f"Frames analyzed: {len(reference_times)}")
print(f"Simulation duration: {reference_times[-1]:.3f} ns")
print(f"Saved: {OUT_CSV}")
print(f"Saved: {OUT_PLOT}")
