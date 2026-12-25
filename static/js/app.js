/* SmartHeritage arayüzü: tek sayfa, adres çubuğundaki # ile gezinme.
   #/                yapı listesi
   #/yapi/{id}       yapı paneli
   #/bilesen/{id}    bileşen detayı
   #/rapor/{id}      yazdırılabilir yapı raporu */
"use strict";

const view = document.getElementById("view");
const dialog = document.getElementById("form-dialog");
const formBody = document.getElementById("form-body");
const toastEl = document.getElementById("toast");

const CLASS_INDEX = { "Çok düşük": 0, "Düşük": 1, "Orta": 2, "Yüksek": 3, "Kritik": 4 };
const SOURCE_LABEL = { sentetik: "Sentetik", gercek: "Gerçek" };
const KIND_LABEL = { denetim: "Denetim", bakim: "Bakım", restorasyon: "Restorasyon" };
const FLAG_STATUS = { bekliyor: "Denetim bekliyor", denetlendi: "Denetlendi", gerekmiyor: "Denetim gerekmiyor" };
const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"];
let META = null;

// ---------------------------------------------------------------- yardımcılar

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}
const num = (value, digits = 1) =>
  value == null ? "–" : Number(value).toLocaleString("tr-TR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("tr-TR") : "–");
const intensity = (value) => (value == null ? "tanımlı değil" : ROMAN[Math.round(value)] || value);
const capital = (text) => (text ? text.charAt(0).toLocaleUpperCase("tr-TR") + text.slice(1) : text);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function riskBadge(name) {
  return `<span class="risk c${CLASS_INDEX[name]}">${esc(name)}</span>`;
}
function pips(severity) {
  let html = `<span class="pips" aria-hidden="true">`;
  for (let i = 1; i <= 5; i++) html += `<i class="${i <= severity ? "on" : ""}"></i>`;
  return `${html}</span>${severity}/5`;
}
function toast(message) {
  toastEl.textContent = message;
  toastEl.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => toastEl.classList.remove("show"), 3500);
}

async function api(path, options = {}) {
  const init = { method: options.method || "GET", headers: {} };
  if (options.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }
  const response = await fetch(`/api${path}`, init);
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    let message = `İstek başarısız oldu (${response.status}).`;
    if (data && typeof data.detail === "string") message = data.detail;
    else if (data && Array.isArray(data.detail)) {
      message = data.detail.map((d) => {
        const field = d.loc.slice(1).join(".");
        return `${field ? `${field}: ` : ""}${d.msg.replace("Value error, ", "")}`;
      }).join("\n");
    }
    throw new Error(message);
  }
  return data;
}

async function loadMeta() {
  if (META) return META;
  const [damageTypes, typologies] = await Promise.all([
    api("/meta/damage-types"), api("/meta/masonry-typologies"),
  ]);
  META = {
    damageTypes,
    typologies,
    damageName: Object.fromEntries(damageTypes.map((t) => [t.code, t.name])),
    typologyName: Object.fromEntries(typologies.map((t) => [t.code, t.name])),
  };
  return META;
}

// ---------------------------------------------------------------- form penceresi

/* fields: [{name, label, type, options, required, min, max, step, value, hint}] */
function openForm(title, fields, submitLabel, onSubmit) {
  const inputs = fields.map((f) => {
    const attrs = [
      `name="${f.name}"`, f.required ? "required" : "",
      f.min != null ? `min="${f.min}"` : "", f.max != null ? `max="${f.max}"` : "",
      f.step != null ? `step="${f.step}"` : "",
    ].join(" ");
    let control;
    if (f.type === "select") {
      const options = f.options.map(([value, label]) =>
        `<option value="${esc(value)}" ${String(f.value) === String(value) ? "selected" : ""}>${esc(label)}</option>`).join("");
      control = `<select ${attrs}>${options}</select>`;
    } else if (f.type === "textarea") {
      control = `<textarea ${attrs} rows="3">${esc(f.value)}</textarea>`;
    } else {
      control = `<input type="${f.type || "text"}" ${attrs} value="${esc(f.value)}">`;
    }
    const hint = f.hint ? `<small>${esc(f.hint)}</small>` : "";
    return `<label class="field"><span>${esc(f.label)}${f.required ? "" : " (isteğe bağlı)"}</span>${control}${hint}</label>`;
  }).join("");

  formBody.innerHTML = `
    <h2>${esc(title)}</h2>
    <p class="form-error" hidden></p>
    ${inputs}
    <div class="form-actions">
      <button type="button" data-close>Vazgeç</button>
      <button type="submit" class="primary">${esc(submitLabel)}</button>
    </div>`;
  const errorEl = formBody.querySelector(".form-error");
  formBody.querySelector("[data-close]").onclick = () => dialog.close();
  formBody.onsubmit = async (event) => {
    event.preventDefault();
    const body = {};
    for (const f of fields) {
      const raw = formBody.elements[f.name].value.trim();
      if (raw === "") { if (f.nullable) body[f.name] = null; continue; }
      body[f.name] = f.type === "number" ? Number(raw) : raw;
    }
    const outOfRange = fields.find((f) => f.type === "number" && body[f.name] != null
      && (Number.isNaN(body[f.name]) || (f.min != null && body[f.name] < f.min) || (f.max != null && body[f.name] > f.max)));
    if (outOfRange) {
      errorEl.textContent = `${outOfRange.label}: ${outOfRange.min} ile ${outOfRange.max} arasında bir sayı girin.`;
      errorEl.hidden = false;
      return;
    }
    const missing = fields.filter((f) => f.required && body[f.name] === undefined);
    if (missing.length) {
      errorEl.textContent = `Doldurulması gereken alan: ${missing.map((f) => f.label).join(", ")}`;
      errorEl.hidden = false;
      return;
    }
    try {
      await onSubmit(body);
      dialog.close();
      await route();
    } catch (error) {
      errorEl.textContent = error.message;
      errorEl.hidden = false;
    }
  };
  dialog.showModal();
}

const SOURCE_FIELD = { name: "data_source", label: "Veri kaynağı", type: "select", required: true,
  options: [["sentetik", "Sentetik (örnek veri)"], ["gercek", "Gerçek (saha kaydı)"]], value: "sentetik" };
const dateField = (name, label) => ({ name, label, type: "datetime-local", hint: "Boş bırakılırsa şu an kullanılır." });

// ---------------------------------------------------------------- ek yardımcılar

/* API'den gelen tarih ("2026-12-08T12:00:00") -> datetime-local alanının değeri */
const toLocalInput = (iso) => (iso ? String(iso).slice(0, 16) : "");
const editDate = (name, label, value) => ({ name, label, type: "datetime-local", value: toLocalInput(value), required: true });

function confirmAction(title, message, actionLabel, onConfirm) {
  formBody.innerHTML = `
    <h2>${esc(title)}</h2>
    <p class="form-error" hidden></p>
    <p>${esc(message)}</p>
    <div class="form-actions">
      <button type="button" data-close>Vazgeç</button>
      <button type="submit" class="primary danger-fill">${esc(actionLabel)}</button>
    </div>`;
  const errorEl = formBody.querySelector(".form-error");
  formBody.querySelector("[data-close]").onclick = () => dialog.close();
  formBody.onsubmit = async (event) => {
    event.preventDefault();
    try {
      await onConfirm();
      dialog.close();
      await route();
    } catch (error) {
      errorEl.textContent = error.message;
      errorEl.hidden = false;
    }
  };
  dialog.showModal();
}

