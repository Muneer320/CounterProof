"""Small original concession-model ensemble, inspired by bibliography AAB2013.

Its weights are modeling assumptions, not calibrated acceptance probabilities.
No private buyer attributes, dataset records, external model or dependencies.
"""
import math

POWERS = (.5, 1., 1.5, 2., 2.5, 3.)


def forecast(points, horizon, list_total, noise):
    """Forecast absolute observation turn `horizon` from <=10 public bids."""
    out = {"predictions": [], "reason": "insufficient_observations", "target_turn": horizon}
    if not points or type(horizon) is not int or not math.isfinite(list_total) or list_total <= 0:
        return out
    data = []
    for point in points[-10:]:
        turn, total = point.get("turn"), float(point.get("total", -1))
        if (type(turn) is not int or turn < 1 or not math.isfinite(total) or total <= 0
                or total > list_total or (data and turn <= data[-1][0])):
            return dict(out, reason="invalid_observations")
        data.append((turn, total))
    last_turn, last = data[-1]
    out.update(latest_turn=last_turn, latest_total=last)
    if horizon <= last_turn:
        return dict(out, reason="target_not_future")
    steps = horizon - last_turn
    noise = max(1., float(noise))
    if len(data) < 2:
        return out
    if data[-1][1] <= data[-2][1]:
        out.update(reason="stalled_or_reversed", predictions=[{
            "model": "recent_flat", "total": last, "weight": 1., "uncertainty": noise * steps}])
        return out
    if len(data) == 2:
        slope = (last - data[-2][1]) / (last_turn - data[-2][0])
        out.update(reason="two_point_linear", predictions=[{
            "model": "linear_fallback", "total": min(list_total, last + slope * steps),
            "weight": 1., "uncertainty": noise * steps}])
        return out
    # Normalize both time and money to avoid price-tier-specific parameters.
    ys = [value / list_total for _, value in data]
    mean_y = sum(ys) / len(ys)
    models = [{"model": "flat", "total": last,
               "mse": sum((value - last / list_total) ** 2 for value in ys) / len(ys)}]
    for power in POWERS:
        xs = [((turn - 1) / max(1, horizon - 1)) ** power for turn, _ in data]
        mean_x = sum(xs) / len(xs)
        variance = sum((x - mean_x) ** 2 for x in xs)
        slope = max(0., sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / variance) if variance else 0.
        intercept = min(1., max(0., mean_y - slope * mean_x))
        mse = sum((intercept + slope * x - y) ** 2 for x, y in zip(xs, ys)) / len(ys)
        predicted = min(list_total, max(last, (intercept + slope) * list_total))
        models.append({"model": f"power_{power:g}", "total": predicted, "mse": mse})
    minimum = min(m["mse"] for m in models)
    variance = (noise / list_total) ** 2
    weights = [math.exp(max(-700., -(m["mse"] - minimum) / (2 * variance))) for m in models]
    weight_sum = sum(weights)
    out.update(reason="weighted_public_bid_curves", predictions=[{
        "model": m["model"], "total": m["total"], "weight": w / weight_sum,
        "uncertainty": max(noise, 2 * math.sqrt(m["mse"]) * list_total) * steps,
        "fit_rmse": math.sqrt(m["mse"]) * list_total,
    } for m, w in zip(models, weights)])
    return out


def support(belief, price, stale=False, weak=False):
    """Heuristic support from uniform bands plus explicit stall/stale priors."""
    q = 0.
    for model in belief.get("predictions", []):
        center, width = model["total"], max(1., model["uncertainty"])
        fraction = min(1., max(0., (center + width - price) / (2 * width)))
        q += model["weight"] * fraction
    q = .95 * q + .05 * (price <= belief.get("latest_total", -1))
    return q * (.85 if stale else 1.) * (.90 if weak else 1.)
