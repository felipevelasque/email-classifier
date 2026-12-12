// ===== elementos =====
const dropzone = document.getElementById('dropzone');
const dropContent = document.getElementById('dropContent'); // dentro do dropzone
let fileInput = document.getElementById('file');
const textArea = document.getElementById('text');
const analyzeBtn = document.getElementById('analyze');

const result = document.getElementById('result');
const badge = document.getElementById('badge');
const chips = document.getElementById('signals');
const overridesBox = document.getElementById('overrides');
const reply = document.getElementById('reply');
const meta = document.getElementById('meta');

const confVal = document.getElementById('confVal');
const confBar = document.getElementById('confBar');
const confLabel = document.getElementById('confLabel');
const rawJson = document.getElementById('rawJson');
const toggleJsonBtn = document.getElementById('toggleJson');

const loader = document.getElementById('loader');
const toast = document.getElementById('toast');

const copyBtn = document.getElementById('copy');

const MAX_SIZE = 2 * 1024 * 1024; // 2MB


let droppedFile = null;


// ===== helpers =====
function showToast(msg) {
  if (!toast) return;
  toast.textContent = msg;
  toast.classList.remove('hidden');
  setTimeout(() => toast.classList.add('hidden'), 1800);
}

function mkChip(text, extraClass = '') {
  const el = document.createElement('span');
  el.className = `chip ${extraClass}`.trim();
  el.textContent = text;
  return el;
}

// ===== dropzone: modos =====
function bindPickButton() {
  // reatribui o listener do "clique para selecionar" sempre que recriamos o conteúdo
  document.getElementById('pick')?.addEventListener('click', () => fileInput.click());
}

function setDropzoneFile(name) {
  dropzone.classList.add('loaded');
  // O nome do arquivo vem do usuário: entra com textContent, nunca como HTML.
  const wrapper = document.createElement('div');
  const title = document.createElement('strong');
  title.textContent = `📄 ${name}`;
  const label = document.createElement('div');
  label.className = 'file-label';
  label.textContent = 'Arquivo selecionado';
  const clearBtn = document.createElement('button');
  clearBtn.type = 'button';
  clearBtn.id = 'clearFile';
  clearBtn.className = 'link';
  clearBtn.textContent = 'Remover';
  wrapper.append(title, label, clearBtn);
  dropContent.replaceChildren(wrapper);
  clearBtn.addEventListener('click', () => {
    droppedFile = null;
    if (fileInput) fileInput.value = '';
    resetDropzone();
  });
}

function resetDropzone() {
  dropzone.classList.remove('loaded');
  dropContent.innerHTML = `
    <div>
      <strong>Arraste</strong> um arquivo .txt/.pdf aqui ou
      <button id="pick" type="button" class="link">clique para selecionar</button>
    </div>
  `;
  bindPickButton();
}

// ===== eventos: input file & drag/drop =====
bindPickButton();

fileInput?.addEventListener('change', (e) => {
  droppedFile = e.target.files[0] || null;
  if (droppedFile) {
    if (droppedFile.size > MAX_SIZE) {
      showToast('Arquivo maior que 2MB não é permitido.');
      droppedFile = null;
      fileInput.value = '';
      resetDropzone();
      return;
    }
    showToast(`Arquivo selecionado: ${droppedFile.name}`);
    setDropzoneFile(droppedFile.name);
  } else {
    resetDropzone();
  }
});

['dragenter','dragover'].forEach(ev => dropzone?.addEventListener(ev, (e)=>{
  e.preventDefault(); e.stopPropagation(); dropzone.classList.add('drag');
}));
['dragleave','drop'].forEach(ev => dropzone?.addEventListener(ev, (e)=>{
  e.preventDefault(); e.stopPropagation(); dropzone.classList.remove('drag');
}));

dropzone?.addEventListener('drop', (e) => {
  const f = e.dataTransfer.files && e.dataTransfer.files[0];
  if (!f) return;
  if (f.size > MAX_SIZE) {
    showToast('Arquivo maior que 2MB não é permitido.');
    return;
  }
  if (!/\.(txt|pdf)$/i.test(f.name)) { 
    showToast('Envie .txt ou .pdf'); 
    return; 
  }
  droppedFile = f;
  showToast(`Arquivo solto: ${f.name}`);
  setDropzoneFile(f.name);
});

