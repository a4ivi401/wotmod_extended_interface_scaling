# -*- coding: utf-8 -*-
# Extended Interface Scaling Mod for Mir Tankov
# Official Author: f1nder
# Version: {{VERSION}}

import json
import os
import BigWorld
import GUI
import Settings
import gui.shared.utils.graphics as graphics
from account_helpers.settings_core.options import InterfaceScaleSetting

MOD_VERSION = '{{VERSION}}'
CONFIG_DIR = os.path.join('mods', 'configs', 'extended_interface_scaling')
CONFIG_PATH = os.path.join(CONFIG_DIR, 'config.json')
CONFIRM_TIMEOUT = 15

DEFAULT_CONFIG = {
    'enabled': True,
    'scale': 0.0,
    'confirm_timeout': CONFIRM_TIMEOUT,
    'scales': [0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95,
               1.0, 1.05, 1.1, 1.15, 1.2, 1.25, 1.3, 1.35, 1.4, 1.45,
               1.5, 1.55, 1.6, 1.65, 1.7, 1.75, 1.8, 1.85, 1.9, 1.95, 2.0]
}

config = DEFAULT_CONFIG.copy()
_original_getInterfaceScalesList = None
_PREFS_KEY = 'interfaceScale'

# --- Confirmation state ---
_confirmState = {
    'pending': False,
    'prevScale': None,
    'prevIndex': None,
    'isReverting': False,
}


def saveConfig():
    try:
        with open(CONFIG_PATH, 'w') as f:
            json.dump(config, f, indent=4)
    except Exception as e:
        print '[ExtInterfaceScale] Failed to save config:', e


def loadConfig():
    global config
    if not os.path.exists(CONFIG_DIR):
        try:
            os.makedirs(CONFIG_DIR)
        except Exception as e:
            print '[ExtInterfaceScale] Failed to create config dir:', e
    if not os.path.exists(CONFIG_PATH):
        saveConfig()
    else:
        try:
            with open(CONFIG_PATH, 'r') as f:
                loaded = json.load(f)
            for key in DEFAULT_CONFIG:
                if key not in loaded:
                    loaded[key] = DEFAULT_CONFIG[key]
            loaded['scale'] = float(loaded.get('scale', 0.0))
            config = loaded
        except Exception as e:
            print '[ExtInterfaceScale] Failed to read config:', e
            config = DEFAULT_CONFIG.copy()


def getOriginalAutoScale():
    global _original_getInterfaceScalesList
    try:
        s = _original_getInterfaceScalesList(BigWorld.screenSize())
        if s and len(s) > 1:
            return s[-1]
    except Exception:
        pass
    return 1.0


def applyScale(scale):
    try:
        width, height = GUI.screenResolution()[:2]
        from gui.shared import event_dispatcher
        event_dispatcher.changeAppResolution(width, height, scale)
        from gui.shared.utils.monitor_settings import g_monitorSettings
        g_monitorSettings.setGlyphCache(scale)
    except Exception as e:
        print '[ExtInterfaceScale] Error applying scale:', e


def writeScaleToPrefs(value):
    """Write scale float directly into preferences.xml via Settings API."""
    try:
        prefs = Settings.g_instance.userPrefs
        if prefs is not None:
            prefs.writeFloat(_PREFS_KEY, float(value))
            print '[ExtInterfaceScale] Wrote %.2f to preferences.xml key "%s"' % (value, _PREFS_KEY)
    except Exception as e:
        print '[ExtInterfaceScale] Error writing to prefs:', e


def _revertScale():
    if not _confirmState['pending']:
        return
    prev = _confirmState['prevScale']
    prevIdx = _confirmState['prevIndex']
    
    _confirmState['pending'] = False
    _confirmState['prevScale'] = None
    _confirmState['prevIndex'] = None
    
    if prev is not None and prevIdx is not None:
        print '[ExtInterfaceScale] Reverting to scale: %.2f (index: %s)' % (prev, prevIdx)
        
        # Block dialog from showing during revert
        _confirmState['isReverting'] = True
        
        try:
            # 1. Update our config and prefs immediately
            config['scale'] = prev
            saveConfig()
            writeScaleToPrefs(prev)
            
            # 2. Tell the game to apply the old setting index
            # This updates the UI dropdown AND calls _set again (which we block)
            from helpers import dependency
            from skeletons.account_helpers.settings_core import ISettingsCore
            settingsCore = dependency.instance(ISettingsCore)
            settingsCore.applySetting('interfaceScale', prevIdx)
            
            # 3. Force the resolution update just in case
            applyScale(prev)
        except Exception as e:
            print '[ExtInterfaceScale] Error during revert:', e
        finally:
            _confirmState['isReverting'] = False


