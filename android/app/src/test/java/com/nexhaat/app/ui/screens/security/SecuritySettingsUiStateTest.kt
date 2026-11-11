package com.nexhaat.app.ui.screens.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SecuritySettingsUiStateTest {

    @Test
    fun defaultSecuritySettingsUiState_hasSensibleDefaults() {
        val state = SecuritySettingsUiState()

        assertFalse(state.isTotpEnabled)
        assertNull(state.totpSetupData)
        assertFalse(state.isSettingUpTotp)
        assertEquals("", state.verificationCode)
        assertTrue(state.backupCodes.isEmpty())
        assertFalse(state.isBiometricSupported)
        assertFalse(state.isBiometricEnabled)
        assertFalse(state.isLoading)
        assertNull(state.error)
        assertNull(state.successMessage)
    }

    @Test
    fun securitySettingsUiState_withBiometricEnabled_reflectsActiveState() {
        val state = SecuritySettingsUiState(
            isBiometricSupported = true,
            isBiometricEnabled = true,
            successMessage = "Biometric unlock enabled for signing into the app!"
        )

        assertTrue(state.isBiometricSupported)
        assertTrue(state.isBiometricEnabled)
        assertEquals("Biometric unlock enabled for signing into the app!", state.successMessage)
    }

    @Test
    fun securitySettingsUiState_whenBiometricDisabled_updatesCleanly() {
        val state = SecuritySettingsUiState(
            isBiometricSupported = true,
            isBiometricEnabled = false,
            successMessage = "Biometric authentication disabled."
        )

        assertTrue(state.isBiometricSupported)
        assertFalse(state.isBiometricEnabled)
        assertEquals("Biometric authentication disabled.", state.successMessage)
    }
}
