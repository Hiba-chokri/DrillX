"""Review settings for validation and corrections.

These are transparent review rules, not verified instrument limits. Every
value can be overridden per request through the processing options.
"""

# Processing options accepted by drillx.corrections.process (existing names kept).
PROCESS_DEFAULTS = {"depth_shift": 0, "despike": False, "smooth_m": 0,
                    "chi2_limit": 5, "speed_limit": 5, "flat_run_min": 7}

# Numeric codes that mean "no reading". Any numeric spelling matches, e.g.
# -999, -999.0 and -999.00 all equal -999.
MISSING_SENTINELS = (-999.0,)

# GR consistency: |GR - counts / live_s x factor| must not exceed
# max(GR_ABS_TOLERANCE, GR_REL_TOLERANCE x expected). Supplied exports round GR
# to 8 decimals (error < 1e-8 API), so this tolerance only absorbs rounding.
GR_ABS_TOLERANCE = 0.05
GR_REL_TOLERANCE = 0.005

# Two consecutive depths closer than this are reported as a repeated depth.
DEPTH_REPEAT_TOLERANCE_M = 1e-6

# Spectrum rows join measurements by sample ID and the same depth reference.
SPECTRUM_DEPTH_TOLERANCE_M = 0.0001

# Fields that form one detector packet. A partial packet is reported once.
PACKET_FIELDS = ("counts", "live_s", "dead_s")
UNCERTAINTY_FIELDS = ("K_pct_err", "U_ppm_err", "Th_ppm_err")
DIAGNOSTIC_FIELDS = ("chi2", "speed_m_min", "voltage_V", "current_mA")
