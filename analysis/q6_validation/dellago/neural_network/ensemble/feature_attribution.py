import sys
import csv
import numpy as np
import torch
import torch.nn.functional as F
import matplotlib.pyplot as plt

from pathlib import Path

from model import NucleationMLP
from dataset import load_datasets

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))


NUM_MODELS = 10
NUM_PERMUTATIONS = 30
RANDOM_SEED = 42

BASE_DIR = Path(__file__).resolve().parent

MODEL_DIR = BASE_DIR / "models"
RESULTS_DIR = BASE_DIR / "results"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

label_map = {
    "nih": r"$n_{Ih}$",
    "Largest Cluster Size (n)": r"$n$",
    "E1": r"$\varepsilon_1$",
    "Radius of Gyration (Rg)": r"$R_g$",
    "nic": r"$n_{Ic}$",
    "E2": r"$\varepsilon_2$",
    "E4": r"$\varepsilon_4$",
    "E5": r"$\varepsilon_5$",
    "Anisotropy (I)": r"$I$",
    "CN Standard Deviation": r"$C_{\sigma}$",
    "E3": r"$\varepsilon_3$",
    "nic/n": r"$n_{Ic}/n$",
    "Voronoi Volume Standard Deviation": r"$V_{\sigma}$",
    "Q4": r"$Q_4$",
    "Q6": r"$Q_6$",
    "E6": r"$\varepsilon_6$",
    "Voronoi Volume": r"$V_{m}$",
    "Coordination Number (CN)": r"$C_{m}$",
    "nih/n": r"$n_{Ih}/n$",
    "Tetrahedrality": r"$\Theta$",
    "Acylindricity (J)": r"$J$",
    "Asphericity (K)": r"$K$"
}

def load_test_data():
    train_loader, validation_loader, test_loader, feature_columns = (load_datasets())

    print(f"Using device: {DEVICE}")
    print(f"Number of features: {len(feature_columns)}")
    print(f"Testing samples: {len(test_loader.dataset)}")

    if len(feature_columns) != 22:
        raise ValueError(
            f"Expected 22 features, received {len(feature_columns)}"
        )

    all_features = []
    all_labels = []
    for features, labels in test_loader:
        all_features.append(features)
        all_labels.append(labels)
    X_test = torch.cat(all_features, dim=0).float().to(DEVICE)
    y_test = torch.cat(all_labels, dim=0).float().reshape(-1).to(DEVICE)
    return X_test, y_test, feature_columns



def load_ensemble(feature_columns):
    models = []
    for model_number in range(1, NUM_MODELS + 1):
        model_path = MODEL_DIR / f"model_{model_number:02d}.pt"
        if not model_path.exists():
            raise FileNotFoundError(
                f"Missing model checkpoint: {model_path}"
            )
        checkpoint = torch.load(
            model_path,
            map_location=DEVICE,
            weights_only=True
        )
        if checkpoint["feature_columns"] != feature_columns:
            raise ValueError(
                f"Feature columns do not match for Model {model_number}"
            )
        model = NucleationMLP(
            input_features=len(feature_columns)
        ).to(DEVICE)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        models.append(model)
        print(f"Loaded Model {model_number}")
    print(f"\nSuccessfully loaded {len(models)} models!")
    return models




def calculate_loss(model, features, labels):
    with torch.inference_mode():
        logits = model(features).reshape(-1)
        loss = F.softplus(-labels * logits).mean()
    return loss.item()


