from hypothesis import settings

# Derandomized: Hypothesis draws the same examples on every run, so the suite
# is deterministic (lesson 7). No example database, so no hidden state on disk.
settings.register_profile("deterministic", derandomize=True, database=None, deadline=None)
settings.load_profile("deterministic")
