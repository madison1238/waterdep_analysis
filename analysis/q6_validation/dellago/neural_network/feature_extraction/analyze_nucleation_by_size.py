
import pandas as pd
import matplotlib.pyplot as plt

df = pd.read_csv("combined_dataset.csv")
print("Total trajectories:", len(df))
print("\nOutcome counts:")
print(df["outcome"].value_counts())

print("\nChecking initial cluster sizes...")
print(
    "Largest Cluster Size vs initial_n mismatches:",
    (df["Largest Cluster Size (n)"] != df["initial_n"]).sum()
)

bins = [10, 20, 30, 40, 50, 61]
labels = ["10-19", "20-29", "30-39", "40-49", "50-60"]

df["size_bin"] = pd.cut(
    df["initial_n"],
    bins=bins,
    labels=labels,
    right=False
)

summary = pd.crosstab(
    df["size_bin"],
    df["outcome"]
)

for outcome in ["nucleated", "melted"]:
    if outcome not in summary.columns:
        summary[outcome] = 0

summary = summary[["nucleated", "melted"]]

summary["total"] = summary["nucleated"] + summary["melted"]
summary["nucleation_rate"] = (
    summary["nucleated"] / summary["total"] * 100
)
summary["melting_rate"] = (
    summary["melted"] / summary["total"] * 100
)

print("\n" + "=" * 65)
print("NUCLEATION / MELTING BY INITIAL CLUSTER SIZE")
print("=" * 65)
print(summary.round(2).to_string())

summary.to_csv("nucleation_by_size.csv")
plt.figure(figsize=(9, 5))
plt.bar(summary.index.astype(str),summary["nucleation_rate"])
plt.xlabel("Initial Largest Ice Cluster Size")
plt.ylabel("Nucleation Rate (%)")
plt.title("Nucleation Probability by Initial Cluster Size")
plt.ylim(0, 100)
plt.grid(axis="y", alpha=0.3)

plt.tight_layout()
plt.savefig("nucleation_by_size.png", dpi=300)
plt.show()

print("\nSaved:")
print("  nucleation_by_size.csv")
print("  nucleation_by_size.png")
