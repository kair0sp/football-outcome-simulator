import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.ensemble import RandomForestClassifier
from main.services.feature_engineering import get_feature_columns


RESULT_ENCODING = {'H': 0, 'D': 1, 'A': 2}
TRAIN_CUTOFF_YEAR = 2018

_MODEL_CACHE = {}

# chronological train/test split: train on seasons up to and including 2018/19,
# test on seasons 2019/20 onwards
def split_dataset(df):
    feature_cols = get_feature_columns()

    train = df[df['start_year'] <= TRAIN_CUTOFF_YEAR]
    test = df[df['start_year'] > TRAIN_CUTOFF_YEAR]

    X_train = train[feature_cols].values
    y_train = train['result'].map(RESULT_ENCODING).values

    X_test = test[feature_cols].values
    y_test = test['result'].map(RESULT_ENCODING).values

    return X_train, X_test, y_train, y_test, train, test


# trains a logistic regression classifier using one vs the rest strategy and balanced class weights
# features are scaled since logistic regression is sensitive to feature magnitude
def train_logistic_regression(X_train, y_train):
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)

    model = LogisticRegression(
        class_weight='balanced',
        max_iter=1000,
    )
    model.fit(X_train_scaled, y_train)

    return model, scaler


# trains a random forest classifier with balanced class weights
# no scaling needed as tree-based models are invariant to feature magnitude
def train_random_forest_classifier(X_train, y_train):
    model = RandomForestClassifier(
        n_estimators=100,
        class_weight='balanced',
        random_state=42,
    )
    model.fit(X_train, y_train)

    return model


# verifies that both models expose predict_proba() and return a [P(H), P(D), P(A)] vector
# classes_ must be [0, 1, 2] to guarantee column order matches H=0, D=1, A=2 encoding
def verify_models(lr_model, scaler, rf_model, X_sample):
    for model in (lr_model, rf_model):
        if not hasattr(model, 'predict_proba'):
            raise AttributeError(f'{type(model).__name__} does not expose predict_proba()')

        if not np.array_equal(model.classes_, [0, 1, 2]):
            raise ValueError(
                f'{type(model).__name__} classes_ is {model.classes_}, expected [0, 1, 2]. '
                'Column order of predict_proba() will not match [P(H), P(D), P(A)].'
            )

    sample = X_sample[:1]

    lr_probs = lr_model.predict_proba(scaler.transform(sample))
    rf_probs = rf_model.predict_proba(sample)

    for name, probs in (('LogisticRegression', lr_probs), ('RandomForest', rf_probs)):
        if probs.shape != (1, 3):
            raise ValueError(f'{name} predict_proba() returned shape {probs.shape}, expected (1, 3).')


# trains both models on the full training set and caches them for reuse
# called lazily on first call to get_ml_probabilities to avoid retraining on every request
def _get_trained_models():
    if _MODEL_CACHE:
        return _MODEL_CACHE

    from main.services.data_service import _load_feature_cache

    # reuses the prebuilt feature cache instead of rebuilding from scratch
    df = _load_feature_cache()
    if df is None:
        raise RuntimeError('feature cache not found. run generate_feature_cache first.')

    # le is not stored in the pickle so its rebuilt from the cached df
    le = LabelEncoder()
    all_teams = pd.concat([df['home_team'], df['away_team']]).unique()
    le.fit(all_teams)

    feature_cols = get_feature_columns()
    train = df[df['start_year'] <= TRAIN_CUTOFF_YEAR]

    X_train = train[feature_cols].values
    y_train = train['result'].map(RESULT_ENCODING).values

    lr_model, scaler = train_logistic_regression(X_train, y_train)
    rf_model = train_random_forest_classifier(X_train, y_train)

    _MODEL_CACHE.update({
        'lr_model': lr_model,
        'scaler':   scaler,
        'rf_model': rf_model,
        'le':       le,
    })

    return _MODEL_CACHE


# match_features is a dictionary of all features except home_team_enc and away_team_enc,
# which are derived here from the team name strings using the stored label encoder
def get_ml_probabilities(home_team, away_team, match_features):
    cache = _get_trained_models()
    lr_model = cache['lr_model']
    scaler = cache['scaler']
    rf_model = cache['rf_model']
    le = cache['le']

    home_enc = le.transform([home_team])[0]
    away_enc = le.transform([away_team])[0]

    features = {**match_features, 'home_team_enc': home_enc, 'away_team_enc': away_enc}

    feature_cols = get_feature_columns()
    x = np.array([[features[col] for col in feature_cols]])

    lr_probs = lr_model.predict_proba(scaler.transform(x))[0]
    rf_probs = rf_model.predict_proba(x)[0]

    return lr_probs, rf_probs


# this function expects a pd.Series with all feature columns already populated including team encodings
def get_match_probabilities(features):
    cache = _get_trained_models()
    lr_model = cache['lr_model']
    scaler = cache['scaler']
    rf_model = cache['rf_model']

    feature_cols = get_feature_columns()
    x = features[feature_cols].values.reshape(1, -1)

    lr_proba = lr_model.predict_proba(scaler.transform(x))[0]
    rf_proba = rf_model.predict_proba(x)[0]

    # classes_ is [0, 1, 2] where 0=H, 1=D, 2=A from RESULT_ENCODING
    def to_dict(proba):
        return {'home': proba[0], 'draw': proba[1], 'away': proba[2]}

    return to_dict(lr_proba), to_dict(rf_proba)