function openUpload(title, path, doneMessage) {
  formBody.innerHTML = `
    <h2>${esc(title)}</h2>
    <p class="form-error" hidden></p>
    <label class="field"><span>Fotoğraf</span><input type="file" name="file" accept="image/jpeg,image/png,image/webp" required>
      <small>JPEG, PNG ya da WebP; en fazla 10 MB.</small></label>
    <label class="field"><span>Açıklama (isteğe bağlı)</span><input type="text" name="caption" maxlength="300"></label>
    <label class="field"><span>Çekim zamanı (isteğe bağlı)</span><input type="datetime-local" name="taken_at"></label>
    <label class="field"><span>Veri kaynağı</span><select name="data_source">
      <option value="gercek">Gerçek (sahada çekildi)</option><option value="sentetik">Sentetik (örnek)</option></select></label>
    <div class="form-actions">
      <button type="button" data-close>Vazgeç</button>
      <button type="submit" class="primary">Fotoğrafı yükle</button>
    </div>`;
  const errorEl = formBody.querySelector(".form-error");
  formBody.querySelector("[data-close]").onclick = () => dialog.close();
  formBody.onsubmit = async (event) => {
    event.preventDefault();
    const file = formBody.elements.file.files[0];
    if (!file) {
      errorEl.textContent = "Yüklenecek bir fotoğraf seçin.";
      errorEl.hidden = false;
      return;
    }
    const data = new FormData();
    data.append("file", file);
    for (const key of ["caption", "taken_at", "data_source"]) {
      const value = formBody.elements[key].value.trim();
      if (value) data.append(key, value);
    }
    const response = await fetch(`/api${path}`, { method: "POST", body: data });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      errorEl.textContent = (body && typeof body.detail === "string") ? body.detail : `Yükleme başarısız oldu (${response.status}).`;
      errorEl.hidden = false;
      return;
    }
    dialog.close();
    toast(doneMessage);
    await route();
  };
  dialog.showModal();
}

function gallery(photos, emptyText) {
  if (!photos.length) return `<p class="empty">${esc(emptyText)}</p>`;
  return `<div class="gallery">${photos.map((p) => `
    <figure>
      <a href="${p.url}" target="_blank" rel="noopener"><img src="${p.url}" alt="${esc(p.caption || p.original_name)}" loading="lazy"></a>
      <figcaption>${esc(p.caption || p.original_name)}
        <small>${p.taken_at ? `Çekim ${day(p.taken_at)}` : `Yükleme ${day(p.uploaded_at)}`}, ${SOURCE_LABEL[p.data_source]}</small>
        <button class="small danger no-print" data-photo-delete="${p.id}">Sil</button>
      </figcaption>
    </figure>`).join("")}</div>`;
}

function bindPhotoDelete(root) {
  root.querySelectorAll("[data-photo-delete]").forEach((button) => {
    button.onclick = () => confirmAction("Fotoğrafı sil", "Fotoğraf kalıcı olarak silinecek.", "Fotoğrafı sil",
      async () => { await api(`/photos/${button.dataset.photoDelete}`, { method: "DELETE" }); toast("Fotoğraf silindi."); });
  });
}

/* Sınıf dağılımını gösteren yatay çubuk; renk her zaman lejantla birlikte kullanılır */
function classBar(counts) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  if (!total) return "–";
  const parts = Object.keys(CLASS_INDEX).filter((name) => counts[name]).map((name) =>
    `<span class="c${CLASS_INDEX[name]}" style="flex-grow:${counts[name]}" title="${esc(name)}: ${counts[name]}"></span>`);
  const text = Object.keys(CLASS_INDEX).filter((name) => counts[name]).map((name) => `${name} ${counts[name]}`).join(", ");
  return `<span class="classbar" role="img" aria-label="${esc(text)}">${parts.join("")}</span>`;
}
const classLegend = () => `<div class="wall-key">${Object.keys(CLASS_INDEX).map((n) => riskBadge(n)).join("")}</div>`;

// ---------------------------------------------------------------- tablolar

function priorityTable(items, { showStructure = false, scenario = null } = {}) {
  if (!items.length) return `<p class="empty">Henüz bileşen yok. Sıralama, ilk bileşen eklendiğinde oluşur.</p>`;
  const combined = scenario != null;
  const rows = items.map((p) => `
    <tr>
      <td class="num">${p.rank}</td>
      <td><a href="#/bilesen/${p.component_id}">${esc(p.component_name)}</a>
        ${p.pending_seismic_inspection ? `<span class="tag warn">Deprem denetimi bekliyor</span>` : ""}</td>
      ${showStructure ? `<td><a href="#/yapi/${p.structure_id}">${esc(p.structure_name)}</a></td>` : ""}
      <td>${riskBadge(combined ? p.combined_class : p.risk_class)}</td>
      <td class="num">${combined ? num(p.r) : `<strong>${num(p.r)}</strong>`}</td>
      <td class="num">${num(p.d)}</td>
      <td class="num">${num(p.s)}</td>
      <td class="num">${combined ? `<strong>${num(p.r_combined)}</strong>` : num(p.r_combined)}</td>
      <td>${esc(p.recommendation)}</td>
    </tr>`).join("");
  return `<div class="table-wrap"><table>
    <thead><tr><th class="num">Sıra</th><th>Bileşen</th>${showStructure ? "<th>Yapı</th>" : ""}
      <th>${combined ? "Sınıf (deprem dahil)" : "Sınıf"}</th><th class="num">Ana puan</th><th class="num">Hasar</th>
      <th class="num">Deprem riski</th><th class="num">Deprem dahil</th><th>Öneri</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

// ---------------------------------------------------------------- sayfa: yapılar

async function homeView() {
  const [comparison, priorities] = await Promise.all([api("/comparison"), api("/priorities")]);
  const rows = comparison.map((s) => `
    <tr>
      <td class="name-cell"><a href="#/yapi/${s.structure_id}">${esc(s.structure_name)}</a><br><small class="muted">${esc(s.location || "")}</small></td>
      <td class="num">${s.component_count}</td>
      <td class="num"><strong>${s.urgent_count}</strong></td>
      <td>${classBar(s.class_counts)}</td>
      <td class="num">${num(s.max_r)}</td>
      <td class="num">${num(s.mean_r)}</td>
      <td>${s.top_component ? esc(s.top_component) : "–"}</td>
      <td class="num">${s.active_damage_count}</td>
      <td class="num">${s.pending_seismic_inspections}</td>
      <td class="num">${num(s.max_r_combined)} <small class="muted">(${intensity(s.scenario_intensity)})</small></td>
    </tr>`).join("");
  const list = comparison.length
    ? `<div class="table-wrap"><table>
        <thead><tr><th>Yapı</th><th class="num">Bileşen</th><th class="num">Acil</th><th>Sınıf dağılımı</th>
          <th class="num">En yüksek</th><th class="num">Ortalama</th><th>En riskli bileşen</th>
          <th class="num">Aktif hasar</th><th class="num">Bekleyen denetim</th><th class="num">Deprem dahil en yüksek</th></tr></thead>
        <tbody>${rows}</tbody></table></div>${classLegend()}
       <p class="note">Puanlar bakım önceliği (ana) puanıdır. Acil: Kritik ya da Yüksek sınıftaki bileşen sayısı. Yapılar acil bileşen sayısına, sonra en yüksek puana göre sıralanır.
       Son sütun yapının kayıtlı deprem senaryosuyla hesaplanır.</p>`
    : `<p class="empty">Henüz kayıtlı yapı yok. İlk yapıyı ekleyin ya da örnek veriyi yüklemek için
        <code>python -m scripts.seed_demo</code> komutunu çalıştırın.</p>`;

  view.innerHTML = `
    <div class="head">
      <div><h1>Yapılar</h1><p class="meta">İzlenen tarihî yapılar, risk durumlarının karşılaştırması ve bileşenlerin bakım önceliği.</p></div>
      <div class="actions"><button class="primary" id="add-structure">Yapı ekle</button></div>
    </div>
    <section class="panel"><h2>Yapıların karşılaştırması</h2>${list}</section>
    <section class="panel" id="all-priorities"><h2>Tüm bileşenlerde bakım önceliği</h2>
      ${priorities.length ? priorityControls(priorities) : ""}<div id="priority-results"></div></section>`;
  if (priorities.length) bindPriorityControls(priorities);
  else document.getElementById("priority-results").innerHTML = priorityTable([]);

  document.getElementById("add-structure").onclick = () => openForm("Yapı ekle", structureFields({}), "Yapıyı ekle",
    async (body) => { const s = await api("/structures", { method: "POST", body }); location.hash = `#/yapi/${s.id}`; toast("Yapı eklendi."); });
}

// ---------------------------------------------------------------- ana sayfa: süzme, sıralama, sayfalama

const PAGE_SIZES = [10, 15, 20, 25, 50];
const PRIORITY_DEFAULTS = { structure: "", cls: "", type: "", pending: false, query: "", sort: "rank", size: 15, page: 1 };
const priorityState = { ...PRIORITY_DEFAULTS };  // sayfalar arasında gezinirken korunur

