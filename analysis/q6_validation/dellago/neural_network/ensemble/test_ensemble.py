import sys
import csv
from pathlib import Path

import torch
import torch.nn.functional as F
import numpy as np
import matplotlib.pyplot as plt

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from model import NucleationMLP
from dataset import load_datasets

NUM_MODELS = 10
THRESHOLD = 0.5

BASE_DIR = Path(__file__).resolve().parent

MODEL_DIR = BASE_DIR / "models"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

def load_test_data():
    train_loader, validation_loader, test_loader, feature_columns = (
        load_datasets()
    )
    print(f"Using device: {DEVICE}")
    print(f"Number of features: {len(feature_columns)}", flush=True)
    print(f"Testing samples: {len(test_loader.dataset)}", flush=True)

    return test_loader, feature_columns




def load_ensemble(feature_columns):
    models = []
    for model_number in range(1, NUM_MODELS + 1):
        model_path = (MODEL_DIR /f"model_{model_number:02d}.pt")
        if not model_path.exists():
            raise FileNotFoundError(f"Missing model checkpoint: {model_path}")
        checkpoint = torch.load(
            model_path,
            map_location=DEVICE,
            weights_only=True
        )
        if checkpoint["feature_columns"] != feature_columns:
            raise ValueError(f"Feature columns do not match for Model {model_number}")
        model = NucleationMLP(input_features=len(feature_columns)).to(DEVICE)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        models.append(model)
        print(
            f"Loaded Model {model_number} | "
            f"Best Validation Loss: "
            f"{checkpoint['validation_loss']:.6f}"
        )
    print(f"\nSuccessfully loaded {len(models)} models!")
    return models



def test_ensemble(models, test_loader):
    all_labels = []
    all_model_probabilities = []
    all_model_losses = []
    with torch.no_grad():
        for features, labels in test_loader:
            features = features.to(DEVICE)
            labels = labels.to(DEVICE).float()
            batch_probabilities = []
            batch_losses = []
            for model in models:
                logits = model(features).reshape(-1)
                probabilities = torch.sigmoid(logits)
                loss = F.softplus(-labels * logits).mean()
                batch_probabilities.append(probabilities.cpu().numpy())
                batch_losses.append(loss.item())
            batch_probabilities = np.stack(batch_probabilities,axis=0)
            all_labels.extend(labels.cpu().numpy())
            all_model_probabilities.append(batch_probabilities)
            all_model_losses.append(batch_losses)
    labels = np.array(all_labels).astype(int)

    model_probabilities = np.concatenate(all_model_probabilities,axis=1)

    ensemble_probabilities = np.mean(model_probabilities,axis=0)

    prediction_std = np.std(model_probabilities, axis=0)

    model_losses = np.mean(all_model_losses,axis=0)
    epsilon = 1e-7
    clipped_probabilities = np.clip(ensemble_probabilities,epsilon,1 - epsilon)

    actual_binary = (labels == 1).astype(float)

    ensemble_loss = -np.mean(actual_binary * np.log(clipped_probabilities)+ (1 - actual_binary) * np.log(1 - clipped_probabilities))

    return (
        labels,
        model_probabilities,
        ensemble_probabilities,
        prediction_std,
        model_losses,
        ensemble_loss
    )


def calculate_auc(labels, probabilities):
    actual = (labels == 1).astype(int)
    positives = np.sum(actual == 1)
    negatives = np.sum(actual == 0)
    if positives == 0 or negatives == 0:
        return np.nan
    sorted_indices = np.argsort(probabilities)
    sorted_probabilities = probabilities[sorted_indices]
    sorted_actual = actual[sorted_indices]
    ranks = np.empty(len(probabilities), dtype=float)

    i = 0
    while i < len(probabilities):
        j = i + 1
        while (j < len(probabilities)and sorted_probabilities[j] == sorted_probabilities[i]):
            j += 1
        average_rank = ((i + 1) + j) / 2
        ranks[sorted_indices[i:j]] = average_rank
        i = j
    positive_rank_sum = np.sum(ranks[actual == 1])
    auc = ( positive_rank_sum - positives * (positives + 1) / 2) / (positives * negatives)
    return auc




