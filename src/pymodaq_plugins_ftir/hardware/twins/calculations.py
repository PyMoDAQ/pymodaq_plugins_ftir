# -*- coding: utf-8 -*-
"""
Created the 27/11/2026

@author: Mehdi Danhiez and Jules Cochin

Input parameter for the spectrometer project with Raspberry Pi

"""

import numpy as np
from pymodaq_data import Q_, ureg

from pymodaq_plugins_ftir.hardware.twins.calibration_factory import CalibrationFactory
from pymodaq_plugins_ftir.hardware.twins.materials import ALPHA_BBO

# Hardware constants with units
ALPHA = Q_(15, 'deg')    # Apex angle of the prism (wedge)
D_MAX = Q_(25, 'mm')     # Maximum travel range of the stage / wedge
V_MAX = Q_(20, 'mm/s')   # Maximum velocity of the SmarAct stage
FE_MAX = Q_(100, 'kHz')  # Maximum sampling rate of the MCC 128 card

# Factor 2 compensating the Hann window broadening in FFT
HANN_FACTOR = 2.0

# Compute (delta_x, v, T_acq, fe, N) from the 5 user input parameters.
def calcul_parametres(lambda_min, lambda_max, delta_lambda, T_acq, n_q):

    # Input validation
    if lambda_min <= 0 or lambda_max <= lambda_min:
        raise ValueError("Il faut 0 < lambda_min < lambda_max.")
    if delta_lambda <= 0 or delta_lambda >= (lambda_max - lambda_min):
        raise ValueError("delta_lambda doit être > 0 et inférieur à la fenêtre spectrale.")
    if T_acq <= 0:
        raise ValueError("T_acq doit être strictement positif.")
    if n_q < 2:
        raise ValueError("Critère de Shannon non respecté : il faut n_q >= 2.")

    lambda_0 = (lambda_min + lambda_max) / 2
    delta_n_0 = ALPHA_BBO.delta_n(lambda_0.to('nm').magnitude)
    delta_x = (HANN_FACTOR * (lambda_0**2 / delta_lambda) / (delta_n_0 * np.tan(ALPHA))).to('mm')

    if delta_x > D_MAX:
        raise ValueError(f"Course {delta_x:.2f~} > max {D_MAX:~} "
            "(résolution spectrale trop petite ou fenêtre spectrale trop grande).")

    v = (delta_x / T_acq).to('mm/s')
    if v > V_MAX:
        v = V_MAX
        T_acq = (delta_x / v).to('s')

    # Maximum birefringence over [lambda_min, lambda_max] (normal dispersion: max at lambda_min)
    delta_n_max = ALPHA_BBO.delta_n(lambda_min.to('nm').magnitude)
    fe = (n_q * delta_n_max * np.tan(ALPHA) * v / lambda_min).to('Hz')
    if fe > FE_MAX:
        raise ValueError(f"fe ({fe:.1f~}) dépasse la limite de la carte ({FE_MAX:~}).")
    N = int(np.ceil((T_acq * fe).to('dimensionless').magnitude))

    return delta_x, v, T_acq, fe, N

# Convert the time-domain interferogram into a calibrated wavelength spectrum using CalibrationFactory.
def calcul_spectre(signal, fe, v, lambda_min, lambda_max, calibration_name='Sellmeier'):
    # Time -> crystal thickness difference
    t = np.arange(len(signal)) / fe
    thickness_nm = (v * t * np.tan(ALPHA)).to('nm').magnitude

    # Wavelength grid in nm
    wl_grid = np.linspace(lambda_min.to('nm').magnitude, lambda_max.to('nm').magnitude, 2000)

    # Compute the calibrated FFT spectrum
    cal = CalibrationFactory.create(calibration_name)
    wl_nm, spectre = cal.spectrum(thickness_nm, signal, wavelength_nm=wl_grid)

    return wl_nm * ureg.nm, spectre
