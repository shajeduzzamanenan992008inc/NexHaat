package com.nexhaat.app.ui.screens.security

import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.nexhaat.app.data.biometric.BiometricAuthStatus
import com.nexhaat.app.data.biometric.BiometricError
import com.nexhaat.app.data.biometric.BiometricPromptHelper
import com.nexhaat.app.data.biometric.BiometricStorage
import com.nexhaat.app.data.remote.NetworkResult
import com.nexhaat.app.data.remote.dto.TotpSetupDto
import com.nexhaat.app.data.repository.AuthRepository
import com.nexhaat.app.data.session.SessionManager
import com.nexhaat.app.data.session.SessionState
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.launch
import javax.inject.Inject

data class SecuritySettingsUiState(
    val isTotpEnabled: Boolean = false,
    val totpSetupData: TotpSetupDto? = null,
    val isSettingUpTotp: Boolean = false,
    val verificationCode: String = "",
    val backupCodes: List<String> = emptyList(),
    val isBiometricSupported: Boolean = false,
    val isBiometricEnabled: Boolean = false,
    val isLoading: Boolean = false,
    val error: String? = null,
    val successMessage: String? = null
)

@HiltViewModel
class SecuritySettingsViewModel @Inject constructor(
    private val authRepository: AuthRepository,
    private val biometricPromptHelper: BiometricPromptHelper,
    private val biometricStorage: BiometricStorage,
    private val sessionManager: SessionManager
) : ViewModel() {

    val biometricHelper: BiometricPromptHelper
        get() = biometricPromptHelper

    private val _uiState = MutableStateFlow(
        SecuritySettingsUiState(
            isBiometricSupported = biometricPromptHelper.getBiometricStatus() is BiometricAuthStatus.Ready,
            isBiometricEnabled = biometricStorage.isBiometricEnabled()
        )
    )
    val uiState: StateFlow<SecuritySettingsUiState> = _uiState.asStateFlow()

    init {
        viewModelScope.launch {
            sessionManager.state.collect { sessionState ->
                val user = (sessionState as? SessionState.Authenticated)?.user
                _uiState.value = _uiState.value.copy(
                    isBiometricEnabled = user?.let { biometricStorage.isBiometricEnabledForUser(it.id) }
                        ?: biometricStorage.isBiometricEnabled(),
                    isBiometricSupported = biometricPromptHelper.getBiometricStatus() is BiometricAuthStatus.Ready
                )
            }
        }
    }

    fun setVerificationCode(code: String) {
        val filtered = code.filter { it.isDigit() }.take(6)
        _uiState.value = _uiState.value.copy(verificationCode = filtered, error = null)
    }

    fun startTotpSetup() {
        if (_uiState.value.isLoading) return
        viewModelScope.launch {
            _uiState.value = _uiState.value.copy(isLoading = true, error = null)
            when (val result = authRepository.setupTotp()) {
                is NetworkResult.Success -> {
                    _uiState.value = _uiState.value.copy(
                        isLoading = false,
                        totpSetupData = result.data,
                        backupCodes = result.data.backupCodes,
                        isSettingUpTotp = true,
                        error = null
                    )
                }
                is NetworkResult.Error -> {
                    _uiState.value = _uiState.value.copy(
                        isLoading = false,
                        error = result.message
                    )
                }
                NetworkResult.Loading -> _uiState.value = _uiState.value.copy(isLoading = false)
            }
        }
    }

    fun verifyTotp() {
        val state = _uiState.value
        if (state.isLoading) return
        if (state.verificationCode.length != 6) {
            _uiState.value = state.copy(error = "Please enter the 6-digit code from your authenticator app.")
            return
        }

        viewModelScope.launch {
            _uiState.value = _uiState.value.copy(isLoading = true, error = null)
            when (val result = authRepository.verifyTotp(state.verificationCode)) {
                is NetworkResult.Success -> {
                    _uiState.value = _uiState.value.copy(
                        isLoading = false,
                        isTotpEnabled = true,
                        isSettingUpTotp = false,
                        verificationCode = "",
                        successMessage = "Two-Factor Authentication (2FA) is now enabled!"
                    )
                }
                is NetworkResult.Error -> {
                    _uiState.value = _uiState.value.copy(
                        isLoading = false,
                        error = result.message
                    )
                }
                NetworkResult.Loading -> _uiState.value = _uiState.value.copy(isLoading = false)
            }
        }
    }

    fun requestBiometricToggle(enabled: Boolean, activity: FragmentActivity?) {
        val user = (sessionManager.state.value as? SessionState.Authenticated)?.user
        if (user == null) {
            _uiState.value = _uiState.value.copy(
                isBiometricEnabled = false,
                error = "Sign in before configuring biometric settings."
            )
            return
        }

        if (!enabled) {
            sessionManager.setBiometricPreference(user.id, false)
            biometricStorage.clearBiometricPreference()
            _uiState.value = _uiState.value.copy(
                isBiometricEnabled = false,
                successMessage = "Biometric authentication disabled."
            )
            return
        }

        if (biometricPromptHelper.getBiometricStatus() !is BiometricAuthStatus.Ready) {
            _uiState.value = _uiState.value.copy(
                isBiometricEnabled = false,
                error = "Biometrics are not available or enrolled on this device."
            )
            return
        }

        if (activity != null) {
            if (!sessionManager.setBiometricPreference(user.id, true)) {
                _uiState.value = _uiState.value.copy(
                    isBiometricEnabled = false,
                    error = "Could not initialize secure biometric hardware."
                )
                return
            }

            biometricPromptHelper.showBiometricPrompt(
                activity = activity,
                title = "Confirm Fingerprint / Face",
                subtitle = "Verify your biometric identity to enable sign-in",
                description = "Touch the fingerprint sensor or glance at the camera to enable biometric sign-in for NexHaat.",
                negativeButtonText = "Cancel",
                onSuccess = {
                    _uiState.value = _uiState.value.copy(
                        isBiometricEnabled = true,
                        successMessage = "Biometric unlock enabled for signing into the app!"
                    )
                },
                onError = { error ->
                    sessionManager.setBiometricPreference(user.id, false)
                    biometricStorage.clearBiometricPreference()
                    _uiState.value = _uiState.value.copy(
                        isBiometricEnabled = false,
                        error = if (error is BiometricError.UserCanceled) null else error.message
                    )
                },
                onFailed = {
                    sessionManager.setBiometricPreference(user.id, false)
                    biometricStorage.clearBiometricPreference()
                    _uiState.value = _uiState.value.copy(
                        isBiometricEnabled = false,
                        error = "Biometric authentication failed. Try again."
                    )
                }
            )
        } else {
            toggleBiometric(true)
        }
    }

    fun toggleBiometric(enabled: Boolean) {
        val user = (sessionManager.state.value as? SessionState.Authenticated)?.user
        val userId = user?.id ?: biometricStorage.getBiometricUserId() ?: 1
        if (enabled) {
            val success = sessionManager.setBiometricPreference(userId, true)
            _uiState.value = _uiState.value.copy(
                isBiometricEnabled = success,
                successMessage = if (success) "Biometric unlock enabled." else null,
                error = if (!success) "Could not enable biometric unlock for session." else null
            )
        } else {
            sessionManager.setBiometricPreference(userId, false)
            biometricStorage.clearBiometricPreference()
            _uiState.value = _uiState.value.copy(
                isBiometricEnabled = false,
                successMessage = "Biometric authentication disabled."
            )
        }
    }

    fun cancelTotpSetup() {
        _uiState.value = _uiState.value.copy(isSettingUpTotp = false, verificationCode = "", error = null)
    }

    fun clearMessages() {
        _uiState.value = _uiState.value.copy(error = null, successMessage = null)
    }
}