def calculate_metrics(labels,probabilities,test_loss):

    predicted_labels = np.where( probabilities >= THRESHOLD, 1, -1)
    tp = np.sum((labels == 1) & (predicted_labels == 1))
    tn = np.sum((labels == -1) & (predicted_labels == -1))
    fp = np.sum((labels == -1) & (predicted_labels == 1))
    fn = np.sum((labels == 1) & (predicted_labels == -1))
    accuracy = (tp + tn) / len(labels)
    precision = ( tp / (tp + fp) if (tp + fp) > 0 else 0.0 )
    recall = ( tp / (tp + fn) if (tp + fn) > 0 else 0.0)
    f1 = ( 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0)
    actual_binary = (labels == 1).astype(float)
    brier_score = np.mean((probabilities - actual_binary) ** 2)
    auc = calculate_auc(labels, probabilities)
    return {
        "Test Loss": test_loss,
        "Accuracy": accuracy,
        "Precision": precision,
        "Recall": recall,
        "F1 Score": f1,
        "Brier Score": brier_score,
        "ROC-AUC": auc,
        "TP": tp,
        "TN": tn,
        "FP": fp,
        "FN": fn
    }




def save_metrics(all_metrics):
    output_path = RESULTS_DIR / "ensemble_metrics.csv"
    with open(output_path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            "Model",
            "Test Loss",
            "Accuracy",
            "Precision",
            "Recall",
            "F1 Score",
            "Brier Score",
            "ROC-AUC",
            "TP",
            "TN",
            "FP",
            "FN"
        ])
        for name, metrics in all_metrics.items():
            writer.writerow([ name,  *metrics.values()])
    print(f"Saved metrics: {output_path}")




def save_predictions(labels,model_probabilities,ensemble_probabilities,prediction_std):
    output_path = RESULTS_DIR / "ensemble_predictions.csv"
    with open(output_path, "w", newline="") as file:
        writer = csv.writer(file)
        headers = ["Actual Label","Actual Outcome"]
        for i in range(NUM_MODELS):
            headers.append(f"Model {i + 1} Probability")
        headers.extend([
            "Ensemble Probability",
            "Prediction Standard Deviation",
            "Predicted Label",
            "Predicted Outcome",
            "Absolute Probability Error"
        ])
        writer.writerow(headers)
        for i in range(len(labels)):
            actual = labels[i]
            probability = ensemble_probabilities[i]
            predicted = (1 if probability >= THRESHOLD else -1)
            actual_binary = 1 if actual == 1 else 0
            error = abs(probability - actual_binary)
            row = [actual,"Nucleation" if actual == 1 else "Melting"]
            for model_number in range(NUM_MODELS):
                row.append(model_probabilities[model_number, i])
            row.extend([
                probability,
                prediction_std[i],
                predicted,
                "Nucleation" if predicted == 1 else "Melting",
                error
            ])
            writer.writerow(row)
    print(f"Saved predictions: {output_path}")



def get_roc_points(labels, probabilities):
    actual = (labels == 1).astype(int)
    positives = np.sum(actual == 1)
    negatives = np.sum(actual == 0)
    if positives == 0 or negatives == 0:
        return None
    sorted_indices = np.argsort(-probabilities)

    sorted_actual = actual[sorted_indices]
    sorted_probabilities = probabilities[sorted_indices]

    tpr = [0.0]
    fpr = [0.0]

    tp = 0
    fp = 0
    i = 0

    while i < len(sorted_actual):
        threshold = sorted_probabilities[i]
        j = i
        while (j < len(sorted_actual) and sorted_probabilities[j] == threshold):
            if sorted_actual[j] == 1:
                tp += 1
            else:
                fp += 1
            j += 1

        tpr.append(tp / positives)
        fpr.append(fp / negatives)
        i = j
    return fpr, tpr


def plot_roc_comparison(labels, model_probabilities, ensemble_probabilities):
    plt.figure(figsize=(9, 7))
    colors = plt.get_cmap("tab10").colors
    for i in range(NUM_MODELS):
        probabilities = model_probabilities[i]
        points = get_roc_points( labels,  probabilities)
        if points is None:
            print("Cannot plot ROC: test set needs both classes.")
            return
        fpr, tpr = points
        auc = calculate_auc(labels, probabilities)
        plt.plot(
            fpr,
            tpr,
            color=colors[i],
            label=f"Model {i + 1} (AUC = {auc:.3f})",
            alpha=0.75
        )
    points = get_roc_points(  labels, ensemble_probabilities)
    fpr, tpr = points
    ensemble_auc = calculate_auc( labels, ensemble_probabilities)
    plt.plot( fpr, tpr, color="black", linewidth=2.8, label=f"Ensemble (AUC = {ensemble_auc:.3f})")
    plt.plot(
        [0, 1],
        [0, 1],
        linestyle="--",
        color="gray",
        label="Random Classifier"
    )

    plt.xlabel("False Positive Rate")
    plt.ylabel("True Positive Rate")
    plt.title("ROC Curve: Individual Models vs Ensemble")
    plt.legend(bbox_to_anchor=(1.02, 1), loc="upper left")

    plt.grid(alpha=0.3)
    plt.tight_layout()

    plt.savefig( RESULTS_DIR / "ensemble_roc_comparison.png", dpi=300, bbox_inches="tight")
    plt.close()
    print("Saved ROC comparison.")



