
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path


N_TRIALS = 20
NITH_VALUES = [20, 30, 40]

BASE_DIR = Path("sims/5d")

AVERAGE_CSV = "ensemble_average_5d.csv"
RATE_CSV = "ensemble_nucleation_rates_5d.csv"
OUT_PLOT = "ensemble_average_5d.png"

AVERAGE_COLUMNS = [
    "N1",
    "N_gt20",
    "N_gt30",
    "N_gt40",
    "imax",
    "T_water",
    "T_ar",
    "P_water_pa",
    "P_sat_mW_pa",
    "S"
]

N_MIN = 5
N_MAX = 10



trial_data = []
rate_data = []

reference_times = None

for i in range(1, N_TRIALS + 1):

    trial_dir = BASE_DIR / f"sim_{i}"

    cluster_file = trial_dir / "clusters_5d.csv"
    rate_file = trial_dir / "nucleation_rates_5d.csv"

    if not cluster_file.exists():
        raise FileNotFoundError(
            f"Missing cluster file: {cluster_file}"
        )

    if not rate_file.exists():
        raise FileNotFoundError(
            f"Missing nucleation-rate file: {rate_file}"
        )

    df = pd.read_csv(cluster_file)

    times = df["time_ns"].to_numpy()
    if reference_times is None:
        reference_times = times

    elif (
        len(times) != len(reference_times)
        or not np.allclose(times, reference_times)
    ):
        raise ValueError(
            f"Time array mismatch in sim_{i}"
        )

    trial_data.append(df)

    rates = pd.read_csv(rate_file)
    rates["trial"] = i
    rate_data.append(rates)

    print(f"Loaded sim_{i}")


print(f"\nSuccessfully loaded {len(trial_data)} trials.")


ensemble = pd.DataFrame({"time_ns": reference_times})
for column in AVERAGE_COLUMNS:
    values = np.stack([
        df[column].to_numpy()
        for df in trial_data
    ])

    mean = np.mean(values, axis=0)
    std = np.std(values, axis=0, ddof=1)
    sem = std / np.sqrt(N_TRIALS)
    ensemble[f"{column}_mean"] = mean
    ensemble[f"{column}_std"] = std
    ensemble[f"{column}_sem"] = sem


ensemble.to_csv(AVERAGE_CSV, index=False)

print(f"\nSaved {AVERAGE_CSV}")


all_rates = pd.concat(rate_data, ignore_index=True)

rate_summary = []

for ith in NITH_VALUES:

    subset = all_rates[
        all_rates["ith"] == ith
    ]

    rates = subset["J_cm-3_s-1"].dropna().to_numpy()

    if len(rates) == 0:
        print(f"ith={ith}: No valid nucleation rates.")
        continue

    mean_rate = np.mean(rates)

    std_rate = np.std(rates, ddof=1) if len(rates) > 1 else np.nan

    sem_rate = (
        std_rate / np.sqrt(len(rates))
        if len(rates) > 1 else np.nan
    )

    rate_summary.append({
        "ith": ith,
        "N_valid_trials": len(rates),
        "J_mean_cm-3_s-1": mean_rate,
        "J_std_cm-3_s-1": std_rate,
        "J_sem_cm-3_s-1": sem_rate,
        "S_avg_mean": subset["S_avg"].mean(),
        "S_avg_std": subset["S_avg"].std(ddof=1)
    })

    print(
        f"ith={ith:2d} | "
        f"Valid trials={len(rates)}/{N_TRIALS} | "
        f"Mean J={mean_rate:.3e} | "
        f"SEM={sem_rate:.3e} cm^-3 s^-1"
    )


rate_summary_df = pd.DataFrame(rate_summary)

rate_summary_df.to_csv(RATE_CSV, index=False)

print(f"\nSaved {RATE_CSV}")




fig, (ax1, ax2) = plt.subplots(
    2, 1,
    sharex=True,
    figsize=(7, 8),
    gridspec_kw={
        "height_ratios": [1, 1.3],
        "hspace": 0.0
    }
)

times = ensemble["time_ns"].to_numpy()
S_mean = ensemble["S_mean"].to_numpy()
S_sem = ensemble["S_sem"].to_numpy()

ax1.plot(times, S_mean, color="black", lw=1.5)
ax1.fill_between(
    times,
    S_mean - S_sem,
    S_mean + S_sem,
    color="black",
    alpha=0.2,
    linewidth=0
)

ax1.set_ylabel(r"$S$")
ax1.tick_params(direction="in", top=True, right=True)

colors = plt.get_cmap("tab10").colors
for i, ith in enumerate(NITH_VALUES):
    color = colors[i]
    column = f"N_gt{ith}"
    n_mean = ensemble[f"{column}_mean"].to_numpy()
    n_sem = ensemble[f"{column}_sem"].to_numpy()

    rate_row = rate_summary_df[rate_summary_df["ith"] == ith]

    if len(rate_row) > 0:
        mean_rate = rate_row["J_mean_cm-3_s-1"].iloc[0]

        label = (
            rf"$i_{{th}}={ith},\ "
            rf"J={mean_rate:.2e}\ \mathrm{{cm}}^{{-3}}\mathrm{{s}}^{{-1}}$"
        )
    else:
        label = rf"$i_{{th}}={ith}$ (no valid rate)"

    ax2.plot(
        times,
        n_mean,
        color=color,
        lw=1.5,
        label=label
    )

    ax2.fill_between(
        times,
        n_mean - n_sem,
        n_mean + n_sem,
        color=color,
        alpha=0.2,
        linewidth=0
    )
    start_candidates = np.where(n_mean >= N_MIN)[0]

    if len(start_candidates) == 0:
        print(f"ith={ith}: Ensemble population never reaches {N_MIN}.")
        continue

    start_idx = start_candidates[0]

    end_candidates = np.where(n_mean[start_idx + 1:] >= N_MAX)[0]

    if len(end_candidates) == 0:
        print(f"ith={ith}: Ensemble population never reaches {N_MAX}.")
        continue

    end_idx = start_idx + 1 + end_candidates[0]

    fit_indices = np.arange(start_idx, end_idx + 1)

    t_data = times[fit_indices]
    n_data = n_mean[fit_indices]

    slope_ns, intercept = np.polyfit(t_data, n_data, 1)

    t_fit = np.linspace(t_data[0], t_data[-1], 50)
    n_fit = slope_ns * t_fit + intercept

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

ax2.set_xlabel(r"$t$ [ns]")
ax2.set_ylabel(r"$N(>i_{\mathrm{th}})$")
ax2.tick_params(direction="in", top=True, right=True)
ax2.set_ylim(bottom=0)
ax2.legend(frameon=False, fontsize=9, loc="best")

plt.tight_layout()
plt.savefig(OUT_PLOT, dpi=300, bbox_inches="tight")
plt.close()

print(f"\nSaved {OUT_PLOT}")
