import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dissertation.settings')
import django
django.setup()

import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import ConfusionMatrixDisplay
import main.services.ml_models as ml
import main.services.model_evaluation as me
from main.services.data_service import load_match_data
from main.services.feature_engineering import build_features


CHARTS_DIR = r'C:\Users\kairo\Documents\Uni\Predicting and Simulating Premier League Outcomes Using Machine Learning\Code Analysis'


def plot_confusion_matrices(results, acc):
    labels = results['lr']['labels']

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for ax, key, title, accuracy in zip(
        axes,
        ['lr', 'rf'],
        ['Logistic Regression', 'Random Forest'],
        [acc['lr_accuracy'], acc['rf_accuracy']]
    ):
        disp = ConfusionMatrixDisplay(
            confusion_matrix=results[key]['matrix'],
            display_labels=labels,
        )
        disp.plot(ax=ax, cmap='Blues', colorbar=False, values_format='d')
        ax.set_title(f'{title}\nAccuracy: {accuracy:.1%}')
        ax.set_xlabel('Predicted Outcome')
        ax.set_ylabel('Actual Outcome')

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'confusion_matrices.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_rf_feature_importances(rf_model):
    fi = me.get_feature_importances(rf_model)

    fig, ax = plt.subplots(figsize=(10, 8))

    y_pos = range(len(fi['names']) - 1, -1, -1)
    ax.barh(y_pos, fi['scores'], color='steelblue')
    ax.set_yticks(y_pos)
    ax.set_yticklabels(fi['names'], fontsize=9)
    ax.set_xlabel('Feature Importance Score')
    ax.set_title('Random Forest Feature Importances')
    ax.grid(True, axis='x', alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'rf_feature_importances.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_lr_feature_importances(lr_model, scaler):
    lr_fi = me.get_lr_feature_importances(lr_model, scaler)

    fig, ax = plt.subplots(figsize=(10, 8))

    y_pos = range(len(lr_fi['names']) - 1, -1, -1)
    ax.barh(y_pos, lr_fi['scores'], color='steelblue')
    ax.set_yticks(y_pos)
    ax.set_yticklabels(lr_fi['names'], fontsize=9)
    ax.set_xlabel('Mean Absolute Coefficient')
    ax.set_title('Logistic Regression Feature Importances')
    ax.grid(True, axis='x', alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'lr_feature_importances.png'), dpi=150, bbox_inches='tight')
    plt.show()


if __name__ == '__main__':
    df = load_match_data()
    df, le = build_features(df)
    X_train, X_test, y_train, y_test, train_df, test_df = ml.split_dataset(df)

    lr_model, scaler = ml.train_logistic_regression(X_train, y_train)
    rf_model = ml.train_random_forest_classifier(X_train, y_train)

    results = me.generate_confusion_matrices(lr_model, scaler, rf_model, X_test, y_test)
    acc = me.compute_accuracy(lr_model, scaler, rf_model, X_test, y_test)

    plot_confusion_matrices(results, acc)
    plot_rf_feature_importances(rf_model)
    plot_lr_feature_importances(lr_model, scaler)