def plot_confusion_matrix(labels, probabilities):

    predicted = np.where(
        probabilities >= THRESHOLD, 1, -1 )

    tp = np.sum((labels == 1) & (predicted == 1))
    tn = np.sum((labels == -1) & (predicted == -1))
    fp = np.sum((labels == -1) & (predicted == 1))
    fn = np.sum((labels == 1) & (predicted == -1))

    cm = np.array([
        [tn, fp],
        [fn, tp]
    ])

    fig, ax = plt.subplots(figsize=(7, 6))
    image = ax.imshow(cm, cmap="Blues")

    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])

    ax.set_xticklabels(["Melting", "Nucleation"])
    ax.set_yticklabels(["Melting", "Nucleation"])

    ax.set_xlabel("Predicted Outcome")
    ax.set_ylabel("Actual Outcome")

    ax.set_title("Ensemble Confusion Matrix")

    for i in range(2):
        for j in range(2):

            ax.text(
                j,
                i,
                str(cm[i, j]),
                ha="center",
                va="center",
                fontsize=14
            )
    fig.colorbar(image, ax=ax)
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "ensemble_confusion_matrix.png", dpi=300 )
    plt.close()
    print("Saved ensemble confusion matrix.")




def plot_probability_distributions(labels, probabilities):

    nucleation_probs = probabilities[labels == 1]
    melting_probs = probabilities[labels == -1]

    plt.figure(figsize=(8, 6))

    plt.hist(
        melting_probs,
        bins=25,
        alpha=0.6,
        label="Melting",
        density=True
    )

    plt.hist(
        nucleation_probs,
        bins=25,
        alpha=0.6,
        label="Nucleation",
        density=True
    )

    plt.xlabel("Ensemble Predicted Probability")
    plt.ylabel("Density")

    plt.title("Ensemble Probability Distributions")

    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()

    plt.savefig(  RESULTS_DIR / "ensemble_probability_distributions.png", dpi=300 )
    plt.close()
    print("Saved probability distributions.")



def plot_calibration(labels, probabilities):
    actual = (labels == 1).astype(int)
    num_bins = 10
    bin_edges = np.linspace(0, 1, num_bins + 1)

    mean_predicted = []
    fraction_positive = []
    for i in range(num_bins):
        if i == num_bins - 1:
            mask = (probabilities >= bin_edges[i])  & (probabilities <= bin_edges[i + 1]) 

        else:
            mask = (probabilities >= bin_edges[i]) & (probabilities < bin_edges[i + 1])
        if np.sum(mask) == 0:
            continue
        mean_predicted.append(np.mean(probabilities[mask]))
        fraction_positive.append(np.mean(actual[mask]))
    plt.figure(figsize=(7, 6))
    plt.plot(
        mean_predicted,
        fraction_positive,
        marker="o",
        label="Ensemble"
    )
    plt.plot(
        [0, 1],
        [0, 1],
        linestyle="--",
        label="Perfect Calibration"
    )
    plt.xlabel("Mean Predicted Probability")
    plt.ylabel("Fraction of Nucleation Outcomes")
    plt.title("Ensemble Probability Calibration")
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()

    plt.savefig( RESULTS_DIR / "ensemble_calibration.png",dpi=300)
    plt.close()
    print("Saved ensemble calibration curve.")


def plot_accuracy_comparison(all_metrics):
    names = list(all_metrics.keys())
    accuracies = [ metrics["Accuracy"] * 100for metrics in all_metrics.values()]
    plt.figure(figsize=(11, 6))
    bars = plt.bar(names, accuracies)
    bars[-1].set_color("black")
    plt.axhline(
        accuracies[-1],
        linestyle="--",
        color="black",
        alpha=0.6,
        label=f"Ensemble: {accuracies[-1]:.2f}%"
    )
    plt.ylabel("Accuracy (%)")
    plt.xlabel("Model")
    plt.title("Individual Model vs Ensemble Accuracy")
    plt.xticks(rotation=45)
    plt.legend()
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig( RESULTS_DIR / "accuracy_comparison.png",dpi=300)
    plt.close()
    print("Saved accuracy comparison.")



