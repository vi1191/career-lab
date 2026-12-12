// i18n — Internationalization module for Career Lab
// Loads translation dictionaries and provides translation functions.

const i18n = {
  lang: 'ru',
  dict: {},
  fallback: 'ru',
  loaded: false,

  // Supported languages
  supported: ['ru', 'en', 'zh'],

  // Load translation dictionary for current language
  async load(lang) {
    if (this.loaded && this.lang === lang) return;
    
    try {
      const resp = await fetch(`/locales/${lang}.json?v=${Date.now()}`);
      if (!resp.ok) throw new Error(`Failed to load ${lang}.json`);
      this.dict = await resp.json();
      this.lang = lang;
      this.loaded = true;
      
      // Save preference
      localStorage.setItem('kl_lang', lang);
      
      // Update HTML lang attribute
      document.documentElement.lang = lang;
      
      // Apply translations to DOM elements
      this.applyTranslations();
      
      // Trigger re-render
      this.onLangChange();
    } catch (err) {
      console.error('i18n load error:', err);
      // Fallback to Russian
      if (lang !== this.fallback) {
        await this.load(this.fallback);
      }
    }
  },

  // Translate key: t('nav.profile') or t('nav.profile', 'Profile')
  t(key, fallback) {
    const keys = key.split('.');
    let val = this.dict;
    for (const k of keys) {
      if (val && typeof val === 'object' && k in val) {
        val = val[k];
      } else {
        return fallback || key;
      }
    }
    return typeof val === 'string' ? val : (fallback || key);
  },

  // Initialize i18n
  async init() {
    // Detect language from localStorage or browser
    const saved = localStorage.getItem('kl_lang');
    const browser = navigator.language.slice(0, 2);
    const lang = this.supported.includes(saved) ? saved
               : this.supported.includes(browser) ? browser
               : this.fallback;
    
    await this.load(lang);
  },

  // Callback when language changes
  onLangChange() {
    // Dispatch event so app can re-render
    window.dispatchEvent(new CustomEvent('langchange', { detail: { lang: this.lang } }));
  },

  // Switch language manually
  async switchTo(lang) {
    if (!this.supported.includes(lang)) return;
    await this.load(lang);
  },

  // Apply translations to elements with data-i18n attribute
  applyTranslations() {
    document.querySelectorAll('[data-i18n]').forEach(el => {
      const key = el.getAttribute('data-i18n');
      const translation = this.t(key);
      if (translation && translation !== key) {
        el.textContent = translation;
      }
    });
  }
};

// Auto-initialize when DOM ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => i18n.init());
} else {
  i18n.init();
}

// Export for use in other scripts
window.i18n = i18n;