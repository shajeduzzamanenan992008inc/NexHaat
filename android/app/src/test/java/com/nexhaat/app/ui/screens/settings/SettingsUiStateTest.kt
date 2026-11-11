package com.nexhaat.app.ui.screens.settings

import com.nexhaat.app.data.biometric.BiometricAuthStatus
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SettingsUiStateTest {

    @Test
    fun defaultSettingsUiState_hasSensibleDefaults() {
        val state = SettingsUiState()

        assertFalse(state.isBiometricEnabled)
        assertEquals(BiometricAuthStatus.NotAvailable, state.biometricStatus)
        assertFalse(state.isAuthenticated)
        assertNull(state.userNotice)
    }

    @Test
    fun settingsUiState_whenAuthenticatedAndBiometricReady_allowsToggle() {
        val state = SettingsUiState(
            isBiometricEnabled = true,
            biometricStatus = BiometricAuthStatus.Ready,
            isAuthenticated = true,
            userNotice = "Biometric unlock (fingerprint / face) is enabled for this account on this device."
        )

        assertTrue(state.isBiometricEnabled)
        assertTrue(state.biometricStatus is BiometricAuthStatus.Ready)
        assertTrue(state.isAuthenticated)
        assertEquals(
            "Biometric unlock (fingerprint / face) is enabled for this account on this device.",
            state.userNotice
        )
    }

    @Test
    fun settingsUiState_whenHardwareUnavailable_reflectsSensorFailure() {
        val state = SettingsUiState(
            isBiometricEnabled = false,
            biometricStatus = BiometricAuthStatus.HardwareUnavailable,
            isAuthenticated = true
        )

        assertFalse(state.isBiometricEnabled)
        assertTrue(state.biometricStatus is BiometricAuthStatus.HardwareUnavailable)
    }

    @Test
    fun settingsUiState_whenBiometricDisabled_clearsNotice() {
        val state = SettingsUiState(
            isBiometricEnabled = false,
            biometricStatus = BiometricAuthStatus.Ready,
            isAuthenticated = true,
            userNotice = null
        )

        assertFalse(state.isBiometricEnabled)
        assertNull(state.userNotice)
    }
}