const CLASS_FILTERS = [
  ["", "Tüm sınıflar"], ["acil", "Kritik ve Yüksek"], ["Kritik", "Yalnızca Kritik"], ["Yüksek", "Yalnızca Yüksek"],
  ["Orta", "Yalnızca Orta"], ["Düşük", "Yalnızca Düşük"], ["Çok düşük", "Yalnızca Çok düşük"]];
const PRIORITY_SORTS = [
  ["rank", "Bakım önceliği (ana puan)"], ["r_combined", "Deprem dahil puan"], ["d", "Hasar puanı"],
  ["s", "Deprem riski"], ["name", "Bileşen adı (A–Z)"], ["structure", "Yapı adı (A–Z)"]];
const collator = new Intl.Collator("tr");

function options(list, selected) {
  return list.map(([value, label]) =>
    `<option value="${esc(value)}"${String(value) === String(selected) ? " selected" : ""}>${esc(label)}</option>`).join("");
}

function priorityControls(items) {
  const st = priorityState;
  const structures = [...new Map(items.map((p) => [String(p.structure_id), p.structure_name])).entries()]
    .sort((a, b) => collator.compare(a[1], b[1]));
  const types = [...new Set(items.map((p) => p.component_type).filter(Boolean))].sort(collator.compare)
    .map((t) => [t, (COMPONENT_TYPES.find(([v]) => v === t) || [t, t])[1]]);
  if (st.structure && !structures.some(([id]) => id === st.structure)) st.structure = "";
  if (st.type && !types.some(([v]) => v === st.type)) st.type = "";
  return `<form class="filters" id="priority-filters" role="search" onsubmit="return false">
      <label>Ara<input type="search" name="query" value="${esc(st.query)}" placeholder="Bileşen adı"></label>
      <label>Yapı<select name="structure">${options([["", "Tüm yapılar"], ...structures], st.structure)}</select></label>
      <label>Sınıf<select name="cls">${options(CLASS_FILTERS, st.cls)}</select></label>
      <label>Bileşen türü<select name="type">${options([["", "Tüm türler"], ...types], st.type)}</select></label>
      <label>Sırala<select name="sort">${options(PRIORITY_SORTS, st.sort)}</select></label>
      <label>Sayfada<select name="size">${options(PAGE_SIZES.map((n) => [n, `${n} bileşen`]), st.size)}</select></label>
      <label class="check"><input type="checkbox" name="pending"${st.pending ? " checked" : ""}> Deprem denetimi bekleyenler</label>
      <button type="button" class="small" id="priority-reset">Süzgeçleri temizle</button>
    </form>`;
}

function filterPriorities(items) {
  const st = priorityState;
  const query = st.query.trim().toLocaleLowerCase("tr");
  const list = items.filter((p) =>
    (!st.structure || String(p.structure_id) === st.structure) &&
    (!st.cls || (st.cls === "acil" ? ["Kritik", "Yüksek"].includes(p.risk_class) : p.risk_class === st.cls)) &&
    (!st.type || p.component_type === st.type) &&
    (!st.pending || p.pending_seismic_inspection) &&
    (!query || p.component_name.toLocaleLowerCase("tr").includes(query)));
  const byNumber = (key) => (a, b) => b[key] - a[key] || a.rank - b.rank;
  const sorters = {
    rank: (a, b) => a.rank - b.rank,
    r_combined: byNumber("r_combined"), d: byNumber("d"), s: byNumber("s"),
    name: (a, b) => collator.compare(a.component_name, b.component_name) || a.rank - b.rank,
    structure: (a, b) => collator.compare(a.structure_name, b.structure_name) || a.rank - b.rank,
  };
  return list.sort(sorters[st.sort] || sorters.rank);
}

function pager(page, pages) {
  if (pages <= 1) return "";
  // ilk, son ve geçerli sayfanın çevresi; aradakiler "…" ile kısaltılır
  const shown = [...new Set([1, page - 1, page, page + 1, pages])].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b);
  const parts = [];
  shown.forEach((n, i) => {
    if (i && n - shown[i - 1] > 1) parts.push(`<span class="gap" aria-hidden="true">…</span>`);
    parts.push(n === page
      ? `<button type="button" class="small current" aria-current="page" disabled>${n}</button>`
      : `<button type="button" class="small" data-page="${n}" aria-label="Sayfa ${n}">${n}</button>`);
  });
  return `<nav class="pager" aria-label="Sayfalar">
      <button type="button" class="small" data-page="${page - 1}"${page === 1 ? " disabled" : ""}>Önceki</button>
      ${parts.join("")}
      <button type="button" class="small" data-page="${page + 1}"${page === pages ? " disabled" : ""}>Sonraki</button>
    </nav>`;
}

function renderPriorityResults(items) {
  const st = priorityState;
  const list = filterPriorities(items);
  const pages = Math.max(1, Math.ceil(list.length / st.size));
  st.page = Math.min(Math.max(1, st.page), pages);
  const start = (st.page - 1) * st.size;
  const pageItems = list.slice(start, start + st.size);
  const box = document.getElementById("priority-results");
  const active = ["structure", "cls", "type", "pending", "query"].some((k) => st[k] !== PRIORITY_DEFAULTS[k]);
  const summary = list.length
    ? `${start + 1}–${start + pageItems.length} gösteriliyor; ${active ? `süzgeçlere uyan ${list.length} bileşen (toplam ${items.length})` : `toplam ${items.length} bileşen`}.`
    : "";
  box.innerHTML = list.length
    ? `<p class="result-count" aria-live="polite">${summary}</p>
       ${priorityTable(pageItems, { showStructure: true })}
       <div class="pager-row">${pager(st.page, pages)}</div>
       <p class="note">Sıra sütunu, bileşenin tüm bileşenler arasındaki bakım önceliği sırasıdır; süzme ve farklı sıralama bu numarayı değiştirmez. Sınıf süzgeci ana puanın sınıfına göre çalışır.</p>`
    : `<p class="empty" aria-live="polite">Süzgeçlere uyan bileşen yok. Süzgeçleri gevşetin ya da temizleyin.</p>`;
  box.querySelectorAll("[data-page]").forEach((button) => {
    button.onclick = () => {
      st.page = Number(button.dataset.page);
      renderPriorityResults(items);
      document.getElementById("all-priorities").scrollIntoView({ block: "start", behavior: "smooth" });
    };
  });
}

function bindPriorityControls(items) {
  const form = document.getElementById("priority-filters");
  const st = priorityState;
  const read = () => {
    st.query = form.query.value;
    st.structure = form.structure.value;
    st.cls = form.cls.value;
    st.type = form.type.value;
    st.sort = form.sort.value;
    st.size = Number(form.size.value);
    st.pending = form.pending.checked;
    st.page = 1;
    renderPriorityResults(items);
  };
  form.addEventListener("change", read);
  form.query.addEventListener("input", read);
  document.getElementById("priority-reset").onclick = () => {
    const size = st.size;  // sayfa boyutu bir tercih; süzgeç sayılmaz
    Object.assign(st, PRIORITY_DEFAULTS, { size });
    form.outerHTML = priorityControls(items);
    bindPriorityControls(items);
  };
  renderPriorityResults(items);
}

function structureFields(s) {
  return [
    { name: "name", label: "Yapının adı", required: true, value: s.name },
    { name: "location", label: "Konum", value: s.location, nullable: true },
    { name: "period", label: "Yapım dönemi", value: s.period, nullable: true },
    { name: "materials", label: "Malzemeler", value: s.materials, nullable: true },
    { name: "description", label: "Tarihî ve kültürel özellikler", type: "textarea", value: s.description, nullable: true },
    { name: "scenario_intensity", label: "Senaryo deprem şiddeti (EMS-98, 1–12)", type: "number", min: 1, max: 12, step: 0.5,
      value: s.scenario_intensity, nullable: true, hint: "Yapının bulunduğu yerde beklenen şiddet. Büyüklük (Mw) değildir." },
  ];
}

