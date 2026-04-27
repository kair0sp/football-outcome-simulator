import numpy as np
from main.services.data_service import load_betting_odds
from sklearn.metrics import confusion_matrix, accuracy_score, f1_score
from main.services.feature_engineering import get_feature_columns


# computes the rps score for a given match
def compute_rps(predicted_probs, actual_outcome):
    probs = np.array(predicted_probs, dtype=float)

    outcome_map = {'H': 0, 'D': 1, 'A': 2}
    if actual_outcome not in outcome_map:
        raise ValueError(f"actual_outcome must be 'H', 'D', or 'A', got '{actual_outcome}'")

    actual_vector = np.zeros(3)
    actual_vector[outcome_map[actual_outcome]] = 1.0

    cum_pred = np.cumsum(probs)
    cum_actual = np.cumsum(actual_vector)

    rps = np.sum((cum_pred[:2] - cum_actual[:2]) ** 2) / 2.0

    return rps


# computes mean rps across multiple matches
def compute_mean_rps(predicted_probs_array, actual_outcomes):
    rps_values = [
        compute_rps(probs, outcome)
        for probs, outcome in zip(predicted_probs_array, actual_outcomes)
    ]
    return np.mean(rps_values)


def evaluate_rps(lr_model, scaler, rf_model, X_test, y_test, test_df):
    # converting back to strings for rps computation
    label_map = {0: 'H', 1: 'D', 2: 'A'}
    actual_outcomes = [label_map[y] for y in y_test]

    # getting ml predictions and computing rps on full test set
    lr_probs = lr_model.predict_proba(scaler.transform(X_test))
    rf_probs = rf_model.predict_proba(X_test)

    lr_rps = compute_mean_rps(lr_probs, actual_outcomes)
    rf_rps = compute_mean_rps(rf_probs, actual_outcomes)

    # using bookmaker odds for comparison benchmark
    odds_df = load_betting_odds()

    test_reset = test_df.reset_index(drop=True)
    test_reset['_pos'] = range(len(test_reset))

    merged = test_reset.merge(
        odds_df[['home_team', 'away_team', 'season', 'implied_prob_home', 'implied_prob_draw', 'implied_prob_away']],
        on=['home_team', 'away_team', 'season'],
        how='inner'   # only keeps rows that exist in both dfs
    )

    n_matched = len(merged)
    n_total = len(test_reset)

    if n_matched == 0:
        print(f'Warning: No test matches matched with bookmaker odds.')
        return {
            'full_test': {'n': n_total, 'lr_rps': lr_rps, 'rf_rps': rf_rps},
            'with_odds': None,
        }

    if n_matched < n_total:
        print(f'Info: {n_matched}/{n_total} test matches have bookmaker odds available.')

    # recompute rps calculation for the last 3 seasons (season range defined in 0DDS_SEASONS)
    # these are the seasons im using as theyre the most recent and have bookies odds
    idx = merged['_pos'].values

    bookie_probs = merged[['implied_prob_home', 'implied_prob_draw', 'implied_prob_away']].values
    bookie_outcomes = merged['result'].tolist()
    bookie_rps = compute_mean_rps(bookie_probs, bookie_outcomes)

    lr_matched_rps = compute_mean_rps(lr_probs[idx], [actual_outcomes[i] for i in idx])
    rf_matched_rps = compute_mean_rps(rf_probs[idx], [actual_outcomes[i] for i in idx])

    return {
        'full_test': {
            'n': n_total,
            'lr_rps': lr_rps,
            'rf_rps': rf_rps,
        },
        'with_odds': {
            'n': n_matched,
            'lr_rps': lr_matched_rps,
            'rf_rps': rf_matched_rps,
            'bookie_rps': bookie_rps,
        }
    }


def generate_confusion_matrices(lr_model, scaler, rf_model, X_test, y_test):
    # getting predictions from both models
    lr_preds = lr_model.predict(scaler.transform(X_test))
    rf_preds = rf_model.predict(X_test)

    labels = [0, 1, 2]
    label_names = ['H', 'D', 'A']

    lr_cm = confusion_matrix(y_test, lr_preds, labels=labels)
    rf_cm = confusion_matrix(y_test, rf_preds, labels=labels)

    return {
        'lr': {'matrix': lr_cm, 'labels': label_names},
        'rf': {'matrix': rf_cm, 'labels': label_names},
    }


def compute_accuracy(lr_model, scaler, rf_model, X_test, y_test):

    lr_preds = lr_model.predict(scaler.transform(X_test))
    rf_preds = rf_model.predict(X_test)

    return {
        'lr_accuracy': accuracy_score(y_test, lr_preds),
        'rf_accuracy': accuracy_score(y_test, rf_preds),
    }


def compute_f1_scores(lr_model, scaler, rf_model, X_test, y_test):
    lr_preds = lr_model.predict(scaler.transform(X_test))
    rf_preds = rf_model.predict(X_test)

    labels = [0, 1, 2]
    label_names = ['H', 'D', 'A']

    lr_f1 = f1_score(y_test, lr_preds, labels=labels, average=None)
    rf_f1 = f1_score(y_test, rf_preds, labels=labels, average=None)

    return {
        'lr': dict(zip(label_names, lr_f1)),
        'rf': dict(zip(label_names, rf_f1)),
    }


def get_feature_importances(rf_model):
    feature_cols = get_feature_columns()
    importances = rf_model.feature_importances_

    paired = sorted(zip(feature_cols, importances), key=lambda x: x[1], reverse=True)
    names = [p[0] for p in paired]
    scores = [p[1] for p in paired]

    return {'names': names, 'scores': scores}


def get_lr_feature_importances(lr_model, scaler):
    feature_cols = get_feature_columns()

    # coef_ is shape (3, 34) 3 columns for H,D,A and 34 rows for 34 features
    # takes absolute values and average across classes for a single score per feature
    importances = np.mean(np.abs(lr_model.coef_), axis=0)

    paired = sorted(zip(feature_cols, importances), key=lambda x: x[1], reverse=True)
    names = [p[0] for p in paired]
    scores = [p[1] for p in paired]

    return {'names': names, 'scores': scores}