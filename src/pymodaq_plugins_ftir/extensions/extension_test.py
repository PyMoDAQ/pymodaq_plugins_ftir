# -*- coding: utf-8 -*-
"""DashBoard extension for the TWINS FTIR spectrometer (Mehdi Danhiez & Jules Cochin)."""

import sys
from qtpy import QtWidgets
from pymodaq_gui import utils as gutils
from pymodaq_gui.qt_utils import mkQApp
from pymodaq_gui.plotting.data_viewers.viewer1D import Viewer1D
from pymodaq_gui.utils.status_palette import Status
from pymodaq_data.data import DataCalculated, DataToExport, Axis
from pymodaq.utils.custom_ext import CustomExt
from pymodaq.utils.data import DataActuator

from pymodaq_plugins_ftir.hardware.twins.calculations import calcul_parametres, calcul_spectre, Q_

EXTENSION_NAME = 'FTIR Spectrometer'
CLASS_NAME = 'FTIRExtension'

class FTIRExtension(CustomExt):

    params = [
        {'title': 'User Inputs', 'name': 'entrees', 'type': 'group', 'children': [
            {'title': 'Lambda min (nm)', 'name': 'l_min', 'type': 'float', 'value': 400.0, 'min': 1.0},
            {'title': 'Lambda max (nm)', 'name': 'l_max', 'type': 'float', 'value': 800.0, 'min': 2.0},
            {'title': 'Resolution dLambda (nm)', 'name': 'dl', 'type': 'float', 'value': 5.0, 'min': 0.1},
            {'title': 'Acquisition time (s)', 'name': 't_acq', 'type': 'float', 'value': 3.0, 'min': 0.01},
            {'title': 'Oversampling n_q', 'name': 'nq', 'type': 'int', 'value': 10, 'min': 2},
            {'title': 'FFT calibration', 'name': 'calibration', 'type': 'list',
             'limits': ['Sellmeier', 'Single point'], 'value': 'Sellmeier'},
        ]},
        {'title': 'Calculated Parameters', 'name': 'calculs', 'type': 'group', 'children': [
            {'title': 'State', 'name': 'etat', 'type': 'multistate_led',
             'limits': 'status', 'value': Status.IDLE},
            {'title': 'Travel range Delta_x (mm)', 'name': 'delta_x', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Velocity v (mm/s)', 'name': 'vitesse', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Sampling frequency fe (Hz)', 'name': 'fe', 'type': 'float', 'value': 0.0, 'readonly': True},
            {'title': 'Number of points N', 'name': 'n_pts', 'type': 'int', 'value': 0, 'readonly': True},
        ]},
    ]

    # Initialize the FTIR extension user interface and compute initial scan parameters.
    def __init__(self, dockarea, dashboard):
        super().__init__(dockarea, dashboard, add_toolbar_break=False)
        self.setup_ui()
        self.compute_parameters()

    # Create and lay out the parameter tree dock alongside the 1D interferogram and spectrum viewers.
    def setup_docks_and_widgets(self):
        dock_settings = gutils.Dock('FTIR Parameters', size=(350, 350))
        self.dockarea.addDock(dock_settings, 'left')
        dock_settings.addWidget(self.settings_tree)

        dock_interf = gutils.Dock('Interferogram I(t)', size=(600, 300))
        self.dockarea.addDock(dock_interf, 'right')
        self.viewer_interf = Viewer1D(QtWidgets.QWidget())
        dock_interf.addWidget(self.viewer_interf.parent)

        dock_spec = gutils.Dock('Spectrum I(lambda)', size=(600, 300))
        self.dockarea.addDock(dock_spec, 'bottom', dock_interf)
        self.viewer_spec = Viewer1D(QtWidgets.QWidget())
        dock_spec.addWidget(self.viewer_spec.parent)

    # Set up the File menu and attach the shared DashBoard toolbar.
    def setup_menus_and_toolbars(self, menubar=None):
        self.add_menu('file', 'File')
        self.create_dashboard_toolbar(add_break=False)

    # Register the Quit and checkable Grab actions in the toolbar and menu.
    def setup_actions(self):
        self.add_action('quit', 'Quit', 'close2', 'Quit the extension', toolbar=self.toolbar, menu='file')
        self.add_action('grab', 'Grab', 'play', 'Start FTIR acquisition', checkable=True, toolbar=self.toolbar)

    # Connect UI actions to their handler slots.
    def connect_things(self):
        self.connect_action('quit', self.quit_fun)
        self.connect_action('grab', self.grab)

    # Toggle the DashBoard window visibility and remove its close callback when the extension closes.
    def show_dashboard(self, show=None):
        super().show_dashboard(show)
        if self.dashboard is not None and not self.mainwindow.isVisible():
            del self.dashboard.mainwindow.closeEvent

    # Update the status LED and the bottom status bar message.
    def _set_status(self, message, state=Status.IDLE, wait_time=8000):
        self.settings.child('calculs', 'etat').setValue(state)
        self.update_status(message, wait_time=wait_time)

    # Recompute the scan and acquisition parameters whenever a user input value is modified.
    def value_changed(self, param):
        if param.name() in ('l_min', 'l_max', 'dl', 't_acq', 'nq'):
            self.compute_parameters()

    # Calculate physical scan parameters and display them in the settings tree.
    def compute_parameters(self):
        self.lambda_min = Q_(self.settings['entrees', 'l_min'], 'nm')
        self.lambda_max = Q_(self.settings['entrees', 'l_max'], 'nm')
        dl = Q_(self.settings['entrees', 'dl'], 'nm')
        t_acq = Q_(self.settings['entrees', 't_acq'], 's')
        n_q = self.settings['entrees', 'nq']

        self.delta_x, self.v, self.T_acq, self.fe, self.N = calcul_parametres(
            self.lambda_min, self.lambda_max, dl, t_acq, n_q)

        self.settings.child('entrees', 't_acq').setValue(round(self.T_acq.to('s').magnitude, 4))
        self.settings.child('calculs', 'delta_x').setValue(round(self.delta_x.to('mm').magnitude, 4))
        self.settings.child('calculs', 'vitesse').setValue(round(self.v.to('mm/s').magnitude, 4))
        self.settings.child('calculs', 'fe').setValue(round(self.fe.to('Hz').magnitude, 2))
        self.settings.child('calculs', 'n_pts').setValue(self.N)
        self._set_status('Valid parameters')

    # Stop actuator motion and detector acquisition, reset the Grab button, and report the status.
    def _abort_scan(self, message, state=Status.IDLE):
        self.set_action_checked('grab', False)
        mm = self.modules_manager
        if mm.actuators:
            mm.actuators[0].stop_motion()
        if mm.detectors:
            mm.detectors[0].stop_grab()
        self._set_status(message, state=state)

    # Configure FTIRStageSim and FTIRCardSim directly and move the stage to the scan start position.
    def grab(self, state):
        if not state:
            self._abort_scan('FTIR acquisition aborted.')
            return
        self.compute_parameters()

        mm = self.modules_manager
        mm.selected_actuators_name = mm.actuators_name[:1]
        mm.selected_detectors_name = mm.detectors_name[:1]
        if not mm.actuators or not mm.detectors:
            self._abort_scan('Add FTIRStageSim and FTIRCardSim to the DashBoard first.', state=Status.WARNING)
            return

        stage, card = mm.actuators[0], mm.detectors[0]
        stage.settings.child('actuator_settings', 'velocity').setValue(self.v.to('mm/s').magnitude)
        card.settings.child('detector_settings', 'rate').setValue(self.fe.to('Hz').magnitude)
        card.settings.child('detector_settings', 'n_samples').setValue(self.N)
        card.settings.child('detector_settings', 'channels', 'diff').setValue(True)

        start_mm = -self.delta_x.to('mm').magnitude / 2
        self._set_status(f'Moving to start position ({start_mm:.3f} mm)...', state=Status.RUNNING)
        mm.move_actuators_with_callback(
            DataToExport('actuators', data=[DataActuator(stage.title, data=start_mm, units='mm')]),
            callback=self.on_stage_move_done,
        )
        mm.actuators_timeout_timer.stop()

    # Launch the continuous stage scan to the end position concurrently with the detector acquisition.
    def on_stage_move_done(self, dte_act):
        if not self.is_action_checked('grab'):
            return
        stop_mm = self.delta_x.to('mm').magnitude / 2
        self._set_status(f'Scanning ({-stop_mm:.3f} -> {stop_mm:.3f} mm)...', state=Status.RUNNING)
        self.modules_manager.actuators[0].move_abs(DataActuator(data=stop_mm, units='mm'))
        self.modules_manager.grab_data_with_callback(callback=self.on_grab_done)
        self.modules_manager.detectors_timeout_timer.stop()

    # Plot the acquired time-domain interferogram from FTIRCardSim and compute and display the FTIR spectrum.
    def on_grab_done(self, dte):
        if not self.is_action_checked('grab'):
            return
        self.set_action_checked('grab', False)
        dwa = dte.get_data_from_name('Amplified difference')
        self.viewer_interf.show_data(dwa)

        wl, spectre = calcul_spectre(
            dwa.data[0], self.fe, self.v, self.lambda_min, self.lambda_max, self.settings['entrees', 'calibration'])
        self.viewer_spec.show_data(DataCalculated('Spectrum', data=[spectre], axes=[Axis('Wavelength', units='nm', data=wl.to('nm').magnitude)]))
        self._set_status('FTIR scan and spectrum calculation completed.')

    # Allow closing the extension only when no FTIR acquisition is currently running.
    def _quit_fun(self):
        if self.is_action_checked('grab'):
            self._set_status('Stop the FTIR acquisition before closing the extension.', state=Status.WARNING)
            return False
        return True

# Launch a hidden DashBoard and open the standalone FTIR Spectrometer extension window.
def main():
    from pymodaq.dashboard import load_dashboard_with_arguments
    from pymodaq.utils.gui_utils.loader_utils import create_extension

    app = mkQApp('FTIR')
    win, dashboard, _ = load_dashboard_with_arguments(show_dashboard=False, load_extension=False)
    win.mainwindow.setVisible(False)
    win_ext, ext = create_extension(dashboard, FTIRExtension, show_extension=True)
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
