from src.utils.totals_puckline import model_distribution, spread_probs


def test_default_matches_plain_poisson():
    assert model_distribution(3.1, 2.9) == model_distribution(3.1, 2.9, en_share=0.0)


def test_empty_net_share_raises_minus_one_and_a_half_cover():
    base = model_distribution(3.1, 2.9)
    adjusted = model_distribution(3.1, 2.9, en_share=0.3)
    assert spread_probs(adjusted, -1.5)[0] > spread_probs(base, -1.5)[0]
    assert abs(sum(adjusted['margins'].values()) - 1) < 1e-9
    assert adjusted['totals'] == base['totals']
