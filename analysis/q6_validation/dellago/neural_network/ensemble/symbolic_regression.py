import sys
import torch
import numpy as np
import csv

from pathlib import Path
from pysr import PySRRegressor
from model import NucleationMLP
from dataset import load_datasets



NUM_MODELS = 10
BATCH_SIZE = 16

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




import sys
import csv
import torch
import numpy as np
import torch.nn.functional as F

from pathlib import Path
from torch.utils.data import DataLoader

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from model import NucleationMLP
from dataset import load_datasets

# Configuration
NUM_MODELS = 10
BATCH_SIZE = 16

SYMBOLIC_FEATURES = [
    "Largest Cluster Size (n)",
    "nih",
    "Q6",
    "Asphericity (K)"
]

# Directories
BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def load_symbolic_datasets():
    train_loader, validation_loader, test_loader, feature_columns = load_datasets()
    train_loader = DataLoader(
        train_loader.dataset,
        batch_size=BATCH_SIZE,
        shuffle=False,
        drop_last=False
    )

    print(f"Using device: {DEVICE}")
    print(f"Number of features: {len(feature_columns)}")

    print(f"Training samples: {len(train_loader.dataset)}")
    print(f"Validation samples: {len(validation_loader.dataset)}")
    print(f"Testing samples: {len(test_loader.dataset)}")

    return train_loader, validation_loader, test_loader, feature_columns


def load_ensemble(feature_columns):
    models = []
    for model_number in range(1, NUM_MODELS + 1):
        model_path = MODEL_DIR / f"model_{model_number:02d}.pt"
        if not model_path.exists():
            raise FileNotFoundError(f"Missing model checkpoint: {model_path}")
        checkpoint = torch.load(
            model_path,
            map_location=DEVICE,
            weights_only=True
        )
        if checkpoint["feature_columns"] != feature_columns:
            raise ValueError(
                f"Feature mismatch in model {model_number}"
            )

        model = NucleationMLP(input_features=len(feature_columns) ).to(DEVICE)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        models.append(model)
        print(f"Loaded Model {model_number}")
    return models




def generate_predictions(models, data_loader, feature_columns, dataset_name):
    all_features = []
    all_labels = []
    all_model_probabilities = []

    feature_indices = [ feature_columns.index(feature) for feature in SYMBOLIC_FEATURES]
    with torch.no_grad():
        for features, labels in data_loader:
            features = features.to(DEVICE)
            batch_probabilities = []
            for model in models:
                logits = model(features).reshape(-1)
                probabilities = torch.sigmoid(logits)
                batch_probabilities.append(probabilities.cpu().numpy())

            batch_probabilities = np.stack(batch_probabilities,axis=0)

            selected_features = features[:, feature_indices]
            all_features.append(selected_features.cpu().numpy())
            all_labels.extend(labels.numpy())
            all_model_probabilities.append(batch_probabilities)

    all_features = np.concatenate(all_features, axis=0)
    all_labels = np.array(all_labels).astype(int)
    model_probabilities = np.concatenate( all_model_probabilities,axis=1)

    ensemble_probabilities = np.mean(model_probabilities,axis=0)

    epsilon = 1e-7
    clipped_probabilities = np.clip(ensemble_probabilities,epsilon, 1 - epsilon )
    ensemble_logits = np.log(clipped_probabilities / (1 - clipped_probabilities))

    symbolic_data = np.column_stack((
        all_features,
        ensemble_logits,
        ensemble_probabilities,
        all_labels
    ))

    print(f"\n{dataset_name} predictions generated:")
    print(f"Samples: {len(all_labels)}")
    print(f"Mean ensemble probability: {np.mean(ensemble_probabilities):.4f}")
    print(f"Mean ensemble logit: {np.mean(ensemble_logits):.4f}")

    return symbolic_data





def extract_symbolic_features(all_features,feature_columns,ensemble_logits):
    feature_indices = [ feature_columns.index(feature)for feature in SYMBOLIC_FEATURES]
    selected_features = all_features[:, feature_indices]
    symbolic_data = np.column_stack([selected_features,ensemble_logits])
    return symbolic_data




def save_symbolic_data(symbolic_data, dataset_name):
    columns = SYMBOLIC_FEATURES + ["Ensemble Logit", "Ensemble Probability","label"]
    output_path = RESULTS_DIR / f"symbolic_{dataset_name}.csv"
    with open(output_path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(symbolic_data)

    print(f"\nSaved {dataset_name} data:")
    print(output_path)
    print(f"Number of samples: {len(symbolic_data)}")

    print("\nDataset Preview:")
    with open(output_path, "r", newline="") as file:
        reader = csv.reader(file)
        for i, row in enumerate(reader):
            print(row)
            if i >= 20:
                break


def create_symbolic_model():
    model = PySRRegressor(niterations=100,populations=15,population_size=33,
        binary_operators=["+","-","*","/"],
        unary_operators=["square","cube"],
        maxsize=20,
        maxdepth=8,
        parsimony=0.003,
        loss="L2DistLoss()",
        model_selection="best",
        verbosity=1,
        progress=True,
        output_directory=str(RESULTS_DIR / "pysr_output"),
        run_id="ice_nucleation_symbolic"
    )

    return model



def main():
    print("\n========== SYMBOLIC REGRESSION DATA PREPARATION ==========")
    train_loader, validation_loader, test_loader, feature_columns = load_symbolic_datasets()

    for feature in SYMBOLIC_FEATURES:
        if feature not in feature_columns:
            raise ValueError(
                f"Selected feature '{feature}' not found in dataset."
            )

    models = load_ensemble(feature_columns)
    train_data = generate_predictions(
        models,
        train_loader,
        feature_columns,
        "Training"
    )

    validation_data = generate_predictions(
        models,
        validation_loader,
        feature_columns,
        "Validation"
    )

    test_data = generate_predictions(
        models,
        test_loader,
        feature_columns,
        "Testing"
    )

    save_symbolic_data(train_data, "train")
    save_symbolic_data(validation_data, "validation")
    save_symbolic_data(test_data, "test")

    print("\nSymbolic regression data preparation complete!")


if __name__ == "__main__":
    main()