def plot_committor_distributions(labels, model_probabilities):
    liquid_mask = labels == -1
    ice_mask = labels == 1
    fig, ax = plt.subplots(figsize=(9, 7))
    bins = np.linspace(0, 1, 61)

    liquid_color = "#1f77b4"
    ice_color = "#ff7f0e"
    liquid_fill = (31/255, 119/255, 180/255, 0.25)
    ice_fill = (255/255, 127/255, 14/255, 0.25)

    for model_index, probabilities in enumerate(model_probabilities):
        ax.hist(
            probabilities[liquid_mask],
            bins=bins,
            density=True,
            color=liquid_fill,
            edgecolor=liquid_color,
            linewidth=2.5,
            histtype="stepfilled"
        )
        ax.hist(
            probabilities[ice_mask],
            bins=bins,
            density=True,
            color=ice_fill,
            edgecolor=ice_color,
            linewidth=2.5,
            histtype="stepfilled"
        )

    ax.set_xlabel("Predicted Committor", fontsize=20)
    ax.set_ylabel("Density", fontsize=20)
    ax.set_xlim(0, 1)

    for spine in ax.spines.values():
        spine.set_linewidth(2.0)
        spine.set_color("black")

    ax.tick_params(
        axis="both",
        which="major",
        labelsize=17,
        width=2,
        length=8
    )

    ax.tick_params(
        axis="both",
        which="minor",
        width=1.5,
        length=4
    )

    ax.minorticks_on()
    from matplotlib.patches import Patch
    legend_handles = [
        Patch(
            facecolor="none",
            edgecolor=liquid_color,
            linewidth=2.5,
            label="End in A"
        ),
        Patch(
            facecolor="none",
            edgecolor=ice_color,
            linewidth=2.5,
            label="End in B"
        )
    ]
    ax.legend(
        handles=legend_handles,
        loc="upper left",
        fontsize=18,
        frameon=False,
        handlelength=2.0,
        handleheight=1.0
    )

    plt.tight_layout()
    output_path = RESULTS_DIR / "committor_distributions.png"
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Saved committor distributions to: {output_path}")


def main():
    print("\n========== ENSEMBLE TESTING ==========\n")
    test_loader, feature_columns = load_test_data()
    models = load_ensemble(feature_columns)
    (
        labels,
        model_probabilities,
        ensemble_probabilities,
        prediction_std,
        model_losses,
        ensemble_loss
    ) = test_ensemble(models, test_loader)
    all_metrics = {}


    for i in range(NUM_MODELS):
        model_number = i + 1
        metrics = calculate_metrics(
            labels,
            model_probabilities[i],
            model_losses[i]
        )
        all_metrics[f"Model {model_number}"] = metrics


    ensemble_metrics = calculate_metrics(
        labels,
        ensemble_probabilities,
        ensemble_loss
    )
    all_metrics["Ensemble"] = ensemble_metrics

    print("\n========== INDIVIDUAL MODEL RESULTS ==========")
    for name, metrics in all_metrics.items():
        print(f"\n{name}")
        for metric_name, value in metrics.items():
            print(f"{metric_name}: {value:.6f}")

    print("\n========== ENSEMBLE AGREEMENT ==========")
    print(
        f"Mean prediction standard deviation: "
        f"{np.mean(prediction_std):.6f}"
    )
    print(
        f"Maximum prediction standard deviation: "
        f"{np.max(prediction_std):.6f}"
    )

    save_metrics(all_metrics)
    save_predictions(
        labels,
        model_probabilities,
        ensemble_probabilities,
        prediction_std
    )

    plot_roc_comparison(labels, model_probabilities,ensemble_probabilities)
    plot_confusion_matrix( labels,ensemble_probabilities)
    plot_probability_distributions( labels, ensemble_probabilities)
    plot_calibration( labels, ensemble_probabilities)
    plot_accuracy_comparison(all_metrics)
    plot_committor_distributions(labels, model_probabilities)

    print("\n========== TESTING COMPLETE ==========")
    print(f"Results saved in: {RESULTS_DIR}")

if __name__ == "__main__":
    main()