const COMPONENT_TYPES = [["burç", "Burç"], ["kapı", "Kapı"], ["duvar", "Duvar segmenti"], ["minare", "Minare"],
  ["cephe", "Cephe"], ["revak", "Revak"], ["kemer", "Kemer / köprü gözü"], ["ayak", "Ayak"], ["tabliye", "Tabliye"],
  ["kubbe", "Kubbe"], ["eyvan", "Eyvan"], ["oda", "Oda"], ["çatı", "Çatı / dam örtüsü"], ["diğer", "Diğer"]];

function componentFields(meta, c) {
  return [
    { name: "name", label: "Bileşenin adı", required: true, value: c.name },
    { name: "component_type", label: "Türü", type: "select", required: true, value: c.component_type || "burç", options: COMPONENT_TYPES },
    { name: "masonry_typology", label: "Yığma tipi", type: "select", required: true, value: c.masonry_typology || "masif_tas",
      options: meta.typologies.map((t) => [t.code, t.name]), hint: "Deprem kırılganlığını belirler." },
    { name: "description", label: "Açıklama", type: "textarea", value: c.description, nullable: true },
  ];
}

// ---------------------------------------------------------------- sayfa: yapı paneli

const scenarioState = {};  // yapı kimliği -> "ne olur?" denemesindeki şiddet (yoksa kapalı)

async function structureView(id) {
  const meta = await loadMeta();
  const scenario = scenarioState[id] ?? null;
  const query = scenario != null ? `?scenario_intensity=${scenario}` : "";
  const [dash, events, components, photos] = await Promise.all([
    api(`/structures/${id}/dashboard${query}`), api(`/structures/${id}/seismic-events`),
    api(`/structures/${id}/components`), api(`/structures/${id}/photos`),
  ]);
  const s = dash.structure;
  const combined = scenario != null;
  const kindOf = Object.fromEntries(components.map((c) => [c.id, c.component_type || ""]));
  const latest = events[0];
  const queue = latest ? await api(`/seismic-events/${latest.id}/inspection-queue`) : [];

  const blocks = dash.priorities.slice().sort((a, b) => a.component_id - b.component_id).map((p) => {
    const cls = combined ? p.combined_class : p.risk_class;
    const score = combined ? p.r_combined : p.r;
    return `<a class="block c${CLASS_INDEX[cls]}" data-kind="${esc(kindOf[p.component_id])}" href="#/bilesen/${p.component_id}">
      <span class="block-top"><span class="block-stone">${Math.round(score)}</span></span>
      <span class="block-name">${esc(p.component_name)}</span>
      <span class="block-class">${esc(cls)}</span>
      ${p.pending_seismic_inspection ? `<span class="block-flag">Denetim bekliyor</span>` : ""}
    </a>`;
  }).join("");
  const key = Object.keys(CLASS_INDEX).map((name) => `<span>${riskBadge(name)} ${dash.class_counts[name] || 0}</span>`).join("");
  const sliderValue = scenario ?? s.scenario_intensity ?? 8;

  const otherEvents = events.slice(1);
  const queueHtml = !latest
    ? `<p class="empty">Kayıtlı deprem yok. Bir deprem kaydedildiğinde her bileşen için beklenen hasar hesaplanır ve denetim sırası burada görünür.</p>`
    : `<p class="meta">Son kayıt: ${day(latest.occurred_at)}, şiddet ${intensity(latest.intensity)}
          ${latest.magnitude ? `, büyüklük ${num(latest.magnitude)}` : ""}
          <span class="tag">${SOURCE_LABEL[latest.data_source]}</span>.
          Beklenen hasar bir tahmindir; denetimde bulunan gerçek hasarı bileşenin sayfasından girin.</p>
       <div class="table-wrap"><table>
        <thead><tr><th>Bileşen</th><th class="num">Beklenen hasar derecesi (0–5)</th><th>Durum</th><th></th></tr></thead>
        <tbody>${queue.map((f) => `<tr>
          <td><a href="#/bilesen/${f.component_id}">${esc(f.component_name)}</a></td>
          <td class="num">${num(f.expected_mu_d, 2)}</td>
          <td>${FLAG_STATUS[f.status]}${f.resolved_at ? ` (${day(f.resolved_at)})` : ""}</td>
          <td>${f.status === "bekliyor" ? `<button class="small" data-resolve="${f.id}">Denetlendi olarak işaretle</button>` : ""}</td>
        </tr>`).join("")}</tbody></table></div>
       <p><button class="small danger" data-event-delete="${latest.id}">Bu deprem kaydını sil</button></p>
       ${otherEvents.length ? `<h3>Önceki deprem kayıtları</h3><div class="table-wrap"><table>
         <thead><tr><th>Tarih</th><th>Şiddet</th><th>Büyüklük</th><th>Kaynak</th><th></th></tr></thead>
         <tbody>${otherEvents.map((e) => `<tr><td>${day(e.occurred_at)}</td><td>${intensity(e.intensity)}</td>
           <td>${e.magnitude ? num(e.magnitude) : "–"}</td><td><span class="tag">${SOURCE_LABEL[e.data_source]}</span></td>
           <td><button class="small danger" data-event-delete="${e.id}">Sil</button></td></tr>`).join("")}</tbody></table></div>` : ""}`;

  view.innerHTML = `
    <div class="crumbs"><a href="#/">Yapılar</a> / ${esc(s.name)}</div>
    <div class="head">
      <div><h1>${esc(s.name)}</h1>
        <p class="meta">${esc([s.location, s.period, s.materials].filter(Boolean).join(". "))}${s.description ? `<br>${esc(s.description)}` : ""}</p></div>
      <div class="actions">
        <button class="primary" id="add-component">Bileşen ekle</button>
        <button id="edit-structure">Yapıyı düzenle</button>
        <a class="button" href="#/rapor/${id}">Raporu aç</a>
        <a class="button" href="/api/structures/${id}/export?format=csv">CSV indir</a>
        <button class="danger" id="delete-structure">Yapıyı sil</button>
      </div>
    </div>

    <section class="panel">
      <div class="panel-head"><h2>${combined ? `Deprem senaryosu dahil risk (şiddet ${intensity(scenario)})` : "Bileşenlerin bakım önceliği"}</h2>
        <dl class="stats">
          <div><dt>Bileşen</dt><dd>${dash.component_count}</dd></div>
          <div><dt>Aktif hasar</dt><dd>${dash.active_damage_count}</dd></div>
          <div><dt>Bekleyen deprem denetimi</dt><dd>${dash.pending_seismic_inspections}</dd></div>
        </dl></div>
      <div class="scenario ${combined ? "on" : ""}">
        <label for="scenario-range">Ne olur? Deprem senaryosu dene</label>
        <input type="range" id="scenario-range" min="5" max="11" step="1" value="${Math.round(sliderValue)}">
        <output id="scenario-out">Şiddet ${intensity(sliderValue)}</output>
        ${combined ? `<button class="small" id="scenario-off">Senaryo görünümünü kapat</button>` : ""}
        <p class="note">${combined
          ? "Taşlardaki puan ve sınıf deprem dahil puandır; sıralama da buna göredir. Hiçbir kayıt değişmez."
          : `Taşlardaki puan bakım önceliğini veren ana puandır; deprem riski bu puana katılmaz. Kaydırıcıyı oynatınca seçilen şiddette deprem dahil sıralama gösterilir. Kayıtlı senaryo şiddeti: ${intensity(s.scenario_intensity)}.`}</p>
      </div>
      ${components.length ? `<div class="wall">${blocks}</div><div class="wall-key">${key}</div>`
        : `<p class="empty">Bu yapıda henüz bileşen yok. Burç, kapı ya da duvar segmenti ekleyerek başlayın.</p>`}
    </section>

    <section class="panel"><h2>${combined ? "Deprem dahil öncelik sırası" : "Bakım önceliği"}</h2>${priorityTable(dash.priorities, { scenario })}</section>

    <section class="panel">
      <div class="panel-head"><h2>Fotoğraflar</h2><button id="add-photo">Fotoğraf ekle</button></div>
      ${gallery(photos, "Bu yapı için fotoğraf yok. Genel görünüm ya da cephe fotoğrafı ekleyebilirsiniz; hasar fotoğrafları ilgili bileşenin sayfasından eklenir.")}
    </section>

    <section class="panel">
      <div class="panel-head"><h2>Deprem kayıtları</h2>
        <span class="meta" style="margin:0">Kayıtlı senaryo şiddeti: ${intensity(s.scenario_intensity)}</span>
        <button id="add-event">Deprem kaydet</button></div>
      ${queueHtml}
    </section>`;

  const range = document.getElementById("scenario-range");
  const output = document.getElementById("scenario-out");
  range.oninput = () => { output.textContent = `Şiddet ${intensity(Number(range.value))}`; };
  range.onchange = async () => { scenarioState[id] = Number(range.value); await route(); };
  const off = document.getElementById("scenario-off");
  if (off) off.onclick = async () => { delete scenarioState[id]; await route(); };

  document.getElementById("add-component").onclick = () => openForm("Bileşen ekle", componentFields(meta, {}), "Bileşeni ekle",
    async (body) => { await api(`/structures/${id}/components`, { method: "POST", body }); toast("Bileşen eklendi."); });
  document.getElementById("edit-structure").onclick = () => openForm("Yapıyı düzenle", structureFields(s), "Değişiklikleri kaydet",
    async (body) => { await api(`/structures/${id}`, { method: "PUT", body }); toast("Değişiklikler kaydedildi."); });
  document.getElementById("delete-structure").onclick = () => confirmAction("Yapıyı sil",
    `${s.name} ve ona bağlı bütün bileşenler, hasarlar, ölçümler, fotoğraflar ve deprem kayıtları kalıcı olarak silinecek.`,
    "Yapıyı sil", async () => { await api(`/structures/${id}`, { method: "DELETE" }); location.hash = "#/"; toast("Yapı silindi."); });
  document.getElementById("add-photo").onclick = () => openUpload("Yapıya fotoğraf ekle", `/structures/${id}/photos`, "Fotoğraf eklendi.");
  bindPhotoDelete(view);

  document.getElementById("add-event").onclick = () => openForm("Deprem kaydet", [
    { name: "intensity", label: "Yapının bulunduğu yerdeki şiddet (EMS-98, 1–12)", type: "number", min: 1, max: 12, step: 0.5, required: true,
      hint: "Büyüklük (Mw) değil, yerel şiddet girilir." },
    { name: "magnitude", label: "Büyüklük (Mw)", type: "number", min: 0, max: 10, step: 0.1 },
    dateField("occurred_at", "Deprem zamanı"),
    { name: "description", label: "Açıklama", type: "textarea" },
    SOURCE_FIELD,
  ], "Depremi kaydet", async (body) => { await api(`/structures/${id}/seismic-events`, { method: "POST", body }); toast("Deprem kaydedildi, denetim sırası oluşturuldu."); });

  view.querySelectorAll("[data-resolve]").forEach((button) => {
    button.onclick = async () => {
      try {
        await api(`/seismic-flags/${button.dataset.resolve}/resolve`, { method: "POST", body: {} });
        toast("Denetlendi olarak işaretlendi.");
        await route();
      } catch (error) { toast(error.message); }
    };
  });
  view.querySelectorAll("[data-event-delete]").forEach((button) => {
    button.onclick = () => confirmAction("Deprem kaydını sil",
      "Deprem kaydı ve denetim işaretleri silinecek. Bu depremden sonra girilen hasar kayıtları kalır.",
      "Deprem kaydını sil", async () => { await api(`/seismic-events/${button.dataset.eventDelete}`, { method: "DELETE" }); toast("Deprem kaydı silindi."); });
  });
}

