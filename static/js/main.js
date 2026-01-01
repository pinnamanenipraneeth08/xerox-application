/**
 * PrintXero - Main JavaScript File
 * Handles client-side interactions, form validation, and AJAX operations
 */

// ==================== Global Configuration ====================
const PrintXero = {
    config: {
        apiBaseUrl: '/api',
        csrfToken: document.querySelector('meta[name="csrf-token"]')?.content || '',
        debounceDelay: 300,
        toastDuration: 5000
    },
    
    // ==================== Utility Functions ====================
    utils: {
        // Format currency
        formatCurrency: (amount) => {
            return new Intl.NumberFormat('en-IN', {
                style: 'currency',
                currency: 'INR',
                minimumFractionDigits: 2
            }).format(amount);
        },
        
        // Format date
        formatDate: (dateString, options = {}) => {
            const date = new Date(dateString);
            const defaultOptions = {
                year: 'numeric',
                month: 'short',
                day: 'numeric',
                hour: '2-digit',
                minute: '2-digit'
            };
            return date.toLocaleDateString('en-IN', { ...defaultOptions, ...options });
        },
        
        // Format file size
        formatFileSize: (bytes) => {
            if (bytes === 0) return '0 Bytes';
            const k = 1024;
            const sizes = ['Bytes', 'KB', 'MB', 'GB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
        },
        
        // Debounce function
        debounce: (func, wait) => {
            let timeout;
            return function executedFunction(...args) {
                const later = () => {
                    clearTimeout(timeout);
                    func(...args);
                };
                clearTimeout(timeout);
                timeout = setTimeout(later, wait);
            };
        },
        
        // Throttle function
        throttle: (func, limit) => {
            let inThrottle;
            return function(...args) {
                if (!inThrottle) {
                    func.apply(this, args);
                    inThrottle = true;
                    setTimeout(() => inThrottle = false, limit);
                }
            };
        },
        
        // Generate random string
        generateRandomString: (length = 8) => {
            const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
            let result = '';
            for (let i = 0; i < length; i++) {
                result += chars.charAt(Math.floor(Math.random() * chars.length));
            }
            return result;
        },
        
        // Escape HTML
        escapeHtml: (text) => {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }
    },
    
    // ==================== API Functions ====================
    api: {
        // Make API request
        request: async (endpoint, options = {}) => {
            const defaultOptions = {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': PrintXero.config.csrfToken
                }
            };
            
            const mergedOptions = { ...defaultOptions, ...options };
            
            if (mergedOptions.body && typeof mergedOptions.body === 'object') {
                mergedOptions.body = JSON.stringify(mergedOptions.body);
            }
            
            try {
                const response = await fetch(`${PrintXero.config.apiBaseUrl}${endpoint}`, mergedOptions);
                const data = await response.json();
                
                if (!response.ok) {
                    const errorMessage = data.message || 'An error occurred';
                    console.error('API Error:', errorMessage);
                    return { success: false, error: errorMessage };
                }
                
                return { success: true, data };
            } catch (error) {
                console.error('API Error:', error);
                return { success: false, error: error.message || 'Network error occurred' };
            }
        },
        
        // GET request
        get: async (endpoint) => {
            return await PrintXero.api.request(endpoint);
        },
        
        // POST request
        post: async (endpoint, data) => {
            return await PrintXero.api.request(endpoint, { method: 'POST', body: data });
        },
        
        // PUT request
        put: async (endpoint, data) => {
            return await PrintXero.api.request(endpoint, { method: 'PUT', body: data });
        },
        
        // DELETE request
        delete: async (endpoint) => {
            return await PrintXero.api.request(endpoint, { method: 'DELETE' });
        }
    },
    
    // ==================== Toast Notifications ====================
    toast: {
        container: null,
        
        init: () => {
            PrintXero.toast.container = document.getElementById('toast-container');
            if (!PrintXero.toast.container) {
                PrintXero.toast.container = document.createElement('div');
                PrintXero.toast.container.id = 'toast-container';
                PrintXero.toast.container.className = 'position-fixed bottom-0 end-0 p-3';
                PrintXero.toast.container.style.zIndex = '1080';
                document.body.appendChild(PrintXero.toast.container);
            }
        },
        
        show: (message, type = 'info', duration = PrintXero.config.toastDuration) => {
            if (!PrintXero.toast.container) {
                PrintXero.toast.init();
            }
            
            const icons = {
                success: 'bi-check-circle-fill',
                error: 'bi-x-circle-fill',
                warning: 'bi-exclamation-triangle-fill',
                info: 'bi-info-circle-fill'
            };
            
            const bgColors = {
                success: 'bg-success',
                error: 'bg-danger',
                warning: 'bg-warning',
                info: 'bg-info'
            };
            
            const toast = document.createElement('div');
            toast.className = `toast show ${bgColors[type]} text-white`;
            toast.setAttribute('role', 'alert');
            toast.innerHTML = `
                <div class="toast-body d-flex align-items-center">
                    <i class="bi ${icons[type]} me-2"></i>
                    <span>${PrintXero.utils.escapeHtml(message)}</span>
                    <button type="button" class="btn-close btn-close-white ms-auto" data-bs-dismiss="toast"></button>
                </div>
            `;
            
            PrintXero.toast.container.appendChild(toast);
            
            const bsToast = new bootstrap.Toast(toast, { delay: duration });
            bsToast.show();
            
            toast.addEventListener('hidden.bs.toast', () => {
                toast.remove();
            });
        },
        
        success: (message) => PrintXero.toast.show(message, 'success'),
        error: (message) => PrintXero.toast.show(message, 'error'),
        warning: (message) => PrintXero.toast.show(message, 'warning'),
        info: (message) => PrintXero.toast.show(message, 'info')
    },
    
    // ==================== Form Handling ====================
    forms: {
        // Validate email
        isValidEmail: (email) => {
            const regex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            return regex.test(email);
        },
        
        // Validate phone
        isValidPhone: (phone) => {
            const regex = /^[6-9]\d{9}$/;
            return regex.test(phone);
        },
        
        // Check password strength
        getPasswordStrength: (password) => {
            let strength = 0;
            
            if (password.length >= 8) strength++;
            if (password.length >= 12) strength++;
            if (/[a-z]/.test(password)) strength++;
            if (/[A-Z]/.test(password)) strength++;
            if (/[0-9]/.test(password)) strength++;
            if (/[^a-zA-Z0-9]/.test(password)) strength++;
            
            if (strength <= 2) return { level: 'weak', text: 'Weak', class: 'weak' };
            if (strength <= 3) return { level: 'fair', text: 'Fair', class: 'fair' };
            if (strength <= 4) return { level: 'good', text: 'Good', class: 'good' };
            return { level: 'strong', text: 'Strong', class: 'strong' };
        },
        
        // Serialize form data
        serialize: (form) => {
            const formData = new FormData(form);
            const data = {};
            formData.forEach((value, key) => {
                if (data[key]) {
                    if (!Array.isArray(data[key])) {
                        data[key] = [data[key]];
                    }
                    data[key].push(value);
                } else {
                    data[key] = value;
                }
            });
            return data;
        },
        
        // Show field error
        showError: (field, message) => {
            field.classList.add('is-invalid');
            const feedback = field.nextElementSibling;
            if (feedback && feedback.classList.contains('invalid-feedback')) {
                feedback.textContent = message;
            } else {
                const div = document.createElement('div');
                div.className = 'invalid-feedback';
                div.textContent = message;
                field.parentNode.insertBefore(div, field.nextSibling);
            }
        },
        
        // Clear field error
        clearError: (field) => {
            field.classList.remove('is-invalid');
            const feedback = field.nextElementSibling;
            if (feedback && feedback.classList.contains('invalid-feedback')) {
                feedback.textContent = '';
            }
        },
        
        // Clear all errors
        clearAllErrors: (form) => {
            form.querySelectorAll('.is-invalid').forEach(field => {
                PrintXero.forms.clearError(field);
            });
        }
    },
    
    // ==================== File Upload ====================
    upload: {
        allowedTypes: ['application/pdf', 'image/jpeg', 'image/png', 'image/gif', 
                       'application/msword', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                       'application/vnd.ms-excel', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                       'application/vnd.ms-powerpoint', 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
                       'text/plain'],
        maxSize: 25 * 1024 * 1024, // 25MB
        
        validate: (file) => {
            if (!PrintXero.upload.allowedTypes.includes(file.type)) {
                return { valid: false, error: `File type "${file.type}" is not allowed` };
            }
            if (file.size > PrintXero.upload.maxSize) {
                return { valid: false, error: `File size exceeds ${PrintXero.utils.formatFileSize(PrintXero.upload.maxSize)}` };
            }
            return { valid: true };
        },
        
        getFileIcon: (mimeType) => {
            const icons = {
                'application/pdf': 'bi-file-earmark-pdf',
                'image/': 'bi-file-earmark-image',
                'application/msword': 'bi-file-earmark-word',
                'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'bi-file-earmark-word',
                'application/vnd.ms-excel': 'bi-file-earmark-excel',
                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'bi-file-earmark-excel',
                'application/vnd.ms-powerpoint': 'bi-file-earmark-ppt',
                'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'bi-file-earmark-ppt',
                'text/plain': 'bi-file-earmark-text'
            };
            
            for (const [type, icon] of Object.entries(icons)) {
                if (mimeType.startsWith(type)) {
                    return icon;
                }
            }
            return 'bi-file-earmark';
        },
        
        initDropZone: (dropZone, fileInput, previewContainer, options = {}) => {
            const defaultOptions = {
                multiple: true,
                onFileAdd: () => {},
                onFileRemove: () => {},
                onError: (error) => PrintXero.toast.error(error)
            };
            const opts = { ...defaultOptions, ...options };
            const files = [];
            
            // Click to upload
            dropZone.addEventListener('click', () => fileInput.click());
            
            // Drag events
            ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
                dropZone.addEventListener(eventName, (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                });
            });
            
            ['dragenter', 'dragover'].forEach(eventName => {
                dropZone.addEventListener(eventName, () => {
                    dropZone.classList.add('dragover');
                });
            });
            
            ['dragleave', 'drop'].forEach(eventName => {
                dropZone.addEventListener(eventName, () => {
                    dropZone.classList.remove('dragover');
                });
            });
            
            // Handle dropped files
            dropZone.addEventListener('drop', (e) => {
                const droppedFiles = e.dataTransfer.files;
                handleFiles(droppedFiles);
            });
            
            // Handle selected files
            fileInput.addEventListener('change', () => {
                handleFiles(fileInput.files);
            });
            
            function handleFiles(fileList) {
                Array.from(fileList).forEach(file => {
                    const validation = PrintXero.upload.validate(file);
                    if (!validation.valid) {
                        opts.onError(validation.error);
                        return;
                    }
                    
                    if (!opts.multiple && files.length > 0) {
                        files.length = 0;
                        previewContainer.innerHTML = '';
                    }
                    
                    files.push(file);
                    addFilePreview(file);
                    opts.onFileAdd(file, files);
                });
            }
            
            function addFilePreview(file) {
                const id = PrintXero.utils.generateRandomString();
                const preview = document.createElement('div');
                preview.className = 'file-preview fade-in';
                preview.dataset.fileId = id;
                preview.innerHTML = `
                    <i class="bi ${PrintXero.upload.getFileIcon(file.type)} file-icon text-primary"></i>
                    <div class="file-info">
                        <p class="file-name mb-0">${PrintXero.utils.escapeHtml(file.name)}</p>
                        <small class="file-size text-muted">${PrintXero.utils.formatFileSize(file.size)}</small>
                    </div>
                    <button type="button" class="btn btn-sm btn-outline-danger ms-auto" data-remove-file="${id}">
                        <i class="bi bi-x"></i>
                    </button>
                `;
                
                preview.querySelector('[data-remove-file]').addEventListener('click', () => {
                    const index = files.indexOf(file);
                    if (index > -1) {
                        files.splice(index, 1);
                        preview.remove();
                        opts.onFileRemove(file, files);
                    }
                });
                
                previewContainer.appendChild(preview);
            }
            
            return {
                getFiles: () => files,
                clearFiles: () => {
                    files.length = 0;
                    previewContainer.innerHTML = '';
                }
            };
        }
    },
    
    // ==================== Print Cost Calculator ====================
    calculator: {
        pricing: {
            bw: { single: 2, double: 3 },
            color: { single: 10, double: 15 },
            binding: {
                none: 0,
                spiral: 30,
                hardcover: 100,
                softcover: 50
            },
            delivery: {
                standard: 30,
                express: 60,
                rush: 100
            }
        },
        
        calculate: (options) => {
            const {
                pages = 1,
                copies = 1,
                printType = 'bw',
                sided = 'single',
                binding = 'none',
                delivery = 'standard'
            } = options;
            
            const pricing = PrintXero.calculator.pricing;
            
            // Calculate print cost
            const printCostPerPage = pricing[printType][sided];
            const totalPages = sided === 'double' ? Math.ceil(pages / 2) : pages;
            const printCost = totalPages * printCostPerPage * copies;
            
            // Calculate binding cost
            const bindingCost = pricing.binding[binding] * copies;
            
            // Calculate delivery cost
            const deliveryCost = pricing.delivery[delivery];
            
            // Total
            const subtotal = printCost + bindingCost;
            const total = subtotal + deliveryCost;
            
            return {
                printCost,
                bindingCost,
                deliveryCost,
                subtotal,
                total,
                breakdown: {
                    pages: totalPages,
                    copies,
                    printType,
                    sided,
                    binding,
                    delivery
                }
            };
        },
        
        updateDisplay: (containerId, cost) => {
            const container = document.getElementById(containerId);
            if (!container) return;
            
            const elements = {
                printCost: container.querySelector('[data-cost="print"]'),
                bindingCost: container.querySelector('[data-cost="binding"]'),
                deliveryCost: container.querySelector('[data-cost="delivery"]'),
                subtotal: container.querySelector('[data-cost="subtotal"]'),
                total: container.querySelector('[data-cost="total"]')
            };
            
            if (elements.printCost) elements.printCost.textContent = PrintXero.utils.formatCurrency(cost.printCost);
            if (elements.bindingCost) elements.bindingCost.textContent = PrintXero.utils.formatCurrency(cost.bindingCost);
            if (elements.deliveryCost) elements.deliveryCost.textContent = PrintXero.utils.formatCurrency(cost.deliveryCost);
            if (elements.subtotal) elements.subtotal.textContent = PrintXero.utils.formatCurrency(cost.subtotal);
            if (elements.total) elements.total.textContent = PrintXero.utils.formatCurrency(cost.total);
        }
    },
    
    // ==================== Order Tracking ====================
    tracking: {
        statuses: [
            { key: 'pending', label: 'Order Placed', icon: 'bi-clock' },
            { key: 'confirmed', label: 'Confirmed', icon: 'bi-check-circle' },
            { key: 'printing', label: 'Printing', icon: 'bi-printer' },
            { key: 'ready', label: 'Ready', icon: 'bi-box-seam' },
            { key: 'assigned', label: 'Assigned', icon: 'bi-person-check' },
            { key: 'picked', label: 'Picked Up', icon: 'bi-truck' },
            { key: 'delivering', label: 'Delivering', icon: 'bi-geo-alt' },
            { key: 'delivered', label: 'Delivered', icon: 'bi-house-check' }
        ],
        
        getStatusIndex: (status) => {
            return PrintXero.tracking.statuses.findIndex(s => s.key === status);
        },
        
        updateTracker: (containerId, currentStatus) => {
            const container = document.getElementById(containerId);
            if (!container) return;
            
            const currentIndex = PrintXero.tracking.getStatusIndex(currentStatus);
            
            container.querySelectorAll('.progress-step').forEach((step, index) => {
                step.classList.remove('completed', 'active');
                if (index < currentIndex) {
                    step.classList.add('completed');
                } else if (index === currentIndex) {
                    step.classList.add('active');
                }
            });
        },
        
        pollStatus: async (orderId, callback, interval = 30000) => {
            const poll = async () => {
                try {
                    const data = await PrintXero.api.get(`/orders/${orderId}/status`);
                    callback(data);
                } catch (error) {
                    console.error('Error polling order status:', error);
                }
            };
            
            await poll();
            return setInterval(poll, interval);
        }
    },
    
    // ==================== Wallet ====================
    wallet: {
        updateBalance: async () => {
            try {
                const data = await PrintXero.api.get('/wallet/balance');
                const balanceElements = document.querySelectorAll('[data-wallet-balance]');
                balanceElements.forEach(el => {
                    el.textContent = PrintXero.utils.formatCurrency(data.balance);
                });
                return data.balance;
            } catch (error) {
                console.error('Error updating wallet balance:', error);
            }
        }
    },
    
    // ==================== Notifications ====================
    notifications: {
        unreadCount: 0,
        
        updateBadge: () => {
            const badges = document.querySelectorAll('[data-notification-badge]');
            badges.forEach(badge => {
                badge.textContent = PrintXero.notifications.unreadCount;
                badge.style.display = PrintXero.notifications.unreadCount > 0 ? 'inline' : 'none';
            });
        },
        
        fetch: async () => {
            try {
                const data = await PrintXero.api.get('/notifications');
                PrintXero.notifications.unreadCount = data.unread_count;
                PrintXero.notifications.updateBadge();
                return data.notifications;
            } catch (error) {
                console.error('Error fetching notifications:', error);
            }
        },
        
        markAsRead: async (notificationId) => {
            try {
                await PrintXero.api.post(`/notifications/${notificationId}/read`);
                PrintXero.notifications.unreadCount = Math.max(0, PrintXero.notifications.unreadCount - 1);
                PrintXero.notifications.updateBadge();
            } catch (error) {
                console.error('Error marking notification as read:', error);
            }
        }
    },
    
    // ==================== Ratings ====================
    ratings: {
        init: (container, options = {}) => {
            const defaultOptions = {
                maxRating: 5,
                initialRating: 0,
                readonly: false,
                onChange: () => {}
            };
            const opts = { ...defaultOptions, ...options };
            
            let currentRating = opts.initialRating;
            
            const stars = container.querySelectorAll('.rating-star');
            
            const updateStars = (rating, hover = false) => {
                stars.forEach((star, index) => {
                    const starRating = index + 1;
                    if (starRating <= rating) {
                        star.classList.add('active');
                        star.classList.remove('inactive');
                    } else {
                        star.classList.remove('active');
                        star.classList.add('inactive');
                    }
                });
            };
            
            updateStars(currentRating);
            
            if (!opts.readonly) {
                stars.forEach((star, index) => {
                    star.addEventListener('mouseenter', () => {
                        updateStars(index + 1, true);
                    });
                    
                    star.addEventListener('mouseleave', () => {
                        updateStars(currentRating);
                    });
                    
                    star.addEventListener('click', () => {
                        currentRating = index + 1;
                        updateStars(currentRating);
                        opts.onChange(currentRating);
                    });
                });
            }
            
            return {
                getRating: () => currentRating,
                setRating: (rating) => {
                    currentRating = rating;
                    updateStars(currentRating);
                }
            };
        }
    },
    
    // ==================== Initialization ====================
    init: () => {
        // Initialize toast container
        PrintXero.toast.init();
        
        // Initialize Bootstrap tooltips
        const tooltipTriggerList = document.querySelectorAll('[data-bs-toggle="tooltip"]');
        tooltipTriggerList.forEach(el => new bootstrap.Tooltip(el));
        
        // Initialize Bootstrap popovers
        const popoverTriggerList = document.querySelectorAll('[data-bs-toggle="popover"]');
        popoverTriggerList.forEach(el => new bootstrap.Popover(el));
        
        // Auto-dismiss alerts
        document.querySelectorAll('.alert-dismissible').forEach(alert => {
            setTimeout(() => {
                const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
                bsAlert?.close();
            }, 5000);
        });
        
        // Password visibility toggle
        document.querySelectorAll('[data-toggle-password]').forEach(btn => {
            btn.addEventListener('click', () => {
                const input = document.getElementById(btn.dataset.togglePassword);
                const icon = btn.querySelector('i');
                if (input.type === 'password') {
                    input.type = 'text';
                    icon.classList.replace('bi-eye', 'bi-eye-slash');
                } else {
                    input.type = 'password';
                    icon.classList.replace('bi-eye-slash', 'bi-eye');
                }
            });
        });
        
        // Password strength meter
        document.querySelectorAll('[data-password-strength]').forEach(input => {
            const meterId = input.dataset.passwordStrength;
            const meter = document.getElementById(meterId);
            const textEl = document.getElementById(`${meterId}-text`);
            
            input.addEventListener('input', () => {
                const strength = PrintXero.forms.getPasswordStrength(input.value);
                if (meter) {
                    meter.className = `password-strength ${strength.class}`;
                }
                if (textEl) {
                    textEl.textContent = input.value ? strength.text : '';
                    textEl.className = `form-text text-${strength.level === 'weak' ? 'danger' : strength.level === 'fair' ? 'warning' : strength.level === 'good' ? 'info' : 'success'}`;
                }
            });
        });
        
        // Confirm password validation
        document.querySelectorAll('[data-confirm-password]').forEach(input => {
            const passwordId = input.dataset.confirmPassword;
            const passwordInput = document.getElementById(passwordId);
            
            const validate = () => {
                if (input.value !== passwordInput.value) {
                    PrintXero.forms.showError(input, 'Passwords do not match');
                } else {
                    PrintXero.forms.clearError(input);
                }
            };
            
            input.addEventListener('input', validate);
            passwordInput.addEventListener('input', () => {
                if (input.value) validate();
            });
        });
        
        // Form validation
        document.querySelectorAll('form[data-validate]').forEach(form => {
            form.addEventListener('submit', (e) => {
                PrintXero.forms.clearAllErrors(form);
                
                let isValid = true;
                
                form.querySelectorAll('[required]').forEach(field => {
                    if (!field.value.trim()) {
                        PrintXero.forms.showError(field, 'This field is required');
                        isValid = false;
                    }
                });
                
                form.querySelectorAll('[type="email"]').forEach(field => {
                    if (field.value && !PrintXero.forms.isValidEmail(field.value)) {
                        PrintXero.forms.showError(field, 'Please enter a valid email');
                        isValid = false;
                    }
                });
                
                form.querySelectorAll('[data-phone]').forEach(field => {
                    if (field.value && !PrintXero.forms.isValidPhone(field.value)) {
                        PrintXero.forms.showError(field, 'Please enter a valid 10-digit phone number');
                        isValid = false;
                    }
                });
                
                if (!isValid) {
                    e.preventDefault();
                }
            });
        });
        
        // AJAX form submission
        document.querySelectorAll('form[data-ajax]').forEach(form => {
            form.addEventListener('submit', async (e) => {
                e.preventDefault();
                
                const submitBtn = form.querySelector('[type="submit"]');
                const originalText = submitBtn.innerHTML;
                submitBtn.disabled = true;
                submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Processing...';
                
                try {
                    const formData = new FormData(form);
                    const response = await fetch(form.action, {
                        method: form.method || 'POST',
                        body: formData,
                        headers: {
                            'X-Requested-With': 'XMLHttpRequest'
                        }
                    });
                    
                    const data = await response.json();
                    
                    if (data.success) {
                        PrintXero.toast.success(data.message || 'Success!');
                        if (data.redirect) {
                            window.location.href = data.redirect;
                        }
                    } else {
                        PrintXero.toast.error(data.message || 'An error occurred');
                    }
                } catch (error) {
                    PrintXero.toast.error('An error occurred. Please try again.');
                } finally {
                    submitBtn.disabled = false;
                    submitBtn.innerHTML = originalText;
                }
            });
        });
        
        // Copy to clipboard
        document.querySelectorAll('[data-copy]').forEach(btn => {
            btn.addEventListener('click', () => {
                const text = btn.dataset.copy || btn.previousElementSibling?.textContent;
                if (text) {
                    navigator.clipboard.writeText(text).then(() => {
                        PrintXero.toast.success('Copied to clipboard!');
                    });
                }
            });
        });
        
        // Print button
        document.querySelectorAll('[data-print]').forEach(btn => {
            btn.addEventListener('click', () => {
                window.print();
            });
        });
        
        // Confirm action
        document.querySelectorAll('[data-confirm]').forEach(element => {
            element.addEventListener('click', (e) => {
                const message = element.dataset.confirm || 'Are you sure?';
                if (!confirm(message)) {
                    e.preventDefault();
                }
            });
        });
        
        // Auto-refresh elements
        document.querySelectorAll('[data-auto-refresh]').forEach(element => {
            const interval = parseInt(element.dataset.autoRefresh) || 60000;
            const url = element.dataset.refreshUrl;
            
            if (url) {
                setInterval(async () => {
                    try {
                        const response = await fetch(url);
                        const html = await response.text();
                        element.innerHTML = html;
                    } catch (error) {
                        console.error('Auto-refresh error:', error);
                    }
                }, interval);
            }
        });
        
        // Lazy loading images
        if ('IntersectionObserver' in window) {
            const imageObserver = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        const img = entry.target;
                        img.src = img.dataset.src;
                        img.classList.remove('lazy');
                        imageObserver.unobserve(img);
                    }
                });
            });
            
            document.querySelectorAll('img.lazy').forEach(img => {
                imageObserver.observe(img);
            });
        }
        
        console.log('PrintXero initialized successfully');
    }
};

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', PrintXero.init);

// Export for use in other scripts
window.PrintXero = PrintXero;
