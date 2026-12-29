# Run: python3 -I test/test_stats_nash_sutcliffe.py  (needs numpy and the mobipy folder on the path)
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "mobipy"))
from stats import nash_sutcliffe

obs = np.array([1., 2., 3., 4., 5.])

# A missing sim value must drop the whole pair, as in a pairwise-complete NSE.
sim = np.array([1.5, np.nan, 2.0, 4.5, 4.0])
m = np.isfinite(sim)
expected = 1 - np.sum((sim[m] - obs[m])**2) / np.sum((obs[m] - obs[m].mean())**2)
assert abs(nash_sutcliffe(sim, obs) - expected) < 1e-12, nash_sutcliffe(sim, obs)
assert abs(nash_sutcliffe(sim, obs) - 0.7142857142857143) < 1e-12

# Missing obs value: same result as before the fix.
obs2 = obs.copy(); obs2[1] = np.nan
sim2 = np.array([1.5, 2.0, 2.0, 4.5, 4.0])
m2 = np.isfinite(obs2)
expected2 = 1 - np.sum((sim2[m2] - obs2[m2])**2) / np.sum((obs2[m2] - obs2[m2].mean())**2)
assert abs(nash_sutcliffe(sim2, obs2) - expected2) < 1e-12

# No missing values: perfect fit gives 1, and the mean-model gives 0.
assert abs(nash_sutcliffe(obs.copy(), obs) - 1.0) < 1e-12
assert abs(nash_sutcliffe(np.full(5, obs.mean()), obs)) < 1e-12
print("ok: nash_sutcliffe tests passed")