// ---------------------------------------------------------------- sayfa: bileşen

const SUB_LABEL = { nem: "nem", donma: "donma-çözülme", termal: "sıcaklık farkı", egilim: "yıllık artış hızı", bakim: "bakım gecikmesi" };
const subText = (parts) => Object.entries(parts).map(([k, v]) => `${SUB_LABEL[k]} ${v == null ? "veri yok" : num(v, 0)}`).join(", ");
const PARAMS = { value: null };
async function loadParams() {
  if (!PARAMS.value) PARAMS.value = await api("/meta/parameters");
  return PARAMS.value;
}

async function componentView(id) {
  const meta = await loadMeta();
  const params = await loadParams();
  const component = await api(`/components/${id}`);
  const [structure, risk, history, damages, maintenance, measurements] = await Promise.all([
    api(`/structures/${component.structure_id}`), api(`/components/${id}/risk`),
    api(`/components/${id}/risk/history?step_days=15&start=${isoDaysAgo(540)}`),
    api(`/components/${id}/damages`), api(`/components/${id}/maintenance`),
    api(`/components/${id}/measurements?limit=1460`),
  ]);
  const damagePhotos = await Promise.all(damages.map((d) => api(`/damages/${d.id}/photos`)));
  const w = (x) => num(x, 2);

  const bar = (label, value, sub) => `
    <span>${label}</span><div class="track"><div class="fill" style="width:${Math.max(0, Math.min(100, value || 0))}%"></div></div>
    <span class="value">${num(value)}</span>${sub ? `<span></span><span class="sub">${sub}</span>` : ""}`;

  const damageGroups = damages.map((d, index) => {
    const first = d.observations[0];
    const last = d.observations[d.observations.length - 1];
    const trail = d.observations.map((o) => o.severity).join(" → ");
    const photos = damagePhotos[index];
    const observations = d.observations.slice().reverse().map((o) => `<tr>
        <td>${day(o.observed_at)}</td><td>${pips(o.severity)}</td><td>${esc(o.note || "–")}</td>
        <td class="row-actions"><button class="small" data-obs-edit="${o.id}">Düzelt</button>
          <button class="small danger" data-obs-delete="${o.id}">Sil</button></td></tr>`).join("");
    return `<tbody class="damage">
      <tr>
        <td>${esc(meta.damageName[d.type_code] || d.type_code)}
          ${d.seismic_event_id ? `<span class="tag">Deprem sonrası</span>` : ""}
          ${photos.length ? `<span class="tag">${photos.length} fotoğraf</span>` : ""}</td>
        <td>${pips(last.severity)}</td>
        <td>${esc(trail)}</td>
        <td>${day(first.observed_at)}</td><td>${day(last.observed_at)}</td>
        <td>${d.status === "aktif" ? "Aktif" : `Onarıldı (${day(d.repaired_at)})`}</td>
        <td><span class="tag">${SOURCE_LABEL[d.data_source]}</span></td>
        <td class="row-actions">${d.status === "aktif" ? `<button class="small" data-observe="${d.id}">Gözlem ekle</button>
          <button class="small" data-repair="${d.id}">Onarıldı</button>` : ""}
          <button class="small" data-toggle="${d.id}" aria-expanded="false">Ayrıntılar</button></td>
      </tr>
      <tr class="detail" id="detail-${d.id}" hidden><td colspan="8">
        ${d.description ? `<p class="meta">${esc(d.description)}</p>` : ""}
        <h3>Gözlemler</h3>
        <div class="table-wrap"><table class="inner"><thead><tr><th>Tarih</th><th>Şiddet</th><th>Not</th><th></th></tr></thead>
          <tbody>${observations}</tbody></table></div>
        <h3>Fotoğraflar</h3>
        ${gallery(photos, "Bu hasar için fotoğraf yok.")}
        <p class="row-actions">
          <button class="small" data-damage-photo="${d.id}">Fotoğraf ekle</button>
          <button class="small" data-damage-edit="${d.id}">Hasarı düzenle</button>
          <button class="small danger" data-damage-delete="${d.id}">Hasarı sil</button></p>
      </td></tr>
    </tbody>`;
  }).join("");

  const maintenanceRows = maintenance.map((m) => `<tr>
      <td>${day(m.performed_at)}</td><td>${KIND_LABEL[m.kind]}</td><td>${esc(m.description || "–")}</td>
      <td>${esc(m.materials_used || "–")}</td><td><span class="tag">${SOURCE_LABEL[m.data_source]}</span></td>
      <td class="row-actions"><button class="small" data-maint-edit="${m.id}">Düzelt</button>
        <button class="small danger" data-maint-delete="${m.id}">Sil</button></td></tr>`).join("");

  const recent = measurements.slice(0, 20);
  const measurementRows = recent.map((m) => `<tr>
      <td>${new Date(m.measured_at).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" })}</td>
      <td class="num">${num(m.temperature_c)}</td><td class="num">${num(m.humidity_pct)}</td>
      <td>${esc(m.source || "–")}</td><td><span class="tag">${SOURCE_LABEL[m.data_source]}</span></td>
      <td class="row-actions"><button class="small" data-meas-edit="${m.id}">Düzelt</button>
        <button class="small danger" data-meas-delete="${m.id}">Sil</button></td></tr>`).join("");

  const scenarioBox = risk.mu_d == null
    ? `<p class="meta">Yapı için deprem senaryosu tanımlı değil.</p>`
    : `<dl class="stats">
        <div><dt>Senaryo şiddeti</dt><dd>${intensity(risk.scenario_intensity)}</dd></div>
        <div><dt>Beklenen hasar derecesi</dt><dd>${num(risk.mu_d, 2)}<small>/5</small></dd></div>
        <div><dt>Deprem riski</dt><dd>${num(risk.s)}</dd></div>
        <div><dt>Deprem dahil</dt><dd>${num(risk.r_combined)}</dd></div>
      </dl><p>${riskBadge(risk.combined_class)} <span class="meta">deprem dahil sınıf</span></p>`;

  view.innerHTML = `
    <div class="crumbs"><a href="#/">Yapılar</a> / <a href="#/yapi/${structure.id}">${esc(structure.name)}</a> / ${esc(component.name)}</div>
    <div class="head">
      <div><h1>${esc(component.name)}</h1>
        <p class="meta">${esc([capital(component.component_type), meta.typologyName[component.masonry_typology]].filter(Boolean).join(", "))}${component.description ? `. ${esc(component.description)}` : ""}</p></div>
      <div class="actions">
        <button class="primary" id="add-damage">Hasar ekle</button>
        <button id="add-measurement">Ölçüm ekle</button>
        <button id="add-maintenance">Bakım kaydı ekle</button>
        <button id="edit-component">Bileşeni düzenle</button>
        <button class="danger" id="delete-component">Bileşeni sil</button>
      </div>
    </div>

    <div class="cols score-row">
      <section class="panel score">
        <div><div class="score-number">${num(risk.r)}</div><div class="score-label">${riskBadge(risk.risk_class)}</div>
          <div class="meta">bakım önceliği puanı</div></div>
        <p class="score-text">${esc(risk.explanation)}</p>
      </section>
      <section class="panel"><h2>Deprem senaryosu</h2>${scenarioBox}
        <p class="note">Deprem riski bakım önceliği puanına katılmaz; yapının panelindeki "ne olur?" kaydırıcısıyla farklı şiddetler denenebilir.</p></section>
    </div>

    <div class="cols">
      <section class="panel"><h2>Puanın bileşenleri (0–100)</h2>
        <div class="bars">
          ${bar("Hasar", risk.d, `${damages.filter((d) => d.status === "aktif").length} aktif hasar`)}
          ${bar("Çevre", risk.e, `son 365 gün: ${subText(risk.e_parts)}`)}
          ${bar("Zaman", risk.t, subText(risk.t_parts))}
          ${bar("Ana puan", risk.r, `${w(params.w_damage)} × hasar + ${w(params.w_env)} × çevre + ${w(params.w_time)} × zaman`)}
        </div>
      </section>
      <section class="panel"><h2>Puanın zaman içindeki değişimi</h2>
        <div id="chart-risk" class="chart"></div>
        <details><summary>Tablo olarak göster</summary><div class="table-wrap"><table>
          <thead><tr><th>Tarih</th><th class="num">Ana puan</th><th>Sınıf</th><th class="num">Deprem dahil</th></tr></thead>
          <tbody>${history.map((h) => `<tr><td>${day(h.as_of)}</td><td class="num">${num(h.r)}</td><td>${riskBadge(h.risk_class)}</td>
            <td class="num">${num(h.r_combined)}</td></tr>`).join("")}</tbody></table></div></details>
      </section>
    </div>

    <section class="panel"><h2>Hasarlar</h2>
      ${damages.length ? `<div class="table-wrap"><table>
        <thead><tr><th>Tür</th><th>Güncel şiddet</th><th>Şiddetin seyri</th><th>İlk tespit</th><th>Son gözlem</th><th>Durum</th><th>Kaynak</th><th></th></tr></thead>
        ${damageGroups}</table></div>` : `<p class="empty">Bu bileşende kayıtlı hasar yok. Bir hasar tespit edildiğinde “Hasar ekle” ile kaydedin.</p>`}
    </section>

    <section class="panel"><h2>Çevresel ölçümler</h2>
      ${measurements.length ? `<p class="chart-title">Sıcaklık (°C)</p><div id="chart-temp" class="chart short"></div>
        <p class="chart-title">Bağıl nem (%)</p><div id="chart-hum" class="chart short"></div>
        <details><summary>Son ${recent.length} ölçümü düzelt ya da sil</summary><div class="table-wrap"><table>
          <thead><tr><th>Zaman</th><th class="num">Sıcaklık (°C)</th><th class="num">Nem (%)</th><th>Sensör / yöntem</th><th>Kaynak</th><th></th></tr></thead>
          <tbody>${measurementRows}</tbody></table></div></details>`
        : `<p class="empty">Bu bileşen için ölçüm yok. Ölçüm girilene kadar çevresel puan hesaba katılmaz.</p>`}
    </section>

    <section class="panel"><h2>Bakım ve müdahale geçmişi</h2>
      ${maintenance.length ? `<div class="table-wrap"><table>
        <thead><tr><th>Tarih</th><th>Tür</th><th>Yapılan iş</th><th>Kullanılan malzeme</th><th>Kaynak</th><th></th></tr></thead>
        <tbody>${maintenanceRows}</tbody></table></div>` : `<p class="empty">Bakım kaydı yok. Kayıt girilene kadar bakım gecikmesi en yüksek değerde sayılır.</p>`}
    </section>`;

  drawRiskChart(history);
  if (measurements.length) drawMeasurementCharts(measurements.slice().reverse());
  bindPhotoDelete(view);

  const byId = (list) => Object.fromEntries(list.map((x) => [x.id, x]));
  const damageById = byId(damages);
  const observationById = byId(damages.flatMap((d) => d.observations));
  const maintenanceById = byId(maintenance);
  const measurementById = byId(recent);

  document.getElementById("add-damage").onclick = () => openForm("Hasar ekle", [
    { name: "type_code", label: "Hasar türü", type: "select", required: true, options: meta.damageTypes.map((t) => [t.code, t.name]) },
    { name: "severity", label: "Şiddet (1 hafif – 5 çok ağır)", type: "number", min: 1, max: 5, step: 1, required: true },
    dateField("observed_at", "Tespit zamanı"),
    { name: "description", label: "Açıklama", type: "textarea" },
    SOURCE_FIELD,
  ], "Hasarı ekle", async (body) => { await api(`/components/${id}/damages`, { method: "POST", body }); toast("Hasar eklendi."); });

  document.getElementById("add-measurement").onclick = () => openForm("Ölçüm ekle", [
    { name: "temperature_c", label: "Sıcaklık (°C)", type: "number", min: -40, max: 60, step: 0.1 },
    { name: "humidity_pct", label: "Bağıl nem (%)", type: "number", min: 0, max: 100, step: 0.1 },
    dateField("measured_at", "Ölçüm zamanı"),
    { name: "source", label: "Sensör ya da ölçüm yöntemi" },
    SOURCE_FIELD,
  ], "Ölçümü ekle", async (body) => { await api(`/components/${id}/measurements`, { method: "POST", body }); toast("Ölçüm eklendi."); });

  document.getElementById("add-maintenance").onclick = () => openForm("Bakım kaydı ekle", [
    { name: "kind", label: "Tür", type: "select", required: true, value: "bakim",
      options: [["bakim", "Bakım"], ["restorasyon", "Restorasyon"], ["denetim", "Denetim"]] },
    dateField("performed_at", "Yapıldığı zaman"),
    { name: "description", label: "Yapılan iş", type: "textarea" },
    { name: "materials_used", label: "Kullanılan malzeme" },
    SOURCE_FIELD,
  ], "Kaydı ekle", async (body) => { await api(`/components/${id}/maintenance`, { method: "POST", body }); toast("Bakım kaydı eklendi."); });

  document.getElementById("edit-component").onclick = () => openForm("Bileşeni düzenle", componentFields(meta, component),
    "Değişiklikleri kaydet", async (body) => { await api(`/components/${id}`, { method: "PUT", body }); toast("Değişiklikler kaydedildi."); });
  document.getElementById("delete-component").onclick = () => confirmAction("Bileşeni sil",
    `${component.name} ve ona bağlı bütün hasarlar, ölçümler, bakım kayıtları ve fotoğraflar kalıcı olarak silinecek.`,
    "Bileşeni sil", async () => {
      await api(`/components/${id}`, { method: "DELETE" });
      location.hash = `#/yapi/${structure.id}`;
      toast("Bileşen silindi.");
    });

  const on = (attr, handler) => view.querySelectorAll(`[data-${attr}]`).forEach((button) => {
    button.onclick = () => handler(button.getAttribute(`data-${attr}`), button);
  });
  on("toggle", (damageId, button) => {
    const row = document.getElementById(`detail-${damageId}`);
    row.hidden = !row.hidden;
    button.setAttribute("aria-expanded", String(!row.hidden));
  });
  on("observe", (damageId) => openForm("Gözlem ekle", [
    { name: "severity", label: "Şiddet (1 hafif – 5 çok ağır)", type: "number", min: 1, max: 5, step: 1, required: true },
    dateField("observed_at", "Gözlem zamanı"),
    { name: "note", label: "Not", type: "textarea" },
  ], "Gözlemi ekle", async (body) => { await api(`/damages/${damageId}/observations`, { method: "POST", body }); toast("Gözlem eklendi."); }));
  on("repair", async (damageId) => {
    try {
      await api(`/damages/${damageId}`, { method: "PUT", body: { status: "onarildi" } });
      toast("Hasar onarıldı olarak işaretlendi.");
      await route();
    } catch (error) { toast(error.message); }
  });
  on("damage-photo", (damageId) => openUpload("Hasara fotoğraf ekle", `/damages/${damageId}/photos`, "Fotoğraf eklendi."));
  on("damage-edit", (damageId) => {
    const d = damageById[damageId];
    openForm("Hasarı düzenle", [
      { name: "type_code", label: "Hasar türü", type: "select", required: true, value: d.type_code, options: meta.damageTypes.map((t) => [t.code, t.name]) },
      { name: "description", label: "Açıklama", type: "textarea", value: d.description },
      { name: "status", label: "Durum", type: "select", required: true, value: d.status, options: [["aktif", "Aktif"], ["onarildi", "Onarıldı"]] },
    ], "Değişiklikleri kaydet", async (body) => { await api(`/damages/${damageId}`, { method: "PUT", body }); toast("Hasar güncellendi."); });
  });
  on("damage-delete", (damageId) => confirmAction("Hasarı sil",
    "Hasar, bütün gözlemleri ve fotoğraflarıyla birlikte kalıcı olarak silinecek. Onarılan bir hasar için silmek yerine “Onarıldı” kullanın.",
    "Hasarı sil", async () => { await api(`/damages/${damageId}`, { method: "DELETE" }); toast("Hasar silindi."); }));
  on("obs-edit", (obsId) => {
    const o = observationById[obsId];
    openForm("Gözlemi düzelt", [
      { name: "severity", label: "Şiddet (1 hafif – 5 çok ağır)", type: "number", min: 1, max: 5, step: 1, required: true, value: o.severity },
      editDate("observed_at", "Gözlem zamanı", o.observed_at),
      { name: "note", label: "Not", type: "textarea", value: o.note, nullable: true },
    ], "Düzeltmeyi kaydet", async (body) => { await api(`/observations/${obsId}`, { method: "PUT", body }); toast("Gözlem düzeltildi."); });
  });
  on("obs-delete", (obsId) => confirmAction("Gözlemi sil", "Bu gözlem kalıcı olarak silinecek.", "Gözlemi sil",
    async () => { await api(`/observations/${obsId}`, { method: "DELETE" }); toast("Gözlem silindi."); }));
  on("maint-edit", (recordId) => {
    const m = maintenanceById[recordId];
    openForm("Bakım kaydını düzelt", [
      { name: "kind", label: "Tür", type: "select", required: true, value: m.kind,
        options: [["bakim", "Bakım"], ["restorasyon", "Restorasyon"], ["denetim", "Denetim"]] },
      editDate("performed_at", "Yapıldığı zaman", m.performed_at),
      { name: "description", label: "Yapılan iş", type: "textarea", value: m.description, nullable: true },
      { name: "materials_used", label: "Kullanılan malzeme", value: m.materials_used, nullable: true },
    ], "Düzeltmeyi kaydet", async (body) => { await api(`/maintenance/${recordId}`, { method: "PUT", body }); toast("Bakım kaydı düzeltildi."); });
  });
  on("maint-delete", (recordId) => confirmAction("Bakım kaydını sil", "Bu bakım kaydı kalıcı olarak silinecek.", "Kaydı sil",
    async () => { await api(`/maintenance/${recordId}`, { method: "DELETE" }); toast("Bakım kaydı silindi."); }));
  on("meas-edit", (measurementId) => {
    const m = measurementById[measurementId];
    openForm("Ölçümü düzelt", [
      { name: "temperature_c", label: "Sıcaklık (°C)", type: "number", min: -40, max: 60, step: 0.1, value: m.temperature_c, nullable: true },
      { name: "humidity_pct", label: "Bağıl nem (%)", type: "number", min: 0, max: 100, step: 0.1, value: m.humidity_pct, nullable: true },
      editDate("measured_at", "Ölçüm zamanı", m.measured_at),
    ], "Düzeltmeyi kaydet", async (body) => { await api(`/measurements/${measurementId}`, { method: "PUT", body }); toast("Ölçüm düzeltildi."); });
  });
  on("meas-delete", (measurementId) => confirmAction("Ölçümü sil", "Bu ölçüm kalıcı olarak silinecek.", "Ölçümü sil",
    async () => { await api(`/measurements/${measurementId}`, { method: "DELETE" }); toast("Ölçüm silindi."); }));
}

