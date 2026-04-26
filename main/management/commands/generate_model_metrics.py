import json
from pathlib import Path
from django.core.management.base import BaseCommand
from main.services.data_service import _load_feature_cache
from main.services.ml_models import split_dataset, train_logistic_regression, train_random_forest_classifier
from main.services.model_evaluation import (
    evaluate_rps, generate_confusion_matrices, compute_accuracy,
    compute_f1_scores, get_feature_importances, get_lr_feature_importances
)


OUTPUT_PATH = Path(__file__).resolve().parents[2] / 'model_metrics.json'

# known rps values from the full dixon-coles pipeline evaluation
DIXON_COLES_RPS = 0.2058
ENSEMBLE_RPS    = 0.2033


class Command(BaseCommand):
    help = 'precomputes ml model evaluation metrics and saves them to model_metrics.json'

    def handle(self, *args, **options):
        self.stdout.write('loading feature cache...')
        df = _load_feature_cache()
        if df is None:
            self.stderr.write('feature cache not found. run generate_feature_cache first.')
            return

        self.stdout.write('splitting dataset...')
        X_train, X_test, y_train, y_test, train_df, test_df = split_dataset(df)

        self.stdout.write('training models...')
        lr_model, scaler = train_logistic_regression(X_train, y_train)
        rf_model         = train_random_forest_classifier(X_train, y_train)

        self.stdout.write('computing rps...')
        rps = evaluate_rps(lr_model, scaler, rf_model, X_test, y_test, test_df)

        self.stdout.write('computing confusion matrices...')
        cm = generate_confusion_matrices(lr_model, scaler, rf_model, X_test, y_test)

        self.stdout.write('computing accuracy and f1...')
        acc = compute_accuracy(lr_model, scaler, rf_model, X_test, y_test)
        f1  = compute_f1_scores(lr_model, scaler, rf_model, X_test, y_test)

        self.stdout.write('computing feature importances...')
        rf_fi = get_feature_importances(rf_model)
        lr_fi = get_lr_feature_importances(lr_model, scaler)

        metrics = {
            'rps': {
                'full_test': {
                    'n':            rps['full_test']['n'],
                    'lr_rps':       round(float(rps['full_test']['lr_rps']), 4),
                    'rf_rps':       round(float(rps['full_test']['rf_rps']), 4),
                    'dc_rps':       DIXON_COLES_RPS,
                    'ensemble_rps': ENSEMBLE_RPS,
                },
                'with_odds': {
                    'n':            rps['with_odds']['n'],
                    'lr_rps':       round(float(rps['with_odds']['lr_rps']), 4),
                    'rf_rps':       round(float(rps['with_odds']['rf_rps']), 4),
                    'bookie_rps':   round(float(rps['with_odds']['bookie_rps']), 4),
                    'dc_rps':       DIXON_COLES_RPS,
                    'ensemble_rps': ENSEMBLE_RPS,
                } if rps['with_odds'] else None,
            },
            'accuracy': {
                'lr': round(float(acc['lr_accuracy']) * 100, 2),
                'rf': round(float(acc['rf_accuracy']) * 100, 2),
            },
            'confusion_matrix': {
                'lr':     cm['lr']['matrix'].tolist(),
                'rf':     cm['rf']['matrix'].tolist(),
                'labels': cm['lr']['labels'],
            },
            'f1': {
                'lr': {k: round(float(v), 3) for k, v in f1['lr'].items()},
                'rf': {k: round(float(v), 3) for k, v in f1['rf'].items()},
            },
            'feature_importance': {
                'rf': {
                    'names':  rf_fi['names'][:10],
                    'scores': [round(float(s), 4) for s in rf_fi['scores'][:10]],
                },
                'lr': {
                    'names':  lr_fi['names'][:10],
                    'scores': [round(float(s), 4) for s in lr_fi['scores'][:10]],
                },
            },
        }

        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(OUTPUT_PATH, 'w') as f:
            json.dump(metrics, f, indent=2)

        self.stdout.write(self.style.SUCCESS(f'metrics saved to {OUTPUT_PATH}'))