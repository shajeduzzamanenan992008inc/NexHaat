document.addEventListener('DOMContentLoaded', () => {
    const signUpButton = document.getElementById('signUp');
    const signInButton = document.getElementById('signIn');
    const container = document.getElementById('container');
    const signupForm = document.getElementById('signupForm');
    const loginForm = document.getElementById('loginForm');
    const signupNameInput = document.getElementById('signupName');
    const signupEmailInput = document.getElementById('signupEmail');
    const signupPass = document.getElementById('signupPass');
    const pwBar = document.getElementById('pwBar');
    const pwText = document.getElementById('pwText');
    const socialButtons = document.querySelectorAll('.social[data-provider]');
    const STORAGE_KEY = 'enanWebUsers';

    const redirectToSite = () => {
        window.location.href = 'home.html';
    };

    if (signUpButton && signInButton && container) {
        signUpButton.addEventListener('click', () => {
            container.classList.add('right-panel-active');
        });

        signInButton.addEventListener('click', () => {
            container.classList.remove('right-panel-active');
        });
    }

    const loginEmailInput = document.getElementById('loginEmail');
    const loginPasswordInput = document.getElementById('loginPassword');
    const loginError = document.getElementById('loginError');
    const forgotPasswordLink = document.querySelector('.forgot-password');
    const passwordToggleButtons = document.querySelectorAll('.toggle-password');
    const correctEmail = 'enan992008microsoft.info@gmail.com';
    const correctPassword = 'Enan992008Shajed';
    const providerLabels = {
        google: 'Google',
        apple: 'Apple',
        github: 'GitHub'
    };

    const getSavedUsers = () => {
        try {
            const raw = localStorage.getItem(STORAGE_KEY);
            if (!raw) return [];
            const users = JSON.parse(raw);
            return Array.isArray(users) ? users : [];
        } catch {
            return [];
        }
    };

    const saveUsers = (users) => {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(users));
    };

    const hashPassword = async (password) => {
        const encoder = new TextEncoder();
        const data = encoder.encode(password);
        const hashBuffer = await crypto.subtle.digest('SHA-256', data);
        return Array.from(new Uint8Array(hashBuffer))
            .map((b) => b.toString(16).padStart(2, '0'))
            .join('');
    };

    const upsertUser = (userData) => {
        const users = getSavedUsers();
        const existingIndex = users.findIndex((user) => user.email === userData.email);

        if (existingIndex >= 0) {
            users[existingIndex] = {
                ...users[existingIndex],
                ...userData
            };
        } else {
            users.push(userData);
        }

        saveUsers(users);
    };

    if (signupForm) {
        signupForm.addEventListener('submit', async (e) => {
            e.preventDefault();

            const name = signupNameInput?.value.trim() || '';
            const email = signupEmailInput?.value.trim().toLowerCase() || '';
            const password = signupPass?.value || '';

            if (!name || !email || !password) {
                alert('Please fill all signup fields.');
                return;
            }

            const passwordHash = await hashPassword(password);
            const userData = {
                name,
                email,
                passwordHash
            };

            upsertUser(userData);
            localStorage.setItem('enanWebCurrentUser', email);
            alert('Signup successful. Your account has been saved.');
            redirectToSite();
        });
    }

    socialButtons.forEach((button) => {
        button.addEventListener('click', (e) => {
            e.preventDefault();

            const provider = button.dataset.provider || 'social';
            const providerTitle = providerLabels[provider] || 'Social';
            const parentForm = button.closest('form');
            const isSignupFlow = parentForm?.id === 'signupForm';
            const enteredEmail = prompt(`Enter your email to continue with ${providerTitle}:`);
            const email = (enteredEmail || '').trim().toLowerCase();

            if (!email) {
                return;
            }

            if (isSignupFlow) {
                const socialUser = {
                    name: `${providerTitle} User`,
                    email,
                    password: '',
                    provider
                };

                upsertUser(socialUser);
                localStorage.setItem('enanWebCurrentUser', email);
                alert(`${providerTitle} registration successful.`);
                redirectToSite();
                return;
            }

            const users = getSavedUsers();
            const matchedUser = users.find((user) => user.email === email && user.provider === provider);

            if (!matchedUser) {
                const accountWithDifferentProvider = users.find((user) => user.email === email && user.provider);

                if (accountWithDifferentProvider) {
                    const differentProvider = providerLabels[accountWithDifferentProvider.provider] || 'another provider';
                    if (loginError) {
                        loginError.textContent = `This account is registered with ${differentProvider}. Use that button.`;
                    }
                    return;
                }
            }

            if (!matchedUser) {
                if (loginError) {
                    loginError.textContent = `No account found for ${email}. Please sign up first.`;
                }
                return;
            }

            if (loginError) loginError.textContent = '';
            localStorage.setItem('enanWebCurrentUser', email);
            alert(`${providerTitle} login successful.`);
            redirectToSite();
        });
    });

    if (loginForm) {
        loginForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const email = loginEmailInput?.value.trim() || '';
            const password = loginPasswordInput?.value || '';
            const normalizedEmail = email.toLowerCase();
            const users = getSavedUsers();
            const matchedUser = users.find((user) => user.email === normalizedEmail && user.password === password);
            const socialOnlyUser = users.find((user) => user.email === normalizedEmail && user.provider && !user.password);

            if (!matchedUser && socialOnlyUser) {
                const providerName = providerLabels[socialOnlyUser.provider] || 'social provider';
                if (loginError) {
                    loginError.textContent = `Use ${providerName} button to sign in for this account.`;
                }
                return;
            }

            if (matchedUser || (normalizedEmail === correctEmail.toLowerCase() && password === correctPassword)) {
                if (loginError) loginError.textContent = '';
                localStorage.setItem('enanWebCurrentUser', normalizedEmail);
                alert('Login successful. Redirecting to Enan Web.');
                redirectToSite();
            } else {
                if (loginError) {
                    loginError.textContent = 'Invalid email or password. Please try again.';
                }
            }
        });
    }

    if (loginEmailInput) {
        loginEmailInput.addEventListener('input', () => {
            if (loginError) loginError.textContent = '';
        });
    }

    if (loginPasswordInput) {
        loginPasswordInput.addEventListener('input', () => {
            if (loginError) loginError.textContent = '';
        });
    }

    passwordToggleButtons.forEach((button) => {
        button.addEventListener('click', () => {
            const targetId = button.dataset.target;
            const targetInput = targetId ? document.getElementById(targetId) : null;

            if (!targetInput) {
                return;
            }

            const isHidden = targetInput.type === 'password';
            targetInput.type = isHidden ? 'text' : 'password';

            const isVisible = targetInput.type === 'text';
            button.setAttribute('aria-label', isVisible ? 'Hide password' : 'Show password');
            button.setAttribute('aria-pressed', String(isVisible));

            const icon = button.querySelector('i');
            if (icon) {
                icon.classList.remove('fa-eye', 'fa-eye-slash');
                icon.classList.add(isVisible ? 'fa-eye-slash' : 'fa-eye');
            }
        });
    });

    forgotPasswordLink?.addEventListener('click', (e) => {
        e.preventDefault();

        const enteredEmail = prompt('Enter your registered email:');
        const email = (enteredEmail || '').trim().toLowerCase();

        if (!email) {
            return;
        }

        const users = getSavedUsers();
        const existingIndex = users.findIndex((user) => user.email === email);

        if (existingIndex < 0) {
            alert('No account found with that email. Please sign up first.');
            return;
        }

        if (users[existingIndex].provider && !users[existingIndex].password) {
            const providerName = providerLabels[users[existingIndex].provider] || 'social provider';
            alert(`This account uses ${providerName} sign-in. Reset password from ${providerName}.`);
            return;
        }

        const newPassword = prompt('Enter your new password:') || '';
        if (!newPassword.trim()) {
            alert('Password reset cancelled.');
            return;
        }

        users[existingIndex] = {
            ...users[existingIndex],
            password: newPassword
        };
        saveUsers(users);

        if (loginEmailInput) {
            loginEmailInput.value = email;
        }
        if (loginPasswordInput) {
            loginPasswordInput.value = '';
            loginPasswordInput.focus();
        }
        if (loginError) loginError.textContent = '';

        alert('Password updated successfully. Please sign in with your new password.');
    });

    if (signupPass && pwBar && pwText) {
        signupPass.addEventListener('input', () => {
            const val = signupPass.value;
            let strength = 0;

            if (val.length > 5) strength++;
            if (val.length > 8) strength++;
            if (/[A-Z]/.test(val)) strength++;
            if (/[0-9]/.test(val)) strength++;
            if (/[^A-Za-z0-9]/.test(val)) strength++;

            switch (strength) {
                case 0:
                    pwBar.style.width = '0%';
                    pwText.innerText = 'Too Short';
                    pwBar.style.backgroundColor = '#ff4d4d';
                    break;
                case 1:
                case 2:
                    pwBar.style.width = '33%';
                    pwBar.style.backgroundColor = '#ff4d4d';
                    pwText.innerText = 'Weak';
                    break;
                case 3:
                case 4:
                    pwBar.style.width = '66%';
                    pwBar.style.backgroundColor = '#ffd11a';
                    pwText.innerText = 'Medium';
                    break;
                case 5:
                    pwBar.style.width = '100%';
                    pwBar.style.backgroundColor = '#2ecc71';
                    pwText.innerText = 'Strong';
                    break;
            }
        });
    }
});