function isoDaysAgo(days) {
  const d = new Date(Date.now() - days * 86400000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
}

// ---------------------------------------------------------------- sayfa: yazdırılabilir rapor

async function reportView(id) {
  const meta = await loadMeta();
  const params = await loadParams();
  const [dash, events, photos] = await Promise.all([
    api(`/structures/${id}/dashboard`), api(`/structures/${id}/seismic-events`), api(`/structures/${id}/photos`),
  ]);
  const s = dash.structure;
  const details = await Promise.all(dash.priorities.map(async (p) => {
    const [risk, damages, maintenance] = await Promise.all([
      api(`/components/${p.component_id}/risk`), api(`/components/${p.component_id}/damages`),
      api(`/components/${p.component_id}/maintenance`),
    ]);
    return { p, risk, damages, maintenance };
  }));
  const latest = events[0];
  const queue = latest ? await api(`/seismic-events/${latest.id}/inspection-queue`) : [];

  const records = details.flatMap((d) => [...d.damages, ...d.maintenance]).concat(events);
  const synthetic = records.filter((r) => r.data_source === "sentetik").length;
  const urgent = dash.priorities.filter((p) => p.risk_class === "Kritik" || p.risk_class === "Yüksek");
  const now = new Date();

  const componentBlocks = details.map(({ p, risk, damages, maintenance }) => {
    const active = damages.filter((d) => d.status === "aktif");
    const lastMaintenance = maintenance.find((m) => m.kind !== "denetim");
    return `<section class="report-component">
      <h3>${p.rank}. ${esc(p.component_name)} ${riskBadge(p.risk_class)} <span class="meta">${num(p.r)} puan</span></h3>
      <p>${esc(risk.explanation.replace(" Bu çıktı karar destek amaçlıdır; restorasyon talimatı değildir.", ""))}</p>
      <p><strong>Aktif hasarlar:</strong> ${active.length ? active.map((d) => {
        const last = d.observations[d.observations.length - 1];
        return `${esc(meta.damageName[d.type_code] || d.type_code)} (şiddet ${last.severity}/5, ilk tespit ${day(d.observations[0].observed_at)})`;
      }).join("; ") : "yok"}.
      <strong>Son bakım:</strong> ${lastMaintenance ? `${day(lastMaintenance.performed_at)} (${KIND_LABEL[lastMaintenance.kind]})` : "kayıt yok"}.</p>
    </section>`;
  }).join("");

  view.innerHTML = `
    <div class="crumbs no-print"><a href="#/">Yapılar</a> / <a href="#/yapi/${id}">${esc(s.name)}</a> / Rapor</div>
    <article class="report">
      <div class="head">
        <div><h1>Bakım önceliği raporu: ${esc(s.name)}</h1>
          <p class="meta">Rapor tarihi ${now.toLocaleDateString("tr-TR")}. Algoritma sürümü ${esc(params.version)}.
            Bu rapordaki ${records.length} kaydın ${synthetic} tanesi sentetik örnek veridir.</p></div>
        <div class="actions no-print"><button class="primary" id="print-report">Yazdır ya da PDF olarak kaydet</button></div>
      </div>

      <section class="panel">
        <h2>Özet</h2>
        <p>${dash.component_count} bileşenin ${urgent.length} tanesi acil (Kritik ya da Yüksek) sınıfta.
          ${urgent.length ? `Önce incelenmesi önerilenler: ${urgent.slice(0, 3).map((p) => esc(p.component_name)).join(", ")}.` : ""}
          Aktif hasar sayısı ${dash.active_damage_count}; bekleyen deprem denetimi ${dash.pending_seismic_inspections}.</p>
        <dl class="report-facts">
          <dt>Konum</dt><dd>${esc(s.location || "–")}</dd>
          <dt>Yapım dönemi</dt><dd>${esc(s.period || "–")}</dd>
          <dt>Malzemeler</dt><dd>${esc(s.materials || "–")}</dd>
          <dt>Senaryo deprem şiddeti</dt><dd>${intensity(s.scenario_intensity)}</dd>
          <dt>Sınıf dağılımı</dt><dd>${Object.keys(CLASS_INDEX).map((n) => `${n} ${dash.class_counts[n] || 0}`).join(", ")}</dd>
        </dl>
      </section>

      <section class="panel"><h2>Bakım öncelik sırası</h2>${priorityTable(dash.priorities)}
        <p class="note">Ana puan = ${num(params.w_damage, 2)} × hasar + ${num(params.w_env, 2)} × çevre (son 365 gün) + ${num(params.w_time, 2)} × zaman.
          Deprem riski ana puana katılmaz; "Deprem dahil" sütunu yapının senaryo şiddetiyle hesaplanır.</p></section>

      <section class="panel"><h2>Bileşen ayrıntıları</h2>${componentBlocks || `<p class="empty">Bileşen yok.</p>`}</section>

      <section class="panel"><h2>Deprem kayıtları</h2>
        ${latest ? `<p>Son kayıt ${day(latest.occurred_at)}, şiddet ${intensity(latest.intensity)} (${SOURCE_LABEL[latest.data_source].toLocaleLowerCase("tr-TR")}).
          Denetim sırası: ${queue.map((f) => `${esc(f.component_name)} (${FLAG_STATUS[f.status].toLocaleLowerCase("tr-TR")})`).join(", ")}.</p>`
          : `<p>Kayıtlı deprem yok.</p>`}
      </section>

      ${photos.length ? `<section class="panel"><h2>Fotoğraflar</h2>${gallery(photos, "")}</section>` : ""}

      <p class="note">Bu rapor SmartHeritage karar destek prototipiyle üretilmiştir. Öneriler restorasyon talimatı değildir;
        her bileşen için uzman değerlendirmesi gerekir.</p>
    </article>`;
  view.querySelectorAll("[data-photo-delete]").forEach((b) => b.remove());
  document.getElementById("print-report").onclick = () => window.print();
}

// ---------------------------------------------------------------- grafikler

function baseLayout(extra) {
  const ink2 = css("--ink-2");
  return Object.assign({
    font: { family: css("--font"), size: 13, color: ink2 },
    margin: { l: 38, r: 96, t: 8, b: 30 },
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    hovermode: "x unified",
    hoverlabel: { font: { family: css("--font") } },
    xaxis: { showgrid: false, linecolor: css("--rule"), tickformat: "%m.%Y", hoverformat: "%d.%m.%Y" },
    yaxis: { gridcolor: css("--rule"), zeroline: false },
    showlegend: false,
  }, extra);
}
const PLOT_CONFIG = { displayModeBar: false, responsive: true, locale: "tr" };

function drawRiskChart(history) {
  const x = history.map((h) => h.as_of);
  const line = (name, key, color, width, dash) => ({
    name, x, y: history.map((h) => h[key]), mode: "lines", line: { color, width, dash },
    hovertemplate: `%{y:.1f}<extra>${name}</extra>`,
  });
  const thresholds = [[25, "Orta"], [50, "Yüksek"], [75, "Kritik"]];
  Plotly.newPlot("chart-risk", [
    line("Ana puan", "r", css("--series-1"), 2.5),
    line("Deprem dahil", "r_combined", css("--series-2"), 2, "dot"),
  ], baseLayout({
    yaxis: { range: [0, 100], gridcolor: "rgba(0,0,0,0)", zeroline: false, tickvals: [0, 25, 50, 75, 100] },
    showlegend: true,
    legend: { orientation: "h", y: 1.12, x: 0 },
    margin: { l: 38, r: 84, t: 30, b: 30 },
    shapes: thresholds.map(([y]) => ({ type: "line", xref: "paper", x0: 0, x1: 1, y0: y, y1: y,
      line: { color: css("--ink-3"), width: 1, dash: "dot" } })),
    annotations: thresholds.map(([y, label]) => ({ xref: "paper", x: 1, y, text: `${label} eşiği`, showarrow: false,
      xanchor: "left", xshift: 6, yanchor: "middle", font: { size: 11, color: css("--ink-3") } })),
  }), PLOT_CONFIG);
}

function drawMeasurementCharts(rows) {
  const x = rows.map((m) => m.measured_at);
  const single = (target, key, unit, extra) => Plotly.newPlot(target, [{
    x, y: rows.map((m) => m[key]), mode: "lines", line: { color: css("--series-1"), width: 1.2 },
    hovertemplate: `%{y:.1f} ${unit}<extra></extra>`,
  }], baseLayout(Object.assign({ xaxis: { showgrid: false, linecolor: css("--rule"), tickformat: "%m.%Y", hoverformat: "%d.%m.%Y %H:%M" } }, extra)), PLOT_CONFIG);

  single("chart-temp", "temperature_c", "°C", {
    shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 0, y1: 0, line: { color: css("--ink-3"), width: 1, dash: "dot" } }],
    annotations: [{ xref: "paper", x: 1, y: 0, text: "Donma noktası", showarrow: false, xanchor: "left", xshift: 6, yanchor: "middle",
      font: { size: 11, color: css("--ink-3") } }],
  });
  single("chart-hum", "humidity_pct", "%", {
    yaxis: { range: [0, 100], gridcolor: css("--rule"), zeroline: false },
    shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 75, y1: 75, line: { color: css("--ink-3"), width: 1, dash: "dot" } }],
    annotations: [{ xref: "paper", x: 1, y: 75, text: "Nem eşiği (%75)", showarrow: false, xanchor: "left", xshift: 6, yanchor: "middle",
      font: { size: 11, color: css("--ink-3") } }],
  });
}

// ---------------------------------------------------------------- yönlendirme

async function route() {
  const [, page, id] = (location.hash || "#/").split("/");
  document.body.classList.toggle("report-page", page === "rapor");
  try {
    if (page === "yapi" && id) await structureView(Number(id));
    else if (page === "bilesen" && id) await componentView(Number(id));
    else if (page === "rapor" && id) await reportView(Number(id));
    else await homeView();
  } catch (error) {
    view.innerHTML = `<div class="panel"><h2>Sayfa yüklenemedi</h2><p class="empty">${esc(error.message)}</p>
      <p><a href="#/">Yapı listesine dön</a></p></div>`;
  }
}

window.addEventListener("hashchange", () => { route().then(() => { window.scrollTo(0, 0); view.focus({ preventScroll: true }); }); });
route();
