// ═══════════════════════════════════════════════
// CHARTS
// ═══════════════════════════════════════════════
function makeChart(id, labels, values, yLabel) {
    const el = document.getElementById(id);
    if (!el) return;
    new Chart(el, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                data: values,
                backgroundColor: 'rgba(91,200,232,0.75)',
                borderRadius: 6,
                borderSkipped: false
            }]
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#1C1C1E', titleColor: '#FFF',
                    bodyColor: '#8E8E93', borderColor: 'rgba(255,255,255,.1)', borderWidth: 1
                }
            },
            scales: {
                x: { grid: { display: false, drawBorder: false }, border: { display: false },
                     ticks: { color: '#8E8E93', font: { size: 11 }, maxRotation: 0 } },
                y: { grid: { color: 'rgba(255,255,255,.05)', drawBorder: false },
                     border: { display: false }, min: 0,
                     ticks: { color: '#8E8E93', font: { size: 11 }, stepSize: 1 },
                     title: { display: !!yLabel, text: yLabel, color: '#8E8E93', font: { size: 11 } } }
            }
        }
    });
}

// ═══════════════════════════════════════════════
// AI MODAL
// ═══════════════════════════════════════════════
function openAI() {
    document.getElementById('ai-modal').classList.remove('hidden');
    document.body.style.overflow = 'hidden';
}
function closeAI() {
    document.getElementById('ai-modal').classList.add('hidden');
    document.body.style.overflow = '';
}

async function generateAllPlan() {
    closeAI();
    toast('Анализирую задачи…');
    try {
        const r = await fetch('/api/ai/plan', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({})
        });
        const d = await r.json();
        if (d.success) { toast('План готов'); setTimeout(() => location.reload(), 900); }
        else toast('Ошибка');
    } catch { toast('Ошибка соединения'); }
}

// ═══════════════════════════════════════════════
// TOAST
// ═══════════════════════════════════════════════
function toast(msg, ms = 2200) {
    let el = document.getElementById('_toast');
    if (!el) {
        el = document.createElement('div');
        el.id = '_toast';
        el.className = 'toast hidden';
        document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.remove('hidden');
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add('hidden'), ms);
}

// ═══════════════════════════════════════════════
// FILE UPLOAD PREVIEW
// ═══════════════════════════════════════════════
function setupUpload(inputId, previewId, placeholderId) {
    const inp = document.getElementById(inputId);
    if (!inp) return;
    inp.addEventListener('change', function () {
        const file = this.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = e => {
            const prev = document.getElementById(previewId);
            const ph   = document.getElementById(placeholderId);
            if (prev) { prev.src = e.target.result; prev.style.display = 'block'; }
            if (ph)   ph.style.display = 'none';
        };
        reader.readAsDataURL(file);
    });
}

// ═══════════════════════════════════════════════
// JS CALENDAR PICKER (for add_task)
// ═══════════════════════════════════════════════
const RU_MONTHS_NOM = ['Январь','Февраль','Март','Апрель','Май','Июнь',
                       'Июль','Август','Сентябрь','Октябрь','Ноябрь','Декабрь'];
const RU_DAYS_SHORT = ['Пн','Вт','Ср','Чт','Пт','Сб','Вс'];

function CalPicker(containerId, inputId) {
    const container = document.getElementById(containerId);
    const hidden    = document.getElementById(inputId);
    if (!container) return;

    const today = new Date();
    let curY = today.getFullYear(), curM = today.getMonth();
    let selDate = null;

    function render() {
        const firstDay = new Date(curY, curM, 1);
        const lastDay  = new Date(curY, curM + 1, 0);
        // weekday of first day (Mon=0)
        let startWd = firstDay.getDay() - 1; if (startWd < 0) startWd = 6;
        const todayStr = fmt(today);

        let html = `<div class="cal-card cal-picker-card">
          <div class="cal-header">
            <button type="button" class="cal-nav" onclick="calNav(-1)">‹</button>
            <span class="cal-month">${RU_MONTHS_NOM[curM]} ${curY} г.</span>
            <button type="button" class="cal-nav" onclick="calNav(1)">›</button>
          </div>
          <div class="cal-grid">`;
        RU_DAYS_SHORT.forEach(d => html += `<div class="cal-dh">${d}</div>`);
        // empty cells
        for (let i = 0; i < startWd; i++) html += `<span class="cal-day empty"></span>`;
        for (let d = 1; d <= lastDay.getDate(); d++) {
            const ds = fmt(new Date(curY, curM, d));
            const cls = [
                'cal-day',
                ds === todayStr   ? 'today' : '',
                ds === selDate    ? 'sel'   : ''
            ].filter(Boolean).join(' ');
            html += `<span class="${cls}" onclick="calPick('${ds}')">${d}</span>`;
        }
        html += `</div></div>`;
        container.innerHTML = html;
    }

    function fmt(d) {
        return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
    }

    // expose globally so onclick handlers work
    window.calNav = function(dir) {
        curM += dir;
        if (curM < 0) { curM = 11; curY--; }
        if (curM > 11) { curM = 0; curY++; }
        render();
    };
    window.calPick = function(ds) {
        selDate = ds;
        if (hidden) hidden.value = ds;
        // show selected date label
        const lbl = document.getElementById('date-label');
        if (lbl) {
            const parts = ds.split('-');
            lbl.textContent = `${parseInt(parts[2])}.${parseInt(parts[1])}.${parts[0]}`;
        }
        render();
    };

    render();
}

// ═══════════════════════════════════════════════
// AVATAR PICKER
// ═══════════════════════════════════════════════
function selectAvatar(el, key) {
    document.querySelectorAll('.ava-opt').forEach(o => o.classList.remove('selected'));
    el.classList.add('selected');
    const inp = document.getElementById('avatar-input');
    if (inp) inp.value = key;
    // update hero avatar
    const hero = document.getElementById('hero-ava');
    if (hero) { hero.style.background = el.style.background; hero.textContent = hero.dataset.initial || ''; }
}

// ═══════════════════════════════════════════════
// DOM INIT
// ═══════════════════════════════════════════════
document.addEventListener('DOMContentLoaded', function () {
    // close ai modal on backdrop click
    const modal = document.getElementById('ai-modal');
    if (modal) modal.addEventListener('click', e => { if (e.target === modal) closeAI(); });
});
