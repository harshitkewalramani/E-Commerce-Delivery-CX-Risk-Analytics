# Simulated outreach experiment

Historical unseeded summary: docs/historical/ab_test_summary_original.csv (76.95% simulated power). Current results: Olist_AB_Test_Design_Summary (1).csv, generated with numpy.default_rng(42), 10,000 simulations and Yates-corrected chi-square tests (77.74%).

The target is 80% power at alpha 0.05, 262 per arm. Target and simulated power differ because the planning approximation and implemented finite-sample test differ. The assumed treatment effect is not an observed customer outcome. The PNG shows the actual seeded simulation distribution.
