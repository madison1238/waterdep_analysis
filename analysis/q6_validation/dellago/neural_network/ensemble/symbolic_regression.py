import sys
import torch
import numpy as np
import csv

from pathlib import Path
from model import NucleationMLP
from dataset import load_datasets



NUM_MODELS = 10

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

sys.path.insert(0, str(PROJECT_DIR))

MODEL_DIR = BASE_DIR / "models"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

DEVICE = torch.device( "cuda" if torch.cuda.is_available() else "cpu")

SYMBOLIC_FEATURES = [
    "Largest Cluster Size (n)",
    "nih",
    "Q6",
    "Asphericity (K)"
]



def load_test_data():
    _, _, test_loader, feature_columns = load_datasets()
    print(f"Using device: {DEVICE}")
    print(f"Number of features: {len(feature_columns)}")
    print(f"Testing samples: {len(test_loader.dataset)}")
    print("\nAvailable Features:")
    for i, feature in enumerate(feature_columns):
        print(f"{i}: {feature}")

    return test_loader, feature_columns


def load_ensemble(feature_columns):
    models = []
    for model_number in range(1, NUM_MODELS + 1):
        model_path = MODEL_DIR / f"model_{model_number:02d}.pt"
        if not model_path.exists():
            raise FileNotFoundError(f"Missing checkpoint: {model_path}")

        checkpoint = torch.load(
            model_path,
            map_location=DEVICE,
            weights_only=True
        )

        if checkpoint["feature_columns"] != feature_columns:
            raise ValueError( f"Feature mismatch in Model {model_number}")

        model = NucleationMLP(input_features=len(feature_columns)).to(DEVICE)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        models.append(model)
        print(f"Loaded Model {model_number}")
    return models




def generate_predictions(models, test_loader):

    all_features = []
    all_labels = []
    all_model_probabilities = []

    with torch.no_grad():
        for features, labels in test_loader:
            features = features.to(DEVICE)

            all_features.append(features.cpu().numpy())
            all_labels.extend(labels.numpy())

            batch_probabilities = []

            for model in models:
                logits = model(features).reshape(-1)
                probabilities = torch.sigmoid(logits)
                batch_probabilities.append(probabilities.cpu().numpy())

            batch_probabilities = np.stack(batch_probabilities,axis=0)

            all_model_probabilities.append(batch_probabilities)

    all_features = np.concatenate(all_features, axis=0)
    all_labels = np.asarray(all_labels)
    model_probabilities = np.concatenate(all_model_probabilities, axis=1)

    ensemble_probabilities = np.mean( model_probabilities, axis=0)
    epsilon = 1e-7
    ensemble_probabilities = np.clip(ensemble_probabilities, epsilon,1 - epsilon)

    ensemble_logits = np.log( ensemble_probabilities /(1 - ensemble_probabilities))

    return (
        all_features,
        all_labels,
        ensemble_probabilities,
        ensemble_logits
    )




def extract_symbolic_features(all_features,feature_columns,ensemble_logits):

    feature_indices = [ feature_columns.index(feature)for feature in SYMBOLIC_FEATURES]
    selected_features = all_features[:, feature_indices]
    symbolic_data = np.column_stack([selected_features,ensemble_logits])
    return symbolic_data




def save_symbolic_data(symbolic_data):

    columns = SYMBOLIC_FEATURES + ["Ensemble Logit"]
    output_path = RESULTS_DIR / "symbolic_regression_data.csv"
    with open(output_path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(symbolic_data)
    print(f"\nSaved symbolic regression data: {output_path}")
    print(f"Number of samples: {len(symbolic_data)}")
    print("\nDataset Preview:")
    with open(output_path, "r", newline="") as file:
        reader = csv.reader(file)
        for i, row in enumerate(reader):
            print(row)
            if i >= 5:
                break




def main():
    print("\n========== SYMBOLIC REGRESSION DATA PREPARATION ==========\n")
    test_loader, feature_columns = load_test_data()
    models = load_ensemble(feature_columns)

    (
        all_features,
        all_labels,
        ensemble_probabilities,
        ensemble_logits
    ) = generate_predictions(models, test_loader)
    symbolic_data = extract_symbolic_features( all_features,feature_columns,ensemble_logits)
    save_symbolic_data(symbolic_data)
    print("\nData preparation complete!")

if __name__ == "__main__":
    main()
