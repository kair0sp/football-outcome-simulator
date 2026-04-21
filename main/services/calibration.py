# poisson weighted highest given lower RPS
# LR > RF as it has better draw recall
ENSEMBLE_WEIGHTS = {'poisson': 0.5, 'lr': 0.3, 'rf': 0.2}

# draw correction params
DRAW_THRESHOLD = 0.13    # minimum gap needed between LR and Poisson models to trigger correction
DRAW_BOOST_FACTOR = 0.05  # fraction of the gap applied as draw boost


def blend_probabilities(poisson_probs, lr_probs, rf_probs, weights=None, verbose=False, apply_draw_correction=True):
    if weights is None:
        weights = ENSEMBLE_WEIGHTS

    w_p, w_lr, w_rf = weights['poisson'], weights['lr'], weights['rf']

    blended = {
        'home': w_p * poisson_probs['home'] + w_lr * lr_probs['home'] + w_rf * rf_probs['home'],
        'draw': w_p * poisson_probs['draw'] + w_lr * lr_probs['draw'] + w_rf * rf_probs['draw'],
        'away': w_p * poisson_probs['away'] + w_lr * lr_probs['away'] + w_rf * rf_probs['away'],
    }

    if apply_draw_correction:
        blended, fired = _apply_draw_correction(blended, poisson_probs, lr_probs)
    else:
        fired = False
        
    result = _normalise(blended)

    if verbose:
        gap = lr_probs['draw'] - poisson_probs['draw']
        print(f"  poisson P(D): {poisson_probs['draw']:.4f} | lr P(D): {lr_probs['draw']:.4f} | gap: {gap:.4f} | correction fired: {fired}")
        print(f"  final -> H: {result['home']:.4f}  D: {result['draw']:.4f}  A: {result['away']:.4f}")

    return result

# boost draw probability if LR assigns meaningfully more P(draw) than Poisson
def _apply_draw_correction(blended, poisson_probs, lr_probs):
    draw_gap = lr_probs['draw'] - poisson_probs['draw']
    fired = draw_gap > DRAW_THRESHOLD
    if fired:
        boost = draw_gap * DRAW_BOOST_FACTOR
        blended['draw'] += boost
        blended['home'] -= boost / 2
        blended['away'] -= boost / 2
    return blended, fired


def _normalise(probs):
    total = sum(probs.values())
    return {k: v / total for k, v in probs.items()}


def get_calibrated_probabilities(home_team, away_team, match_context):
    from .statistical_model import predict_match
    from .ml_models import get_match_probabilities

    # match_context: {'features': pd.Series, 'params': dict (optional)}
    poisson_probs = predict_match(home_team, away_team, match_context.get('params'))
    lr_probs, rf_probs = get_match_probabilities(match_context['features'])

    return blend_probabilities(poisson_probs, lr_probs, rf_probs)