def _onDialogResult(result):
    from gui.Scaleform.daapi.view.dialogs import DIALOG_BUTTON_ID
    if result == DIALOG_BUTTON_ID.SUBMIT:
        _confirmState['pending'] = False
        _confirmState['prevScale'] = None
        _confirmState['prevIndex'] = None
        print '[ExtInterfaceScale] Scale confirmed by user.'
    else:
        _revertScale()


def _showConfirmDialog(prevScale, newScale, prevIndex):
    if _confirmState['pending']:
        return
        
    _confirmState['pending'] = True
    _confirmState['prevScale'] = prevScale
    _confirmState['prevIndex'] = prevIndex
    
    timeout = config.get('confirm_timeout', CONFIRM_TIMEOUT)
    try:
        from gui.Scaleform.daapi.view.dialogs import SimpleDialogMeta, ConfirmDialogButtons
        from gui import DialogsInterface
        meta = SimpleDialogMeta(
            title='Extended Interface Scaling',
            message='Scale changed: %.2f -> %.2f\nKeep these settings?' % (prevScale, newScale),
            buttons=ConfirmDialogButtons(submit='Accept', close='Revert'),
            timer=timeout
        )
        DialogsInterface.showDialog(meta, _onDialogResult)
        print '[ExtInterfaceScale] Confirm dialog shown: %ds (%.2f -> %.2f)' % (timeout, prevScale, newScale)
    except Exception as e:
        print '[ExtInterfaceScale] Dialog error, reverting immediately:', e
        _revertScale()


def _applyConfigScaleDeferred():
    """Called after GUI is loaded. Writes config scale to preferences.xml and forces it."""
    configScale = float(config.get('scale', 0.0))
    if configScale > 0.0:
        finalScale = configScale
    else:
        finalScale = getOriginalAutoScale()

    print '[ExtInterfaceScale] Deferred apply: config=%.2f final=%.2f' % (configScale, finalScale)

    # Write directly to preferences.xml so the game's own systems use this value
    writeScaleToPrefs(configScale)

    # Also patch __userData on the live InterfaceScaleSetting instance
    try:
        from helpers import dependency
        from skeletons.account_helpers.settings_core import ISettingsCore
        settingsCore = dependency.instance(ISettingsCore)
        setting = settingsCore.getSetting('interfaceScale')
        if setting and hasattr(setting, '_InterfaceScaleSetting__userData'):
            setting._InterfaceScaleSetting__userData = configScale
            print '[ExtInterfaceScale] Patched __userData = %.2f' % configScale
    except Exception as e:
        print '[ExtInterfaceScale] Could not patch __userData:', e

    # Force the actual resolution change
    applyScale(finalScale)

    # Notify the scale manager
    try:
        from helpers import dependency
        from skeletons.account_helpers.settings_core import ISettingsCore
        settingsCore = dependency.instance(ISettingsCore)
        settingsCore.interfaceScale.changeScale(finalScale)
    except Exception as e:
        print '[ExtInterfaceScale] Could not notify scaleManager:', e


