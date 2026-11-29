# -*- coding: utf-8 -*-
"""
Created the 27/11/2026

@author: Mehdi Danhiez and Jules Cochin

Input parameter for the spectrometer project with Raspberry Pi

"""

import numpy as np
from pymodaq_data import Q_, ureg

from pymodaq_plugins_ftir.hardware.twins.calibration_factory import CalibrationFactory


# Constantes matérielles avec leurs unités
DELTA_N = 0.118          # Biréfringence approximative de l'α-BBO (sans unité)
ALPHA = Q_(15, 'deg')    # Angle au sommet du prisme (wedge)
D_MAX = Q_(25, 'mm')     # Course maximale de la platine / du wedge
V_MAX = Q_(20, 'mm/s')   # Vitesse maximale de la platine SmarAct
FE_MAX = Q_(100, 'kHz')  # Fréquence d'échantillonnage max de la carte MCC 128


def calcul_parametres(lambda_min, lambda_max, delta_lambda, T_acq, n_q):
    """Calcule (delta_x, v, T_acq, fe, N) à partir des 5 consignes."""

    # Vérifications
    if lambda_min <= 0 or lambda_max <= lambda_min:
        raise ValueError("Il faut 0 < lambda_min < lambda_max.")
    if delta_lambda <= 0 or delta_lambda >= (lambda_max - lambda_min):
        raise ValueError("delta_lambda doit être > 0 et inférieur à la fenêtre spectrale.")
    if T_acq <= 0:
        raise ValueError("T_acq doit être strictement positif.")
    if n_q < 2:
        raise ValueError("Critère de Shannon non respecté : il faut n_q >= 2.")

    lambda_0 = (lambda_min + lambda_max) / 2
    delta_x = ((lambda_0**2 / delta_lambda) / (DELTA_N * np.tan(ALPHA))).to('mm')

    if delta_x > D_MAX:
        raise ValueError(f"Course {delta_x:.2f~} > max {D_MAX:~} "
            "(résolution spectrale trop petite ou fenêtre spectrale trop grande).")

    v = (delta_x / T_acq).to('mm/s')
    if v > V_MAX:
        v = V_MAX
        T_acq = (delta_x / v).to('s')


    fe = (n_q * DELTA_N * np.tan(ALPHA) * v / lambda_min).to('Hz')
    if fe > FE_MAX:
        raise ValueError(f"fe ({fe:.1f}) dépasse la limite de la carte ({FE_MAX}).")
    N = int(np.ceil((T_acq * fe).to('dimensionless').magnitude))

    return delta_x, v, T_acq, fe, N


def calcul_spectre(signal, fe, v, lambda_min, lambda_max, calibration_name='Sellmeier'):
    """Fait le lien entre tes paramètres et la FFT de CalibrationFactory."""
    # Temps -> épaisseur de cristal
    t = np.arange(len(signal)) / fe
    thickness_nm = (v * t * np.tan(ALPHA)).to('nm').magnitude

    # Tableau de longueurs d'onde en nm
    wl_grid = np.linspace(lambda_min.to('nm').magnitude, lambda_max.to('nm').magnitude, 2000)

    # Appel à la FFT de la calibration
    cal = CalibrationFactory.create(calibration_name)
    wl_nm, spectre = cal.spectrum(thickness_nm, signal, wavelength_nm=wl_grid)

    return wl_nm * ureg.nm, spectre

