/* Akasbi OBS add-ons — shared UI helpers (i18n, API, tabs) · © Mouhssine Akasbi · MIT */
const $ = id => document.getElementById(id);
const api = (u, b) => fetch(u, b === undefined ? {cache: 'no-store'} :
  {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b)}).then(r => r.json());
function msg(el, ok, text){ if(!el) return; el.className = 'msg ' + (ok ? 'ok' : 'err'); el.textContent = text || ''; }
function esc(s){ return String(s ?? '').replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;'); }

/* ---------- i18n: strings live in static/strings.js as window.I18N = {ar:{}, fr:{}, en:{}} */
const L10N = {
  lang: 'ar',
  t(k, vars){ let s = (I18N[this.lang] && I18N[this.lang][k]) || I18N.en[k] || k;
    if(vars) for(const v in vars) s = s.replace('{' + v + '}', vars[v]); return s; },
  apply(){
    const h = document.documentElement;
    h.lang = this.lang; h.dir = this.lang === 'ar' ? 'rtl' : 'ltr';
    document.querySelectorAll('[data-i18n]').forEach(e => e.textContent = this.t(e.dataset.i18n));
    document.querySelectorAll('[data-i18n-ph]').forEach(e => e.placeholder = this.t(e.dataset.i18nPh));
    document.querySelectorAll('[data-i18n-title]').forEach(e => e.title = this.t(e.dataset.i18nTitle));
    if($('langSel')) $('langSel').value = this.lang;
  },
  set(l){ this.lang = ['ar','fr','en'].includes(l) ? l : 'en';
    try{ localStorage.setItem('akasbi_lang', this.lang); }catch(e){}
    this.apply(); api('/api/lang', {lang: this.lang}).catch(()=>{});
    if(window.onLangChange) onLangChange(); },
  init(serverLang){ let l = serverLang;
    try{ l = localStorage.getItem('akasbi_lang') || l; }catch(e){}
    this.lang = l || 'ar'; this.apply(); }
};
const t = (k, v) => L10N.t(k, v);

/* ---------- tabs */
function showTab(name){
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + name));
}
document.addEventListener('click', e => { const b = e.target.closest('.tab'); if(b) showTab(b.dataset.tab); });

/* ---------- reload the page when the server restarts (e.g. after an update) */
let BOOT = null;
function watchBoot(boot){ if(BOOT && boot && boot !== BOOT) location.reload(); BOOT = boot; }