def init():
    global _original_getInterfaceScalesList
    print '[ExtInterfaceScale] Initializing v%s...' % MOD_VERSION
    loadConfig()

    if not config.get('enabled', True):
        print '[ExtInterfaceScale] Disabled in config.'
        return

    _original_getInterfaceScalesList = graphics.getInterfaceScalesList

    # --- STEP 1: Write config scale to preferences.xml IMMEDIATELY ---
    # This ensures the game reads OUR value before InterfaceScaleSetting.__init__ runs
    configScale = float(config.get('scale', 0.0))
    if configScale > 0.0:
        writeScaleToPrefs(configScale)
        print '[ExtInterfaceScale] Pre-wrote scale %.2f to prefs before game init' % configScale
    else:
        # For auto scale, write the original auto scale value to prevent
        # the modded getInterfaceScalesList from returning wrong last element
        autoScale = getOriginalAutoScale()
        writeScaleToPrefs(autoScale)
        print '[ExtInterfaceScale] Pre-wrote auto scale %.2f to prefs' % autoScale

    # --- Hook getInterfaceScalesList ---
    def hooked_getInterfaceScalesList(size):
        scales = [0.0]
        custom = config.get('scales', DEFAULT_CONFIG['scales'])
        scales.extend(sorted(list(set([float(s) for s in custom]))))
        return scales

    graphics.getInterfaceScalesList = hooked_getInterfaceScalesList

    # --- Hook __getScale ---
    def hooked_getScale(self):
        ud = self._InterfaceScaleSetting__userData
        if ud == self.AUTO_SCALE or ud == 0.0:
            return getOriginalAutoScale()
        return ud

    InterfaceScaleSetting._InterfaceScaleSetting__getScale = hooked_getScale

    # --- Hook _set with confirm dialog ---
    original_set = InterfaceScaleSetting._set

    def hooked_set(self, index):
        # Prevent tracking/dialogs if we are currently reverting
        if _confirmState.get('isReverting', False):
            original_set(self, index)
            return

        try:
            prevScale = self.settingsCore.interfaceScale.get()
            # The dropdown uses an index into the options array. 
            # We must get the current index to revert it later.
            opts = self.settingsCore.interfaceScale.getScaleOptions()
            try:
                prevIndex = opts.index(prevScale)
            except ValueError:
                # If current scale isn't in options, assume AUTO (0)
                prevIndex = InterfaceScaleSetting.AUTO_SCALE
        except Exception:
            prevScale = None
            prevIndex = InterfaceScaleSetting.AUTO_SCALE

        original_set(self, index)
        
        scaleOptions = self.settingsCore.interfaceScale.getScaleOptions()
        if index >= len(scaleOptions):
            chosen = 0.0
        else:
            chosen = float(scaleOptions[int(index)])
            
        # We don't save to config here yet! That is handled by onSettingsChanged.
        # But we DO write to prefs so it persists if the game crashes.
        writeScaleToPrefs(chosen)
        
        newScale = getOriginalAutoScale() if chosen == 0.0 else chosen
        if prevScale is not None and abs(prevScale - newScale) > 0.001:
            _showConfirmDialog(prevScale, newScale, prevIndex)

    InterfaceScaleSetting._set = hooked_set

    # --- Hook InterfaceScaleManager ---
    from account_helpers.settings_core.InterfaceScaleManager import InterfaceScaleManager
    from account_helpers.settings_core import settings_constants

    original_onSettingsChanged = InterfaceScaleManager.onSettingsChanged

    def hooked_onSettingsChanged(self, diff):
        if settings_constants.GRAPHICS.INTERFACE_SCALE in diff:
            clean = dict(diff)
            clean.pop(settings_constants.GRAPHICS.INTERFACE_SCALE)
            if clean:
                original_onSettingsChanged(self, clean)
            index = int(diff[settings_constants.GRAPHICS.INTERFACE_SCALE])
            options = self.getScaleOptions()
            if index == InterfaceScaleSetting.AUTO_SCALE or index >= len(options):
                self.changeScale(getOriginalAutoScale())
            else:
                self.changeScale(options[index])
        else:
            original_onSettingsChanged(self, diff)

    InterfaceScaleManager.onSettingsChanged = hooked_onSettingsChanged

    def hooked_scaleChanged(self):
        configScale = float(config.get('scale', 0.0))
        if configScale > 0.0:
            self.changeScale(configScale)
        else:
            self.changeScale(getOriginalAutoScale())

    InterfaceScaleManager.scaleChanged = hooked_scaleChanged

    # --- Deferred apply after full GUI load ---
    BigWorld.callback(5.0, _applyConfigScaleDeferred)

    print '[ExtInterfaceScale] Initialized. config scale=%.2f' % configScale

try:
    init()
except Exception as e:
    print '[ExtInterfaceScale] Init error:', e