// ===== chamada API =====
async function analyze() {
  analyzeBtn.disabled = true;
  analyzeBtn.setAttribute('aria-busy', 'true');
  if (loader) loader.classList.remove('hidden');
  const originalLabel = analyzeBtn.textContent;
  analyzeBtn.textContent = 'Processando…';

  try {
    const fd = new FormData();
    const txt = (textArea.value || '').trim();

    const hasFile = !!(droppedFile && droppedFile.name && droppedFile.size > 0);
    const hasText = !!txt;

    if (hasFile && hasText) {
      fd.append('email_file', droppedFile);
      fd.append('email_text', txt);
    } else if (hasFile) {
      fd.append('email_file', droppedFile);
    } else {
      if (!hasText) { showToast('Cole um texto ou envie um arquivo.'); return; }
      fd.append('email_text', txt);
    }

    const res = await fetch('/api/analyze', { method: 'POST', body: fd });
    let data;
    try {
      data = await res.json();
    } catch {
      throw new Error('Resposta inválida do servidor');
    }
    if (!res.ok) {
      const msg = (data && (data.detail || data.message)) || 'Falha ao processar';
      throw new Error(msg);
    }

    renderResult(data);

    // 🧹 Limpa inputs após sucesso (sem recriar o dropzone)
    textArea.value = '';
    droppedFile = null;
    if (fileInput) fileInput.value = '';
    resetDropzone();

  } catch (e) {
    showToast(e.message || 'Erro ao processar');
    console.error(e);
  } finally {
    analyzeBtn.disabled = false;
    analyzeBtn.setAttribute('aria-busy', 'false');
    if (loader) loader.classList.add('hidden');
    analyzeBtn.textContent = originalLabel || 'Analisar';
  }
}

function renderResult(data) {
  result.classList.remove('hidden');
  // Acessibilidade
  result.setAttribute("tabindex", "-1");
  result.focus();


  // categoria + badge
  badge.textContent = data.category || '—';
  badge.classList.remove('success','neutral');
  badge.classList.add(data.category === 'Produtivo' ? 'success' : 'neutral');

  // confiança: só existe quando a categoria veio do modelo (Hugging Face).
  // Quando as regras decidem, não há probabilidade para mostrar.
  const hasConf = typeof data.confidence === 'number' && isFinite(data.confidence);
  const pct = hasConf ? Math.round(data.confidence * 100) : 0;
  const decidedBy = data.meta?.decided_by;
  if (confLabel) {
    confLabel.textContent = hasConf
      ? 'Confiança do modelo'
      : decidedBy === 'llm' ? 'Decidido pela LLM' : 'Decidido pelas regras';
  }
  // Com a LLM, mostra o motivo que ela deu (como texto, nunca como HTML).
  if (confVal) {
    confVal.textContent = hasConf ? `${pct}%` : (decidedBy === 'llm' ? (data.meta?.llm_reason || '') : '');
  }
  if (confBar) confBar.parentElement.classList.toggle('hidden', !hasConf);
  if (confBar) confBar.style.width = `${pct}%`;

  // sinais
  chips.innerHTML = '';
  (data.meta?.signals || []).forEach(s => chips.appendChild(mkChip(s)));

  // overrides (apenas os true)
  if (overridesBox) {
    overridesBox.innerHTML = '';
    const ov = data.meta?.overrides || {};
    const labels = {
      gratitude_no_action: 'Agradecimento',
      action_over_low_conf: 'Pedido detectado',
      marketing_newsletter: 'Marketing/Newsletter',
      resolved_or_cancelled: 'Resolvido/Cancelado',
      urgency_boost: 'Urgência',
      short_question_hint: 'Pergunta curta',
      issue_detected: 'Problema detectado'
    };
    Object.entries(ov).forEach(([k,v]) => {
      if (v === true) overridesBox.appendChild(mkChip(labels[k] || k, 'override'));
    });
  }

  // resposta
  reply.value = data.reply || '';

  // json bruto
  if (rawJson) rawJson.textContent = JSON.stringify(data, null, 2);

  const t = data.meta?.elapsed_ms ?? '—';
  const size = data.meta?.output_size ?? '—';
  meta.textContent =
    `Usou HF: ${data.meta?.used_hf ? 'sim' : 'não'} | ` +
    `Usou LLM: ${data.meta?.used_openai ? 'sim' : 'não'} | ` +
    `Fallbacks: ${(data.meta?.fallbacks || []).join(', ')} | ` +
    `Tempo: ${t} ms | ` +
    `Tamanho: ${size} chars | ` +
    `Idioma: ${data.meta?.language || '—'}`;

}

// ===== ações =====
analyzeBtn?.addEventListener('click', analyze);

copyBtn?.addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(reply.value || '');
    showToast('Resposta copiada!');
  } catch {
    showToast('Não foi possível copiar');
  }
});


// toggle JSON bruto
toggleJsonBtn?.addEventListener('click', () => {
  if (!rawJson) return;
  rawJson.classList.toggle('hidden');
});

// Atalho: Ctrl/⌘ + Enter para enviar
textArea.addEventListener("keydown", (e) => {
  const isMac = navigator.platform.toUpperCase().includes('MAC');
  const cmdEnter = isMac && e.metaKey && e.key === "Enter";
  const ctrlEnter = !isMac && e.ctrlKey && e.key === "Enter";
  if (cmdEnter || ctrlEnter) {
    e.preventDefault();
    analyze();
  }
});

// Ajusta tooltip do botão Analisar conforme o sistema
(function () {
  const isMac = navigator.platform.toUpperCase().includes('MAC');
  analyzeBtn.title = isMac ? "Atalho: ⌘ + Enter" : "Atalho: Ctrl + Enter";
})();