def calculate_feature_attributions( models, X_test, y_test, feature_columns):
    num_features = len(feature_columns)
    num_samples = X_test.shape[0]
    baseline_losses = []

    all_attributions = np.zeros((len(models), num_features, NUM_PERMUTATIONS))
    print("\n========== BASELINE PERFORMANCE ==========")
    for model_number, model in enumerate(models):
        baseline_loss = calculate_loss(model, X_test, y_test)
        baseline_losses.append(baseline_loss)
        print(
            f"Model {model_number + 1}: "
            f"Baseline Loss = {baseline_loss:.6f}"
        )

    print("\n========== FEATURE PERMUTATIONS ==========")

    generator = torch.Generator(device=DEVICE)
    generator.manual_seed(RANDOM_SEED)
    for feature_idx, feature_name in enumerate(feature_columns):
        print(
            f"\nPermuting feature {feature_idx + 1}/"
            f"{num_features}: {feature_name}"
        )

        for permutation_idx in range(NUM_PERMUTATIONS):
            permutation = torch.randperm(
                num_samples,
                generator=generator,
                device=DEVICE
            )
            X_permuted = X_test.clone()
            X_permuted[:, feature_idx] = (X_test[permutation, feature_idx])
            for model_number, model in enumerate(models):
                permuted_loss = calculate_loss(
                    model,
                    X_permuted,
                    y_test
                )
                attribution = (permuted_loss - baseline_losses[model_number])
                all_attributions[
                    model_number,
                    feature_idx,
                    permutation_idx
                ] = attribution

        mean_attribution = np.mean( all_attributions[:, feature_idx, :])
        print(f"Mean attribution: {mean_attribution:.6f}" )
    return all_attributions, np.array(baseline_losses)




def save_attributions(feature_columns, all_attributions):
    model_means = np.mean(all_attributions, axis=2)
    mean_importance = np.mean(model_means, axis=0)
    std_importance = np.std(model_means, axis=0)

    permutation_std = np.mean( np.std(all_attributions, axis=2), axis=0)
    sorted_indices = np.argsort(mean_importance)[::-1]
    output_path = RESULTS_DIR / "feature_attributions.csv"
    with open(output_path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            "Feature",
            "Mean Attribution",
            "Model Standard Deviation",
            "Mean Permutation Standard Deviation"
        ])

        for idx in sorted_indices:
            writer.writerow([
                feature_columns[idx],
                mean_importance[idx],
                std_importance[idx],
                permutation_std[idx]
            ])
    print(f"\nSaved attribution results to: {output_path}")
    return (mean_importance,std_importance,sorted_indices)


def plot_feature_attributions(feature_columns, mean_importance, std_importance, sorted_indices):
    valid_indices = [ idx for idx in sorted_indices if feature_columns[idx] in label_map]
    sorted_features = [feature_columns[idx] for idx in valid_indices]
    sorted_labels = [label_map[feature] for feature in sorted_features]
    sorted_means = mean_importance[valid_indices]
    sorted_stds = std_importance[valid_indices]

    fig, ax = plt.subplots(figsize=(9, 7))
    x_positions = np.arange(len(sorted_features))

    ax.bar(
        x_positions,
        sorted_means,
        yerr=sorted_stds,
        linewidth=1.0,
        capsize=3,
        alpha=0.85
    )

    ax.set_xticks(x_positions)
    ax.set_xticklabels(
        sorted_labels,
        rotation=90,
        ha="right",
        fontsize=15
    )

    ax.set_xlabel("CV", fontsize=20)
    ax.set_ylabel("Attribution", fontsize=20)
    ax.tick_params(axis="y", labelsize=15)

    ax.axhline(y=0, color="black", linewidth=0.8)
    ax.set_axisbelow(True)

    fig.tight_layout()

    output_path = RESULTS_DIR / "feature_attributions.png"
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)

    print(f"Saved attribution plot to: {output_path}")



def main():
    print("\n========== FEATURE ATTRIBUTION ==========\n")
    X_test, y_test, feature_columns = load_test_data()
    models = load_ensemble(feature_columns)
    all_attributions, baseline_losses = (
        calculate_feature_attributions(
            models,
            X_test,
            y_test,
            feature_columns
        )
    )

    mean_importance, std_importance, sorted_indices = (
        save_attributions(
            feature_columns,
            all_attributions
        )
    )

    plot_feature_attributions(
        feature_columns,
        mean_importance,
        std_importance,
        sorted_indices
    )

    print("\n========== FEATURE IMPORTANCE SUMMARY ==========")

    for idx in sorted_indices:
        print(
            f"{feature_columns[idx]:40s} "
            f"{mean_importance[idx]:.6f} "
            f"+/- {std_importance[idx]:.6f}"
        )
    print("\nFeature attribution completed successfully!")

if __name__ == "__main__":
    main()
