export const scenarios = [
  {
    "scenario": "baseline",
    "path_m": 0.45,
    "numerator_response_multiplier": 1.0,
    "Te_median_eV": 2.1760810710504823,
    "valid_pixels": 412.0,
    "reference_pixels": 14.0,
    "shared_valid_pixels": 412.0,
    "median_abs_Te_change_on_shared": 0.0
  },
  {
    "scenario": "path_half",
    "path_m": 0.225,
    "numerator_response_multiplier": 1.0,
    "Te_median_eV": 2.6111030770094654,
    "valid_pixels": 410.0,
    "reference_pixels": 14.0,
    "shared_valid_pixels": 410.0,
    "median_abs_Te_change_on_shared": 0.43642340680269953
  },
  {
    "scenario": "path_double",
    "path_m": 0.9,
    "numerator_response_multiplier": 1.0,
    "Te_median_eV": 1.8713256253189452,
    "valid_pixels": 412.0,
    "reference_pixels": 14.0,
    "shared_valid_pixels": 412.0,
    "median_abs_Te_change_on_shared": 0.3047554457315368
  },
  {
    "scenario": "ratio_gain_minus5pct",
    "path_m": 0.45,
    "numerator_response_multiplier": 0.95,
    "Te_median_eV": 2.221241074214024,
    "valid_pixels": 352.0,
    "reference_pixels": 9.0,
    "shared_valid_pixels": 352.0,
    "median_abs_Te_change_on_shared": 0.012538238738578178
  },
  {
    "scenario": "ratio_gain_plus5pct",
    "path_m": 0.45,
    "numerator_response_multiplier": 1.05,
    "Te_median_eV": 2.143685946675614,
    "valid_pixels": 451.0,
    "reference_pixels": 16.0,
    "shared_valid_pixels": 412.0,
    "median_abs_Te_change_on_shared": 0.011706121489182597
  }
];
